"""Build the Excel audit workbook from reviewed/ledger invoice data."""
from io import BytesIO
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from audit import calculate, tracker

ROOT = Path(__file__).resolve().parent.parent

HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")


def _write_sheet(ws, headers, rows):
    ws.append(headers)
    for cell in ws[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
    for row in rows:
        ws.append(row)
    ws.freeze_panes = "A2"


def make_workbook(invoices, manifest, findings):
    """Generate an in-memory .xlsx audit workbook and summary metadata."""
    wb = Workbook()

    # 1. Line Items
    ws_items = wb.active
    ws_items.title = "Line Items"
    item_headers = [
        "Supplier", "GSTIN", "Invoice no", "Date", "Item", "HSN", "Qty",
        "Unit", "Rate", "GST %", "Amount", "Bill", "Line", "Material key",
        "Allocated extras", "Known landed/unit ex GST", "Known landed/unit incl GST",
        "Cost completeness", "Review flags", "Source URL",
    ]
    item_rows = []
    inv_rows = []
    charge_rows = []
    manifest_by_bill = {m["file"][5:7]: m.get("source_url", "") for m in manifest if len(m.get("file", "")) >= 7}

    for inv in invoices:
        calc = calculate(inv)
        bill = inv.get("bill", "")
        source_url = inv.get("source_url") or manifest_by_bill.get(str(bill), "")
        for item in calc["items"]:
            item_rows.append([
                inv.get("supplier"), inv.get("gstin"), inv.get("invoice_no"), inv.get("date"),
                item.get("item"), item.get("hsn"), item.get("qty"), item.get("unit"),
                item.get("rate"), item.get("gst_pct"), item.get("amount"), bill,
                item.get("line"), item.get("material_key"), item.get("allocated_extra"),
                item.get("landed_ex_gst"), item.get("landed_incl_gst"),
                item.get("cost_status"), "; ".join(item.get("flags") or []), source_url,
            ])
        checks = list(calc["issues"])
        for it in calc["items"]:
            for flag in it.get("flags") or []:
                checks.append(f"Line {it['line']}: {flag}")
        inv_rows.append([
            bill, inv.get("supplier"), inv.get("gstin"), inv.get("invoice_no"), inv.get("date"),
            len(calc["items"]), calc["subtotal"], calc["charges"],
            inv.get("cgst"), inv.get("sgst"), inv.get("igst"), inv.get("round_off"),
            inv.get("total"), calc["expected_total"], calc["difference"],
            "RECONCILED" if abs(calc["difference"]) <= 0.02 else "MISMATCH",
            "; ".join(checks), inv.get("notes", ""), source_url,
        ])
        for ch in inv.get("charges") or []:
            charge_rows.append([
                bill, inv.get("invoice_no"), ch.get("type"), ch.get("amount"),
                ch.get("gst_pct"), "Proportional to net merchandise value", source_url,
            ])

    _write_sheet(ws_items, item_headers, item_rows)

    # 2. Invoices
    ws_inv = wb.create_sheet("Invoices")
    _write_sheet(ws_inv, [
        "Bill", "Supplier", "GSTIN", "Invoice no", "Date", "Material lines",
        "Net goods", "Net extras", "CGST", "SGST", "IGST", "Round off",
        "Printed total", "Recomputed total", "Difference", "Reconciliation",
        "Checks", "Notes", "Source URL",
    ], inv_rows)

    # 3. Charges
    ws_chg = wb.create_sheet("Charges")
    _write_sheet(ws_chg, [
        "Bill", "Invoice no", "Charge", "Net amount", "GST %", "Allocation basis", "Source URL",
    ], charge_rows)

    # 4. Price Tracker
    ws_pt = wb.create_sheet("Price Tracker")
    pt_rows = [
        [
            t["material"], t["unit"], t["hsn"], t["observations"], t["suppliers"],
            t["bills"], t["min_rate"], t["max_rate"], t["rate_spread_pct"],
            t["min_landed"], t["max_landed"], t["status"], t["notes"],
        ]
        for t in tracker(invoices)
    ]
    _write_sheet(ws_pt, [
        "Material / stated specification", "Unit", "HSN", "Observations", "Suppliers",
        "Bills", "Min base rate", "Max base rate", "Base spread %",
        "Min known landed ex GST", "Max known landed ex GST", "Match status", "Notes",
    ], pt_rows)

    # 5. Findings
    ws_find = wb.create_sheet("Findings")
    find_rows = [
        [f.get("bills"), f.get("type"), f.get("field"), f.get("explanation")]
        for f in findings
    ]
    _write_sheet(ws_find, ["Bill(s)", "Type", "Field", "One-line explanation"], find_rows)

    # 6. Source Index
    ws_src = wb.create_sheet("Source Index")
    src_rows = [
        [m.get("file"), m.get("drive_id"), m.get("source_url"), m.get("sha256"), m.get("bytes")]
        for m in manifest
    ]
    _write_sheet(ws_src, ["Bill image", "Drive file ID", "Source URL", "SHA-256", "Bytes"], src_rows)

    # 7. Read Me
    ws_rm = wb.create_sheet("Read Me")
    _write_sheet(ws_rm, ["Topic", "Detail"], [
        ["BILL AUDIT", f"{len(invoices)} invoice(s) in ledger"],
        ["Coverage", f"{len(item_rows)} merchandise lines; INR {sum(i.get('total') or 0 for i in invoices):,.2f} printed totals"],
        ["Allocation", "Net freight, packing and courier allocated by net merchandise value; final-line paise remainder"],
        ["Unit cost", "(Net merchandise amount + allocated net extras) / billed quantity"],
        ["GST", "Main comparison excludes GST assuming recoverability; inclusive unit costs are also available"],
    ])

    buf = BytesIO()
    wb.save(buf)
    summary = {"invoices": len(invoices), "items": len(item_rows), "charges": len(charge_rows)}
    return buf.getvalue(), summary


if __name__ == "__main__":
    invoices = json.loads((ROOT / "data/invoices.json").read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "data/manifest.json").read_text(encoding="utf-8"))
    findings = json.loads((ROOT / "data/findings.json").read_text(encoding="utf-8"))
    data, summary = make_workbook(invoices, manifest, findings)
    out = ROOT / "deliverables/Bills_Audit.xlsx"
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(data)
    print(f"Wrote {out} ({summary})")

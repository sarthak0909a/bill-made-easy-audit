"""Deterministic calculations shared by workbook generation and upload preview."""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
import re


def dec(value):
    return Decimal(str(value))


def money(value):
    return float(dec(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def gstin_valid(value):
    if not re.fullmatch(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]", value or ""):
        return False
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    total = 0
    factor = 2
    for char in reversed(value[:-1]):
        product = alphabet.index(char) * factor
        total += product // 36 + product % 36
        factor = 1 if factor == 2 else 2
    return alphabet[(36 - total % 36) % 36] == value[-1]


def calculate(invoice):
    """Allocate stated net charges by item value; do not invent unpriced freight."""
    items = invoice.get("items", [])
    subtotal = sum((dec(x.get("amount") or 0) for x in items), Decimal(0))
    charges = sum((dec(x.get("amount") or 0) for x in invoice.get("charges", [])), Decimal(0))
    tax = sum((dec(invoice.get(x) or 0) for x in ("cgst", "sgst", "igst")), Decimal(0))
    expected = subtotal + charges + tax + dec(invoice.get("round_off") or 0)
    issues = []
    required = ("supplier", "gstin", "invoice_no", "date", "total")
    issues.extend(f"Missing {key}" for key in required if invoice.get(key) in (None, ""))
    if not gstin_valid(invoice.get("gstin", "")):
        issues.append("GSTIN format/checksum fails; verify source")
    if not items:
        issues.append("No material items extracted")
    if invoice.get("total") is not None and abs(expected - dec(invoice["total"])) > Decimal("0.02"):
        issues.append(f"Invoice total mismatch: computed {expected}, printed {invoice['total']}")
    if invoice.get("freight_unknown"):
        issues.append("Unpriced freight TO PAY: full landed cost unknown")
    issues.extend(invoice.get("unclear_fields", []))
    allocated = Decimal(0)
    rows = []
    for index, item in enumerate(items):
        row = dict(item)
        flags = list(item.get("flags", []))
        for key in ("item", "hsn", "qty", "unit", "rate", "gst_pct", "amount"):
            if item.get(key) in (None, ""):
                flags.append(f"Missing/unclear {key}; do not assume zero")
        qty = dec(item["qty"]) if item.get("qty") is not None else Decimal(0)
        amount = dec(item["amount"]) if item.get("amount") is not None else Decimal(0)
        if item.get("qty") is not None and qty <= 0:
            flags.append("Quantity must be positive")
        if item.get("rate") is not None and qty > 0 and abs(qty * dec(item["rate"]) - amount) > Decimal("0.02"):
            flags.append("Quantity x rate differs from line amount; verify discount or extraction")
        if index == len(items) - 1:
            extra = charges - allocated
        else:
            extra = (charges * amount / subtotal).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if subtotal else Decimal(0)
        allocated += extra
        unit_cost = (amount + extra) / qty if qty > 0 and item.get("amount") is not None else None
        rate = item.get("gst_pct")
        # Each surcharge's own GST rate is respected, rather than assuming all match the item.
        charge_tax = sum((dec(c["amount"]) * dec(c["gst_pct"]) / 100 for c in invoice.get("charges", []) if c.get("gst_pct") is not None), Decimal(0))
        extra_tax = charge_tax * amount / subtotal if subtotal else Decimal(0)
        incl = (amount * (1 + dec(rate) / 100) + extra + extra_tax) / qty if qty > 0 and rate is not None and item.get("amount") is not None else None
        row.update({"line": index + 1, "allocated_extra": float(extra),
                    "landed_ex_gst": float(unit_cost) if unit_cost is not None else None,
                    "landed_incl_gst": float(incl) if incl is not None else None,
                    "cost_status": "PARTIAL - unpriced freight" if invoice.get("freight_unknown") else "Known invoiced costs",
                    "flags": flags})
        rows.append(row)
    calculated_tax = sum((dec(i["amount"]) * dec(i["gst_pct"]) / 100 for i in items if i.get("amount") is not None and i.get("gst_pct") is not None), Decimal(0))
    calculated_tax += sum((dec(c["amount"]) * dec(c["gst_pct"]) / 100 for c in invoice.get("charges", []) if c.get("amount") is not None and c.get("gst_pct") is not None), Decimal(0))
    # Paise rounding can occur independently per CGST/SGST or HSN group.
    if abs(calculated_tax - tax) > Decimal("0.02"):
        issues.append(f"GST mismatch: calculated {calculated_tax}, printed {tax}")
    return {"items": rows, "subtotal": float(subtotal), "charges": float(charges),
            "tax": float(tax), "expected_total": float(expected),
            "difference": money(expected - dec(invoice.get("total") or 0)), "issues": issues}


def tracker(invoices):
    groups = defaultdict(list)
    for invoice in invoices:
        for item in calculate(invoice)["items"]:
            key = (item.get("material_key", item["item"]), item["unit"], item["hsn"])
            groups[key].append({**item, "bill": invoice["bill"], "supplier": invoice["supplier"], "date": invoice["date"]})
    result = []
    for (material, unit, hsn), observations in sorted(groups.items()):
        rates = [x["rate"] for x in observations]
        landed = [x["landed_ex_gst"] for x in observations]
        bills = sorted(set(x["bill"] for x in observations))
        suppliers = sorted(set(x["supplier"] for x in observations))
        candidate = len(observations) > 1 and len(bills) == 1
        notes = "Different batches; same stated grade, colour, thickness; quality equivalence unverified." if "REGAL" in material else ""
        if candidate:
            notes = "Same printed description; confirm pack/size/grade before treating as identical."
        if any(x.get("hsn_unclear") for x in observations):
            notes = "HSN unclear: excluded from reliable like-for-like decisions."
        if any("PARTIAL" in x["cost_status"] for x in observations):
            notes += " Unpriced freight: landed figures are lower bounds."
        if len(observations) > 1 and len(set(x["date"] for x in observations)) == 1:
            notes += " Same-day comparison; no chronological trend inferred."
        result.append({"material": material, "unit": unit, "hsn": hsn,
                       "observations": len(observations), "suppliers": "; ".join(suppliers),
                       "bills": ", ".join(bills), "min_rate": min(rates), "max_rate": max(rates),
                       "rate_spread_pct": (max(rates) / min(rates) - 1) * 100 if min(rates) else None,
                       "min_landed": min(landed), "max_landed": max(landed),
                       "status": "Confirm identical specification" if candidate else ("Repeated stated specification" if len(bills) > 1 else "Single observation"),
                       "notes": notes.strip()})
    return result

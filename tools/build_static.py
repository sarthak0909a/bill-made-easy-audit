"""Build a static GitHub Pages bundle in docs/ from reviewed data."""
import json
from pathlib import Path
import shutil

from audit import calculate, tracker
from importer import reviewed_data
from tools.build_deliverables import make_workbook

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SHEET_URL = "https://docs.google.com/spreadsheets/d/1RYSP5PtezkP2e5sfQ_iLwf9xi0zn5r9oW90hvhwIJ_g/edit"


def build_static():
    DOCS.mkdir(exist_ok=True)
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")

    invoices = reviewed_data()
    manifest = json.loads((ROOT / "data/manifest.json").read_text(encoding="utf-8"))
    findings = json.loads((ROOT / "data/findings.json").read_text(encoding="utf-8"))

    items = [
        {**item, "supplier": inv["supplier"], "bill": inv["bill"], "invoice_no": inv["invoice_no"]}
        for inv in invoices
        for item in calculate(inv)["items"]
    ]
    state = {
        "invoices": invoices,
        "items": items,
        "prices": tracker(invoices),
        "findings": findings,
        "lines": sum(len(i["items"]) for i in invoices),
        "gross": sum(i["total"] for i in invoices),
    }
    (DOCS / "data.json").write_text(json.dumps(state, indent=2), encoding="utf-8")

    workbook_bytes, _ = make_workbook(invoices, manifest, findings)
    (DOCS / "Bills_Audit.xlsx").write_bytes(workbook_bytes)

    bills_dest = DOCS / "bills"
    bills_dest.mkdir(exist_ok=True)
    for src in (ROOT / "bills").glob("Bill *.jpg"):
        shutil.copy2(src, bills_dest / src.name)

    html = (ROOT / "templates/index.html").read_text(encoding="utf-8")
    # Adapt the UI cleanly for static GitHub Pages hosting
    static_html = html.replace(
        '<span id="mode-badge" class="badge">Loading…</span>\n'
        '      <span id="gemini-badge" class="badge">Checking AI…</span>\n'
        '      <a class="btn" href="/api/export">Export Excel (.xlsx)</a>',
        '<span class="badge ok">GitHub Pages Audit View</span>\n'
        f'      <a class="btn secondary" href="{SHEET_URL}" target="_blank" rel="noopener">Open Live Google Sheet</a>\n'
        '      <a class="btn" href="./Bills_Audit.xlsx" download="Bills_Audit.xlsx">Download Excel (.xlsx)</a>'
    )
    # Replace local upload section with a clear pointer to the live Google Sheet importer / local app
    upload_start = static_html.index('<section class="upload-card">')
    upload_end = static_html.index('</section>', upload_start) + len('</section>')
    static_banner = (
        '<section class="upload-card">\n'
        '      <div>\n'
        '        <strong>Static Audit Dashboard (14 Bills / 33 Line Items / 29 Tracked Specs / 19 Findings)</strong>\n'
        '        <div style="font-size:12px;color:var(--muted)">New bill photo uploads run via the Google Sheet\'s bound Apps Script importer (Drive OCR) or the local Flask app.</div>\n'
        '      </div>\n'
        f'      <a class="btn" href="{SHEET_URL}" target="_blank" rel="noopener">Open Google Sheet Importer</a>\n'
        '    </section>'
    )
    static_html = static_html[:upload_start] + static_banner + static_html[upload_end:]
    # Remove review queue tab/panel in static view and point data/images to relative paths
    static_html = static_html.replace(
        '<button class="tab" data-tab="reviews">Review Queue <span id="review-count"></span></button>', ''
    )
    static_html = static_html.replace(
        '<div class="kpi"><div class="label">Pending Reviews</div><div class="value" id="kpi-reviews">—</div></div>', ''
    )
    static_html = static_html.replace("fetch('/api/state')", "fetch('./data.json')")
    static_html = static_html.replace("`/source/${encodeURIComponent(`Bill ${inv.bill}.jpg`)}`", "`./bills/${encodeURIComponent(`Bill ${inv.bill}.jpg`)}`")
    static_html = static_html.replace(
        "document.getElementById('kpi-reviews').textContent = data.reviews.length;\n"
        "      document.getElementById('review-count').textContent = data.reviews.length ? `(${data.reviews.length})` : '';\n\n"
        "      const modeBadge = document.getElementById('mode-badge');\n"
        "      modeBadge.textContent = data.demo ? 'Demo Replay Mode' : 'Ledger Mode';\n"
        "      modeBadge.className = 'badge ' + (data.demo ? 'warn' : 'ok');\n\n"
        "      const gemBadge = document.getElementById('gemini-badge');\n"
        "      gemBadge.textContent = data.gemini_configured ? 'Gemini API Configured' : 'No GEMINI_API_KEY';\n"
        "      gemBadge.className = 'badge ' + (data.gemini_configured ? 'ok' : '');",
        ""
    )
    static_html = static_html.replace(
        "const reviewsBody = document.getElementById('reviews-body');",
        "const reviewsBody = null; if (reviewsBody) {"
    )
    static_html = static_html.replace(
        "    async function approveReview(",
        "    }\n\n    async function approveReview("
    )
    static_html = static_html.replace(
        "document.getElementById('upload-form').addEventListener",
        "const uf = document.getElementById('upload-form'); if (uf) uf.addEventListener"
    )
    (DOCS / "index.html").write_text(static_html, encoding="utf-8")
    print(f"Built static site in {DOCS}: data.json, Bills_Audit.xlsx, index.html, {len(list(bills_dest.glob('*.jpg')))} photos")


if __name__ == "__main__":
    build_static()

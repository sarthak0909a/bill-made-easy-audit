# Live Google Sheet — installed status

Sheet: <https://docs.google.com/spreadsheets/d/1RYSP5PtezkP2e5sfQ_iLwf9xi0zn5r9oW90hvhwIJ_g/edit>

## What is installed

- All 14 invoices / 33 merchandise lines, charges, invoice reconciliation, 29-group price tracker, 19 findings and source index.
- Bound Apps Script installer (`installBillAudit`) executed successfully in the Sheet owner's session.
- **Keyless Google Drive OCR** configured (`Extraction: Google Drive OCR — no API key needed`).
- Drive API v3 advanced service enabled; Docs scope added.
- Owned Drive folders created automatically: bill sources and a watched inbox with a five-minute trigger.
- Sidebar: `Bill importer → Upload photo / review`.
- Verified against the Sheet's own public export with `python tools/verify_live_sheet.py`.

## Demo

`deliverables/live_sheet_demo.webm` shows a new Bill 12 scan uploaded from the sidebar. Drive OCR runs without an API key, the draft is saved to **Review** with reasons (conflicting invoice number, multiple dates, unreadable courier amount, mismatches), and the audited ledger and tracker remain unchanged.

The **Review** tab keeps one pending draft from that verification plus two rejected duplicate demo drafts. The audited ledger remains exactly 33 lines / ₹7,06,633.

## Optional Gemini vision

In the sidebar, choose **Gemini vision**, enter a key and save. The key is stored in Script Properties and never returned to the sidebar. Drive OCR stays the default and needs no key.

## Rebuilding

If you change the Apps Script source, sidebar or seed:

```powershell
python tools/build_deliverables.py
python tools/build_installer.py
node tests/apps_script.test.cjs
```

Then replace `Code.gs` in the Sheet's Apps Script project with the regenerated `deliverables/Install_Bill_Audit.gs` and run `installBillAudit`. The installer refuses to touch a different spreadsheet and is idempotent on re-run.

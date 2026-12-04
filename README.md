# Bill Made Easy

A 14-invoice audit plus a keyless photo-to-Google-Sheet importer, built for a footwear-material purchase review.

**[Open the live Google Sheet](https://docs.google.com/spreadsheets/d/1RYSP5PtezkP2e5sfQ_iLwf9xi0zn5r9oW90hvhwIJ_g/edit)**

---

## What it does

1. **Audits every bill.** All line items from 14 supplier invoices are in one Sheet: supplier, GSTIN, invoice no, date, item, HSN, qty, unit, rate, GST % and amount.
2. **Prices the real cost per unit.** Freight, packing and courier charges are allocated into each item's landed cost, ex-GST and incl-GST.
3. **Tracks repeat materials.** 29 material specifications are grouped with careful match labels.
4. **Questions what looks wrong.** 19 one-line findings cover rate spreads, missing pages, quantity differences, unpriced freight, faint values, HSN conflicts and payment terms.
5. **Adds new bills automatically.** The Sheet has a bound importer: upload a photo (or drop it in a watched Drive folder) and it extracts line items with **Google Drive OCR — no API key**. Unclear values go to a Review queue instead of being guessed.

**Verified from the live Sheet export:** 14 invoices, 33 merchandise lines, 8 suppliers, ₹7,06,633 printed total, all reconciled.

---

## Demo

| Recording | What it shows |
|---|---|
| [`deliverables/live_sheet_demo.webm`](deliverables/live_sheet_demo.webm) | Real Sheet: new bill uploaded → keyless Drive OCR → unclear values saved to **Review** → audited ledger and tracker unchanged |
| [`deliverables/demo.webm`](deliverables/demo.webm) | Local review app: import, review note, landed costs, duplicate prevention, workbook export |

The live Sheet also contains the evidence directly:

- **Review** — flagged OCR draft with reasons and source link
- **Import Log** — seeded bills and import history
- **OCR Check** — actual Drive OCR text and parsed JSON from a keyless test
- **Read Me** — method, assumptions and limits

> The custom **Bill importer** menu appears for users with **edit** access. Viewers still see all data tabs and the review evidence.

---

## Sheet layout

| Tab | Contents |
|---|---|
| **Line Items** | All requested fields + allocated extras, known landed cost ex/incl GST, review flags, source URL |
| **Charges** | The three stated extra-charge lines, kept out of goods and taxes |
| **Invoices** | Printed total vs recomputed total for each bill |
| **Price Tracker** | 29 stated specifications; repeat-rate spread and landed range |
| **Findings** | 19 one-line observations and questions |
| **Source Index** | Drive URL, file ID and SHA-256 for every source photo |
| **Review / Import Log** | Importer queue and processing history |

---

## Findings worth acting on

| Bill | Finding |
|---|---|
| 01 | Same printed adhesive description: **₹6,800 vs ₹7,430/drum** — confirm grade and pack size |
| 01 | Same printed nail description: **₹200 vs ₹210/kg** |
| 01 | "Continued to page number 2" — continuation page was not supplied |
| 07 | PO says 190 pairs; only **175 pairs** billed |
| 09, 10 | Freight is **TO PAY with no amount**, so landed cost is a lower bound |
| 12 | Faint courier line — **₹220** reconciles with taxable ₹7,136 − goods ₹6,916 |
| 13 | Foam HSN appears as **43082930** and **40082930** — confirm classification |
| 14 | Header says 45-day credit; footer applies interest after 15 days |

Full list: [`deliverables/Findings.md`](deliverables/Findings.md).

---

## How the importer works

- **Provider:** Google Drive OCR by default (no API key). Gemini vision is optional and can be selected in the sidebar with a key.
- **Auto-add:** readable, arithmetically reconciled invoices append automatically and refresh the Price Tracker.
- **Review queue:** missing/faint numbers, HSN conflicts, quantity × rate or GST/total mismatches, duplicate supplier + invoice identities and unpriced TO PAY freight are held for a documented human decision.
- **Duplicates:** exact photo hashes and supplier + invoice identities are blocked.
- **Watcher:** an owned Drive inbox is polled every five minutes (at most four files per run).
- **Safety:** OCR values are never repaired silently; unreadable numbers stay `null` and block approval until corrected.

Setup and rebuild steps: [`LIVE_SHEET_SETUP.md`](LIVE_SHEET_SETUP.md) and [`apps-script/README.md`](apps-script/README.md).

---

## Repository layout

```
app.py                  Local Flask review UI
audit.py                Deterministic reconciliation / allocation / tracker
importer.py             Ledger, validation and extraction (Gemini + replay)
apps-script/            Bound Google Sheets importer (Code, Sidebar, OCR, installer)
  ├─ Code.gs            Menus, Sheets writes, review flow, watcher
  ├─ Ocr.gs             Keyless Drive OCR + conservative parser
  └─ Install.gs         One-file installer for the supplied Sheet
bills/                  14 source invoice photos
data/                   Reviewed transcription, findings, source manifest
deliverables/           Workbook, CSVs, installer, recordings, verification
tests/                  11 Python tests + Apps Script checks
tools/                  Builders, live verification, demo recording
templates/              Local app UI
```

---

## Run the local app

Requires Python 3.11+.

```powershell
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:8765>. The SQLite ledger starts with all 14 reviewed invoices. The local app exports the workbook; the bound Apps Script is what writes directly to Google Sheets.

Optional AI extraction for genuinely new photos:

```powershell
$env:GEMINI_API_KEY = 'your-key'
$env:GEMINI_MODEL = 'gemini-2.5-flash'
python app.py
```

No keys or Google credentials are stored in this repository.

---

## Verification

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
node tests/apps_script.test.cjs
python tools/verify_live_sheet.py
```

- **11 Python tests** — reconciliation, GSTIN checksum, unit costs, paise remainders, mixed charge GST, missing values, line-level arithmetic, auto-import vs review, approval, duplicates, workbook export.
- **Apps Script checks** — 14 source reconciliations, idempotent setup, clean import, review/approval, null guards, duplicate identities, keyless/Gemini configuration, watcher idempotency, OCR parsing, generated installer with target-Sheet guard.
- **Live verification** — the public Sheet export was downloaded and compared with the reviewed data (`deliverables/live_sheet_verification.json`).
- **Real OCR test** — Drive OCR ran keyless on Bill 12; its draft was flagged and withheld (`deliverables/live_ocr_check.json`).

---

## Method and limits

- Net extras are allocated by each item's share of net merchandise value, with the paise remainder on the final line.
- Main comparisons exclude GST on the assumption it is recoverable; inclusive unit costs are also provided.
- Invoice round-off is not distributed into item prices.
- Unknown freight is labelled partial, never replaced with a fictitious zero.
- Matching uses stated grade/design/colour/thickness + HSN + rate unit. Where packs or sizes are unstated, matches are labelled candidates rather than confirmed.
- Bill 01's continuation page is missing, so that invoice's completeness still needs confirmation.
- GSTIN checksums pass; legal registration status was not independently checked.

---

## Data

Source photos and extracted values are the reviewer's own bills, included for traceability. Source hashes are recorded in `data/manifest.json` and the Sheet's **Source Index** tab.

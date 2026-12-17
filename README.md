# جدول (Jadwal)

صوّر فاتورة من الموبايل، شوف البيانات اللي اتقرأت، ونزّل ملف إكسل جاهز.

Invoice photo in, Excel file out. Built for Egyptian accounting offices and small shops:
the page is Arabic and right-to-left, works on a phone, and the file it gives back opens in
Excel and Google Sheets with the numbers already formatted.

Live: https://jadwal-api.onrender.com

## Paused: real invoice photos (Dec 17)

The public page no longer accepts real invoice photos. The reader is the free tier of a
vision model whose terms tell people not to submit sensitive or personal information and say
inputs may be used to improve the product and be reviewed by people. An invoice is someone's
financial and commercial data, so until the reading path is a paid, no-training endpoint, the
only images this build will read are the three synthetic samples in `samples/`.

- `POST /api/extract` takes `sample=nile|samir|delta` and nothing else. An uploaded file is
  refused before it is read or sent anywhere.
- The page says this in Arabic above the sample buttons.
- The v1 demo endpoints are closed and answer 410: `POST /extract` (read any photo),
  `POST/GET/PUT/DELETE /invoices` (kept readings on the host and served them to anyone).
  `POST /extract/text` stays: it runs local rules on text, with no network call and no storage.

Everything else is unchanged and waiting: the Arabic page, the Excel file, the free allowance,
the codes and the price.

## What a customer does

1. Opens the page, taps one button, takes a photo of the invoice (or picks one from the gallery).
2. Sees the fields it read: vendor, invoice number, date, currency, subtotal, VAT, total, and the line items. Every field is editable, and anything doubtful is flagged in Arabic before the file is downloaded.
3. Taps **نزّل ملف إكسل** and gets an `.xlsx` with two working sheets (the invoice, and the items table with a `SUM` total) plus the raw text that was read.

The first **5 invoices are free** on a device. After that the page shows the price and the
payment numbers, and asks for an activation code. Payment is manual: Vodafone Cash or
Instapay transfer, then a code is sent on WhatsApp. There is no card gateway.

## How the reading works

Two engines, in order:

- **Gemini vision** (`GEMINI_MODEL`, default `gemini-3.5-flash`) reads the photo and returns the fields as JSON, together with a full transcription of the page.
- **Tesseract + the rules in `app/parse.py`** is the fallback: when no key is set, or when the model fails. Its answers are marked `engine: "ocr"` and the page warns that the numbers need a closer look.

Every number the model reports is then checked against the transcription: a total that does
not appear in the text it read is flagged, and so is a subtotal + VAT that does not equal the
total, or line items that do not add up to the subtotal. The flag is shown to the person
before the Excel file is made, so the mistake is caught before it lands in the books.

Photos are not stored. The image goes to the Gemini API for reading and that is all; the
only thing kept is the counter in the customer's own cookie.

## The Excel file

`GET`-free, `POST /api/excel` with the fields as the person left them:

- **الفاتورة** — vendor, invoice number, date, currency, subtotal, VAT, total, and any review notes.
- **البنود** — the items table, right-to-left, with a `=SUM()` total row and a frozen header.
- **النص المقروء** — the transcription, so a number can be traced back to the page.

All sheets are RTL, money is `#,##0.00`, and the sheet fits one page wide when printed.

## Endpoints

| Method | Path | What it does |
| --- | --- | --- |
| `GET` | `/` | the page |
| `GET` | `/api/quota` | what this device has left, and the price |
| `POST` | `/api/extract` | one photo in, fields out, takes one from the allowance |
| `POST` | `/api/excel` | the fields in, an `.xlsx` out |
| `POST` | `/api/redeem` | an activation code in, pages added |
| `POST` | `/extract` | the open API from v1: one photo, fields, no allowance (rate limited per address) |
| `POST` | `/extract/text` | the rules on text you already have (this is what the tests use) |
| `POST/GET/PUT/DELETE` | `/invoices…` | the v1 store: read a photo, keep the result, edit, delete |
| `GET` | `/health` | `{"status": "ok", "engine": "gemini"}` |
| `GET` | `/docs` | the generated API page |

## Settings

| Variable | Default | What it is |
| --- | --- | --- |
| `GEMINI_API_KEY` | empty | the vision reader; without it the app falls back to Tesseract |
| `GEMINI_MODEL` | `gemini-3.5-flash` | which model reads the photo |
| `FREE_LIMIT` | `5` | free invoices per device |
| `PRICE_PER_PAGE` / `BULK_PAGES` / `BULK_PRICE` | `10` / `100` / `800` | what the page shows |
| `VODAFONE_NUMBER` / `INSTAPAY_NUMBER` / `WHATSAPP_NUMBER` | Mo's number | where the money goes |
| `COOKIE_SECRET` | dev value | signs the allowance cookie. **Changing it wipes every customer's credit**, so set it once |
| `CODES_FILE` | `/etc/secrets/codes.txt` | activation codes, one per line as `CODE,PAGES` |
| `CODES` | empty | the same list as a variable, comma separated |
| `DB_PATH` | `data/jadwal.db` | the v1 invoice store and the used-code log |
| `RATE_PER_IP_HOUR` | `40` | ceiling per address per hour |

## Codes and money

Make codes with `python scripts/make_codes.py 20 10` (20 codes worth 10 invoices each) and hand
them out after each transfer. A code is single use in the log; the credit it grants lives in
the customer's signed cookie.

The repo carries `app/codes.sha256` — the SHA-256 of each live code, one per line as
`hash,pages`. That keeps the list out of the public repo while still letting the running
service check a code. Codes are 10 characters from a 32-letter alphabet (50 bits), so the
hashes are not worth brute forcing. Keep the plaintext list in `codes.txt` (git-ignored) as
the one Mo hands out.

## Run it locally

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    sudo apt install tesseract-ocr tesseract-ocr-ara   # only for the fallback reader

    COOKIE_SECURE=0 uvicorn app.main:app --reload

Then open http://127.0.0.1:8000. With `GEMINI_API_KEY` unset it uses Tesseract; with it set it
uses the vision model.

    python -m pytest tests -q

## Deploy

The repo ships a `Dockerfile` (Python 3.11 + tesseract with Arabic). On Render it is a Docker
web service on the free plan, built from `main`. Set `GEMINI_API_KEY` and `COOKIE_SECRET` in
the environment, add the codes as a secret file, and deploy.

## What is still manual, and what breaks first

- Payment confirmation and code issuing are manual, by Mo on WhatsApp.
- The free allowance and the paid credit live in a signed cookie, not in a database: the free
  plan has no disk. Clearing cookies gets a device a fresh 5 free invoices, and a code can be
  reused by another device after a container restart wipes the used-code log. Both are
  acceptable at the current volume and both go away with a persistent store.
- The free plan sleeps when nobody uses it, so the first visit of the day can wait ~30-50
  seconds while the service starts.
- `web/` is the older offline demo (Tesseract.js in the browser, no server); it is unchanged
  and is published separately from `gh-pages`.

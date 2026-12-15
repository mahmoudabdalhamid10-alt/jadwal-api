# Jadwal

Invoice photo in, JSON out.

I keep typing invoices into spreadsheets by hand, so I wrote this: it reads the picture with Tesseract, then pulls the fields out with plain rules. No model, no training data. Every number in the answer comes from a line on the page.

Live: https://jadwal-api.onrender.com
API docs: https://jadwal-api.onrender.com/docs

Browser version, no server at all: https://mahmoudabdalhamid10-alt.github.io/jadwal-api/

The same reading runs inside the page. Tesseract.js does the OCR in a worker and `web/parse.js` is `app/parse.py` ported rule for rule, so the fields and `unread_fields` come out the same. Nothing is uploaded. The first visit downloads the OCR engine and the language data (about 11 MB), a service worker keeps them on the device, and after that it works with the network off. The page is in `web/`, and the `gh-pages` branch is that folder published as a static site, so there is no instance to spin down. The server version above stays as it is.

Open the live link, pick a photo of an invoice, press the button, and the fields come back on the page. The same reading is available as JSON from `POST /extract`.

## What it does

`POST /extract` with one invoice image returns the vendor, the date, the currency, the subtotal, the tax, the total and the line items.

If a field is not on the page it comes back as `null` and its name is listed in `unread_fields`. Nothing is guessed, and nothing is filled in from arithmetic.

## Diagrams

![System architecture](docs/architecture.png)

One request comes in on the left. The image goes to the OCR step, the text goes to the rules, and the fields come back as JSON. Everything inside the dashed box is the one Docker container that runs on Render.

![Process](docs/process.png)

The same flow as a business process. The customer sends a photo, the service reads it and extracts the fields, and when a required field is missing the answer still comes back with the nulls and a list of what was missing.

`docs/process.bpmn` is the same diagram as BPMN 2.0 XML, so it opens in any BPMN editor (bpmn-js, Camunda, Signavio) if you want to change it.

## Run it locally

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    sudo apt install tesseract-ocr        # macOS: brew install tesseract

    uvicorn app.main:app --reload

Then open http://127.0.0.1:8000/docs, or use curl:

    curl -X POST http://127.0.0.1:8000/extract \
      -F "file=@samples/invoice_nile_textiles.png"

The answer, with `ocr_text` shortened:

```json
{
  "vendor": "NILE TEXTILES",
  "date": "2026-11-04",
  "currency": "EGP",
  "subtotal": 1200.0,
  "tax": 168.0,
  "total": 1368.0,
  "line_items": [
    {"description": "Cotton shirt", "quantity": 20.0, "unit_price": 45.0, "amount": 900.0},
    {"description": "Cotton trousers", "quantity": 10.0, "unit_price": 30.0, "amount": 300.0}
  ],
  "unread_fields": [],
  "ocr_text": "..."
}
```

### Postman

Import both files from `postman/`:

- `jadwal.postman_collection.json` has three requests: health, extract an image, extract from text.
- `jadwal.postman_environment.json` has `baseUrl`, set to `http://127.0.0.1:8000`.

Point `baseUrl` at `https://jadwal-api.onrender.com` to hit the deployed copy. The image request attaches `samples/invoice_nile_textiles.png`, so pick that file if Postman asks.

Public copy of the collection: https://www.postman.com/mahmoud-sindbad-5575646/jadwal/collection/u48ok6c/jadwal

## How it is put together

Three modules, about 250 lines.

- `app/ocr.py` turns the image into text. One function, one dependency, Tesseract. An image narrower than 1000 pixels is doubled before OCR, because small crops read badly.
- `app/parse.py` has the rules. This is where everything happens.
- `app/main.py` has the endpoints. FastAPI writes the OpenAPI page at `/docs` by itself.

The rules, in the order they run:

1. Vendor: the first line that is not a header word ("invoice", "receipt"), not a label with a colon, and not a line item row.
2. Date: the first date on a line labelled as the date, otherwise the first date on the page. `04/11/2026` is read day first.
3. Currency: the first currency code on the page, otherwise the first currency symbol.
4. Subtotal, tax and total: the last number on the last line carrying that label, or on the line under it when the label stands alone.
5. Line items: a row with a description and then three numbers, quantity, unit price, amount. The description is everything before those three numbers, with a leading row number dropped.

`POST /extract/text` runs the same rules on text you already have. That is how the tests run without an image, and it is also the honest way to show the rules and the OCR are separate.

## Tests

    pytest

20 tests. The rules are tested on text, one test checks the page at `/` comes back as HTML, and one pushes a real sample image through Tesseract and checks the result.

## Docker

    docker build -t jadwal .
    docker run -p 7860:7860 jadwal

The container listens on `PORT` when the host sets one, and on 7860 otherwise.

## Known limits

- A line item needs three numbers on one line. A two column receipt comes back with an empty `line_items`, and the field is listed in `unread_fields`.
- Amounts are reported as printed. Nothing checks that quantity times unit price equals the amount, or that the total equals subtotal plus tax.
- Arabic labels are understood (ضريبة، الإجمالي، المجموع الفرعي) and the container installs the Arabic OCR pack, but Arabic OCR is weaker than English, so expect more nulls on Arabic scans.
- One currency per invoice. A page with two currencies returns the first one found.

## بالعربي

جَدول بياخد صورة فاتورة ويرجّع حقولها JSON: اسم البائع، التاريخ، العملة، المجموع قبل الضريبة، الضريبة، الإجمالي، وبنود الفاتورة.

عملته عشان بكتب الفواتير في الشيت بإيدي. البرنامج بيقرا الصورة بـ Tesseract وبعدين يستخرج الحقول بقواعد مكتوبة، من غير أي موديل. كل رقم في الرد جاي من سطر في الصورة.

لو حقل مش موجود في الصفحة بيرجع `null` واسمه بيتكتب في `unread_fields`. مفيش تخمين ومفيش جمع أو طرح بدل القراءة.

لينك الشغل: https://jadwal-api.onrender.com
صفحة الـ API: https://jadwal-api.onrender.com/docs

### التشغيل

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    sudo apt install tesseract-ocr

    uvicorn app.main:app --reload

افتح http://127.0.0.1:8000/docs، أو من التيرمنال:

    curl -X POST http://127.0.0.1:8000/extract -F "file=@samples/invoice_nile_textiles.png"

### القواعد

1. اسم البائع: أول سطر مش عنوان زي "فاتورة"، ومش سطر فيه نقطتين، ومش سطر من بنود الفاتورة.
2. التاريخ: أول تاريخ على سطر مكتوب فيه كلمة التاريخ، وإلا أول تاريخ في الصفحة. الصيغة 04/11/2026 تتقرا يوم/شهر/سنة.
3. العملة: أول كود عملة في الصفحة (EGP, USD, ...)، وإلا أول رمز عملة.
4. المجموع الفرعي والضريبة والإجمالي: آخر رقم على آخر سطر فيه الكلمة، أو على السطر اللي تحته لو الكلمة لوحدها.
5. البنود: سطر فيه وصف وبعده تلات أرقام: الكمية، سعر الوحدة، الإجمالي. الوصف هو كل اللي قبل التلات أرقام، من غير رقم السطر.

### الحدود

- البند محتاج تلات أرقام في سطر واحد. الفاتورة اللي فيها عمودين بس بترجع `line_items` فاضية والاسم بيتكتب في `unread_fields`.
- الأرقام بتطلع زي ما هي مطبوعة، مفيش تحقق حسابي.
- OCR العربي أضعف من الإنجليزي، فتوقع `null` أكتر في الفواتير العربية.
- عملة واحدة للفاتورة.

## License

MIT

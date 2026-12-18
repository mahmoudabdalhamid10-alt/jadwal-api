"""Reading a page with Gemini. The only module that knows the API."""

import base64
import json
import time
import urllib.error
import urllib.request

from . import config

URL = "{base}/models/{model}:generateContent"

PROMPT = """You read one photo of an invoice, receipt or printed table, usually Egyptian and usually in Arabic. Return the fields as JSON.

Rules:
1. raw_text: transcribe every line you can see, top to bottom, in the language it is printed in. Keep the numbers exactly as printed. This is the evidence for the fields, so leave nothing out.
2. Copy numbers exactly as they are printed. Never compute a number, never add a missing one, never turn a guess into a value. If a field is not on the page, use null.
3. Arabic-Indic digits (٠١٢٣٤٥٦٧٨٩) become Western digits in the numeric fields, but stay as printed in raw_text.
4. date: YYYY-MM-DD. Egyptian invoices write the day first (04/11/2026 is 4 November 2026).
5. currency: the ISO code (EGP, USD, SAR, AED, EUR, GBP). EGP when the page shows جنيه, ج.م or L.E.
6. line_items: one row per printed row that has a description and an amount. quantity and unit_price stay null when the page does not print them. Do not invent rows and do not add a totals row.
7. subtotal is the amount before tax (المجموع قبل الضريبة / الخاضع للضريبة). tax is the VAT amount (ضريبة القيمة المضافة / ض.ق.م). total is what is due (الإجمالي / المجموع الكلي / المطلوب). A tax registration number is not an amount.
8. unclear: name every field you had to work hard to read, so a person can check it. Use the field names above.
"""

SCHEMA = {
    "type": "object",
    "properties": {
        "raw_text": {"type": "string"},
        "vendor": {"type": "string", "nullable": True},
        "invoice_number": {"type": "string", "nullable": True},
        "date": {"type": "string", "nullable": True},
        "currency": {"type": "string", "nullable": True},
        "subtotal": {"type": "number", "nullable": True},
        "tax": {"type": "number", "nullable": True},
        "total": {"type": "number", "nullable": True},
        "line_items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "description": {"type": "string"},
                    "quantity": {"type": "number", "nullable": True},
                    "unit_price": {"type": "number", "nullable": True},
                    "amount": {"type": "number", "nullable": True},
                },
                "required": ["description"],
            },
        },
        "unclear": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["raw_text"],
}


# The free tier answers 429 in bursts, and each failed attempt costs the person a minute of
# waiting. After two failures in a row we stop asking for a while and read with tesseract, so
# the answer comes back in seconds instead of stalling on a key that is out of quota.
FAILS_BEFORE_SKIP = 2
SKIP_SECONDS = 600
_failures = 0
_skip_until = 0.0


def available() -> bool:
    return bool(config.GEMINI_API_KEY) and time.time() >= _skip_until


def note_failure() -> None:
    global _failures, _skip_until
    _failures += 1
    if _failures >= FAILS_BEFORE_SKIP:
        _skip_until = time.time() + SKIP_SECONDS
        _failures = 0


def note_success() -> None:
    global _failures
    _failures = 0


def _post(body: dict, timeout: int) -> dict:
    url = URL.format(base=config.GEMINI_BASE, model=config.GEMINI_MODEL)
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": config.GEMINI_API_KEY,
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return json.load(answer)


def read(image: bytes, mime: str) -> dict:
    """Send the photo and get the fields back. Raises on anything that is not an answer."""
    try:
        return _read(image, mime)
    except Exception:
        note_failure()
        raise
    else:
        note_success()


def _read(image: bytes, mime: str) -> dict:
    body = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": PROMPT},
                    {"inline_data": {"mime_type": mime, "data": base64.b64encode(image).decode("ascii")}},
                ],
            }
        ],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
            "responseSchema": SCHEMA,
            "maxOutputTokens": 8192,
        },
    }
    try:
        answer = _post(body, config.GEMINI_TIMEOUT)
    except urllib.error.HTTPError as error:
        # a model that does not take thinkingConfig is the only thing worth retrying
        if error.code != 400:
            raise
        answer = _post(body, config.GEMINI_TIMEOUT)
    text = answer["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text)

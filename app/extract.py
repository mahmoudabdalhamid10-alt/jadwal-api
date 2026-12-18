"""Image in, fields out. Gemini reads it; tesseract is the fallback when it is not there."""

import io
import re
import threading

from fastapi import HTTPException
from PIL import Image, ImageOps

from . import config, gemini, parse
from .models import Invoice, LineItem

# a phone photo is 3000-4000 px wide; 1800 keeps the small print and the upload small
MAX_SIDE = 1800

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

def _bounded(fn, seconds: int, *args):
    """Run one step with a wall-clock ceiling. A step that never answers is a step we drop."""
    box: dict = {}

    def run():
        try:
            box["value"] = fn(*args)
        except BaseException as exc:  # noqa: BLE001 - handed back to the caller unchanged
            box["error"] = exc

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        raise TimeoutError(f"gave up after {seconds}s")
    if "error" in box:
        raise box["error"]
    return box["value"]


FIELD_AR = {
    "vendor": "المورد",
    "invoice_number": "رقم الفاتورة",
    "date": "التاريخ",
    "currency": "العملة",
    "subtotal": "المجموع الفرعي",
    "tax": "الضريبة",
    "total": "الإجمالي",
}


def prepare(data: bytes) -> tuple[bytes, str]:
    """Turn whatever the phone sent into a JPEG the model can read."""
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except Exception as exc:  # noqa: BLE001 - any failure here is the same answer to the person
        raise HTTPException(status_code=400, detail="مش قادر أفتح الصورة. ابعتها JPG أو PNG أو WEBP.") from exc
    image = ImageOps.exif_transpose(image).convert("RGB")
    width, height = image.size
    side = max(width, height)
    if side > MAX_SIDE:
        scale = MAX_SIDE / side
        image = image.resize((max(1, int(width * scale)), max(1, int(height * scale))), Image.LANCZOS)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=88, optimize=True)
    return out.getvalue(), "image/jpeg"


def _digits(value: str) -> str:
    return re.sub(r"\D", "", str(value).translate(ARABIC_DIGITS))


def _number_in(value: float, text_digits: str) -> bool:
    """Is this number actually on the page we read?"""
    if not text_digits:
        return False
    return any(v and v in text_digits for v in (_digits(f"{value:.2f}"), _digits(f"{value:g}")))


def _clean_number(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value).translate(ARABIC_DIGITS).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _clean_text(value) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).split()).strip(" .:-|")
    if not text or text.lower() in {"null", "none", "-"}:
        return None
    return text


def _from_gemini(payload: dict) -> Invoice:
    items = []
    for row in payload.get("line_items") or []:
        description = _clean_text(row.get("description"))
        if not description:
            continue
        items.append(
            LineItem(
                description=description,
                quantity=_clean_number(row.get("quantity")),
                unit_price=_clean_number(row.get("unit_price")),
                amount=_clean_number(row.get("amount")),
            )
        )
    invoice = Invoice(
        vendor=_clean_text(payload.get("vendor")),
        invoice_number=_clean_text(payload.get("invoice_number")),
        date=_clean_text(payload.get("date")),
        currency=(_clean_text(payload.get("currency")) or "").upper()[:3] or None,
        subtotal=_clean_number(payload.get("subtotal")),
        tax=_clean_number(payload.get("tax")),
        total=_clean_number(payload.get("total")),
        line_items=items,
        engine="gemini",
        ocr_text=payload.get("raw_text") or None,
    )
    for name in payload.get("unclear") or []:
        field = str(name).strip().lower().replace(" ", "_")
        label = FIELD_AR.get(field, field)
        invoice.warnings.append(f"{label}: مش واضح في الصورة، راجعه قبل ما تنزّل الملف")
    return invoice


def _from_tesseract(image: bytes) -> Invoice:
    """OCR the 1800 px JPEG that prepare() made, not the original phone photo."""
    from . import ocr  # imported here so a host without tesseract still starts

    try:
        text = _bounded(ocr.read_text, config.OCR_DEADLINE, image)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail="القراءة التلقائية متوقفة دلوقتي. جرّب تاني بعد شوية.") from exc
    if not text.strip():
        raise HTTPException(status_code=422, detail="مفيش كلام مقروء في الصورة. صوّرها تاني وإضاءة أحسن.")
    invoice = parse.parse_invoice(text)
    invoice.engine = "ocr"
    invoice.warnings.append("القراءة تمت ببرنامج نصي مش موديل ذكي، فالأرقام ممكن تحتاج مراجعة أكتر.")
    return invoice


def _check_numbers(invoice: Invoice) -> None:
    """A number the model reports but does not transcribe is the one we do not trust."""
    digits = _digits(invoice.ocr_text or "")
    if not digits:
        return
    for name in ("subtotal", "tax", "total"):
        value = getattr(invoice, name)
        if value is None:
            continue
        if not _number_in(value, digits):
            invoice.warnings.append(f"{FIELD_AR[name]}: الرقم {value:,.2f} مش موجود في النص المقروء، راجعه")
    for item in invoice.line_items:
        if item.amount is not None and not _number_in(item.amount, digits):
            invoice.warnings.append(f"بند «{item.description[:40]}»: الإجمالي {item.amount:,.2f} مش موجود في النص المقروء")


def _check_sums(invoice: Invoice) -> None:
    if invoice.subtotal is not None and invoice.tax is not None and invoice.total is not None:
        if abs(invoice.subtotal + invoice.tax - invoice.total) > 0.75:
            invoice.warnings.append(
                f"المجموع الفرعي + الضريبة ({invoice.subtotal + invoice.tax:,.2f}) مش مساوي الإجمالي ({invoice.total:,.2f})"
            )
    amounts = [item.amount for item in invoice.line_items if item.amount is not None]
    if not amounts:
        return
    total_rows = sum(amounts)
    reference = invoice.subtotal if invoice.subtotal is not None else invoice.total
    if reference is not None and abs(total_rows - reference) > 0.75:
        label = "المجموع الفرعي" if invoice.subtotal is not None else "الإجمالي"
        invoice.warnings.append(
            f"مجموع البنود ({total_rows:,.2f}) مش مساوي {label} ({reference:,.2f})، يمكن فيه بند مش مقروء"
        )


def read(data: bytes) -> Invoice:
    """Read one photo. Gemini when the key is there, tesseract when it is not."""
    image, mime = prepare(data)
    if gemini.available():
        try:
            invoice = _from_gemini(_bounded(gemini.read, config.GEMINI_DEADLINE, image, mime))
        except Exception:  # noqa: BLE001 - a model that is down must not take the product down
            invoice = _from_tesseract(image)
        else:
            _check_numbers(invoice)
            _check_sums(invoice)
            return invoice.mark_unread()
    invoice = _from_tesseract(image)
    _check_numbers(invoice)
    _check_sums(invoice)
    return invoice.mark_unread()

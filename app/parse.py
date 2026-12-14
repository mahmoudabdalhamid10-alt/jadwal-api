"""Rules that turn invoice text into fields. All plain string work."""

import re

from .models import Invoice, LineItem

# A line with one of these words is a label or a header, not a company name.
NOT_A_VENDOR = (
    "invoice",
    "receipt",
    "tax invoice",
    "statement",
    "bill to",
    "فاتورة",
    "إيصال",
    "ايصال",
)

DATE_LABELS = ("invoice date", "date", "issued", "التاريخ", "تاريخ")
SUBTOTAL_LABELS = ("subtotal", "sub total", "net total", "المجموع الفرعي", "قبل الضريبة")
TAX_LABELS = ("vat", "tax", "ضريبة", "ض.ق.م")
# a registration number is not a tax amount
TAX_NOT_AMOUNT = ("tax id", "vat no", "vat reg", "tax no", "tax reg", "رقم ضريبي")
TOTAL_LABELS = ("grand total", "total due", "amount due", "total", "المجموع الكلي", "الإجمالي", "الاجمالي")

CURRENCY_CODES = ("EGP", "USD", "EUR", "GBP", "SAR", "AED", "QAR", "KWD")
CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "ج.م": "EGP", "ر.س": "SAR"}

# A number, with an optional thousands separator and an optional decimal part.
NUMBER = re.compile(r"-?(?:\d{1,3}(?:[,.]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)")

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _to_number(raw: str) -> float | None:
    # invoices write 1,368.00 and 1.368,00 and 45,50, so both separators are handled
    text = raw.replace(" ", "").replace("\u00a0", "")
    if "," in text and "." in text:
        # the last separator is the decimal one
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        head, _, tail = text.rpartition(",")
        # "1,368" is one thousand, "45,50" is forty five and a half
        text = text.replace(",", ".") if len(tail) == 2 else text.replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def _amounts(line: str) -> list[float]:
    return [value for value in (_to_number(m.group()) for m in NUMBER.finditer(line)) if value is not None]


def _iso(year: int, month: int, day: int) -> str | None:
    if not (1 <= month <= 12 and 1 <= day <= 31 and 1990 <= year <= 2100):
        return None
    if month == 2 and day > 29:
        return None
    if month in (4, 6, 9, 11) and day > 30:
        return None
    return f"{year:04d}-{month:02d}-{day:02d}"


def _date_on(line: str) -> str | None:
    match = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", line)
    if match:
        return _iso(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    match = re.search(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b", line)
    if match:
        # day first: 04/11/2026 is 4 November, which is how invoices here are written
        return _iso(int(match.group(3)), int(match.group(2)), int(match.group(1)))
    match = re.search(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})\b", line)
    if match and match.group(2)[:3].lower() in MONTHS:
        return _iso(int(match.group(3)), MONTHS[match.group(2)[:3].lower()], int(match.group(1)))
    match = re.search(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})\b", line)
    if match and match.group(1)[:3].lower() in MONTHS:
        return _iso(int(match.group(3)), MONTHS[match.group(1)[:3].lower()], int(match.group(2)))
    return None


def _vendor(lines: list[str]) -> str | None:
    """The first line that is not a header word, a total or a line item."""
    for line in lines:
        low = line.lower()
        if not re.search(r"[A-Za-z\u0600-\u06FF]", line):
            continue
        if ":" in line:
            continue
        if any(word in low for word in DATE_LABELS + SUBTOTAL_LABELS + TAX_LABELS + TOTAL_LABELS):
            continue
        if len(_amounts(line)) >= 3:
            continue
        # two columns sometimes land on one line, as in "NILE TEXTILES INVOICE"
        name = line
        for word in NOT_A_VENDOR:
            name = re.sub(rf"\s*{re.escape(word)}\s*$", "", name, flags=re.IGNORECASE)
        if any(word in name.lower() for word in NOT_A_VENDOR):
            continue
        name = " ".join(name.split()).strip(" .,-|")
        if re.search(r"[A-Za-z\u0600-\u06FF]{2,}", name):
            return name
    return None


def _date(lines: list[str]) -> str | None:
    """The first date on the page, preferring a line that is labelled as the invoice date."""
    for line in lines:
        if any(label in line.lower() for label in DATE_LABELS):
            found = _date_on(line)
            if found:
                return found
    for line in lines:
        found = _date_on(line)
        if found:
            return found
    return None


def _currency(text: str) -> str | None:
    for code in CURRENCY_CODES:
        if re.search(rf"\b{code}\b", text, re.IGNORECASE):
            return code
    for symbol, code in CURRENCY_SYMBOLS.items():
        if symbol in text:
            return code
    return None


def _labelled_amount(lines: list[str], labels: tuple[str, ...], skip: tuple[str, ...] = ()) -> float | None:
    """The last number on the last line that carries one of these labels, or on the line under it."""
    for index in range(len(lines) - 1, -1, -1):
        low = lines[index].lower()
        if any(word in low for word in skip):
            continue
        if not any(word in low for word in labels):
            continue
        amounts = _amounts(lines[index])
        if amounts:
            return amounts[-1]
        # some invoices put the label on one line and the amount under it
        if index + 1 < len(lines):
            below = _amounts(lines[index + 1])
            if len(below) == 1:
                return below[0]
    return None


def _line_items(lines: list[str]) -> list[LineItem]:
    # description, then quantity, unit price and amount
    items = []
    for line in lines:
        low = line.lower()
        if any(word in low for word in NOT_A_VENDOR + SUBTOTAL_LABELS + TAX_LABELS + TOTAL_LABELS):
            continue
        if _date_on(line):
            continue
        numbers = list(NUMBER.finditer(line))
        if len(numbers) < 3:
            continue
        description = line[: numbers[-3].start()].strip(" .:-|*\t")
        description = re.sub(r"^\d{1,3}\s+", "", description)
        description = " ".join(description.split())
        if not re.search(r"[A-Za-z\u0600-\u06FF]", description):
            continue
        quantity, unit_price, amount = (_to_number(m.group()) for m in numbers[-3:])
        if min(quantity, unit_price, amount) <= 0:
            # a row of a real invoice has a positive quantity and a positive amount
            continue
        items.append(
            LineItem(description=description, quantity=quantity, unit_price=unit_price, amount=amount)
        )
    return items


def parse_invoice(text: str) -> Invoice:
    """Run the rules over the text and return what was found."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    invoice = Invoice(
        vendor=_vendor(lines),
        date=_date(lines),
        currency=_currency(text),
        subtotal=_labelled_amount(lines, SUBTOTAL_LABELS),
        tax=_labelled_amount(lines, TAX_LABELS, skip=TAX_NOT_AMOUNT),
        total=_labelled_amount(lines, TOTAL_LABELS, skip=SUBTOTAL_LABELS),
        line_items=_line_items(lines),
        ocr_text=text,
    )
    wanted = ("vendor", "date", "currency", "subtotal", "tax", "total")
    invoice.unread_fields = [name for name in wanted if getattr(invoice, name) is None]
    if not invoice.line_items:
        invoice.unread_fields.append("line_items")
    return invoice

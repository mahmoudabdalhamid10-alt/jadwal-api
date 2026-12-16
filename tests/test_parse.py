"""The rules, tested on text so nothing here needs an image."""

from app.parse import parse_invoice

PLAIN = """NILE TEXTILES
12 Corniche El Nil, Cairo
INVOICE
Date: 04/11/2026
Description Qty Unit price Amount
1 Cotton shirt 20 45.00 900.00
Subtotal 1,200.00 EGP
VAT 14% 168.00
Total 1,368.00
"""


def test_reads_a_plain_invoice():
    invoice = parse_invoice(PLAIN)
    assert invoice.vendor == "NILE TEXTILES"
    assert invoice.date == "2026-11-04"
    assert invoice.currency == "EGP"
    assert invoice.subtotal == 1200.0
    assert invoice.tax == 168.0
    assert invoice.total == 1368.0
    assert invoice.unread_fields == ["invoice_number"]


def test_vendor_merged_with_the_header_word():
    assert parse_invoice("NILE TEXTILES INVOICE\nTotal 10.00").vendor == "NILE TEXTILES"


def test_header_line_alone_is_not_a_vendor():
    assert parse_invoice("TAX INVOICE\nDelta Supplies\nTotal 10.00").vendor == "Delta Supplies"


def test_day_first_date():
    assert parse_invoice("Date: 04/11/2026").date == "2026-11-04"
    assert parse_invoice("Date: 2026-11-04").date == "2026-11-04"
    assert parse_invoice("Invoice date: 18 Nov 2026").date == "2026-11-18"


def test_impossible_date_is_not_a_date():
    assert parse_invoice("Date: 31/02/2026").date is None


def test_thousands_separator():
    assert parse_invoice("Total 1,368.00").total == 1368.0
    assert parse_invoice("Total 1.368,00").total == 1368.0


def test_total_is_not_the_subtotal():
    text = "Subtotal 100.00\nVAT 14.00\nTotal 114.00"
    invoice = parse_invoice(text)
    assert (invoice.subtotal, invoice.tax, invoice.total) == (100.0, 14.0, 114.0)


def test_tax_number_is_not_a_tax_amount():
    text = "Samir Trading\nTax ID 512-345-678\nTotal 420.00"
    assert parse_invoice(text).tax is None


def test_label_with_the_amount_under_it():
    assert parse_invoice("Total\n250.00 EGP").total == 250.0


def test_missing_field_is_reported_not_guessed():
    invoice = parse_invoice("Delta Supplies\nTotal 250.00")
    assert invoice.tax is None
    assert "tax" in invoice.unread_fields


def test_line_item_needs_three_numbers():
    invoice = parse_invoice("Printer paper 180.00\nTotal 180.00")
    assert invoice.line_items == []
    assert "line_items" in invoice.unread_fields


def test_line_item_row():
    invoice = parse_invoice("1 Steel bolts M8 500 0.40 200.00")
    item = invoice.line_items[0]
    assert item.description == "Steel bolts M8"
    assert (item.quantity, item.unit_price, item.amount) == (500.0, 0.40, 200.00)


def test_arabic_labels():
    text = "شركة النور\nفاتورة\nالتاريخ: 2026-11-04\nالمجموع الفرعي 100.00\nضريبة 14.00\nالإجمالي 114.00"
    invoice = parse_invoice(text)
    assert invoice.date == "2026-11-04"
    assert (invoice.subtotal, invoice.tax, invoice.total) == (100.0, 14.0, 114.0)


def test_currency_from_symbol():
    assert parse_invoice("Total $420.00").currency == "USD"
    assert parse_invoice("Total 420.00 EGP").currency == "EGP"


def test_empty_text_has_nothing_to_read():
    invoice = parse_invoice("")
    assert invoice.vendor is None
    assert invoice.unread_fields == [
        "vendor",
        "invoice_number",
        "date",
        "currency",
        "subtotal",
        "tax",
        "total",
        "line_items",
    ]

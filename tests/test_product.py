"""The product endpoints, with the reader replaced by a fixed answer."""

import io
import os

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import extract, main
from app.models import Invoice, LineItem


def photo() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (900, 1200), "white").save(buffer, "PNG")
    return buffer.getvalue()


@pytest.fixture()
def client(monkeypatch):
    answer = Invoice(
        vendor="شركة النيل للأقمشة",
        invoice_number="INV-2026-77",
        date="2026-11-04",
        currency="EGP",
        subtotal=1200.0,
        tax=168.0,
        total=1368.0,
        line_items=[
            LineItem(description="قماش قطن", quantity=20, unit_price=45, amount=900),
            LineItem(description="بنطلون قطن", quantity=10, unit_price=30, amount=300),
        ],
        engine="gemini",
        ocr_text="شركة النيل للأقمشة\nINV-2026-77\n1,200.00\n168.00\n1,368.00",
    ).mark_unread()
    monkeypatch.setattr(extract, "read", lambda data: answer)
    monkeypatch.setattr(main.extract, "read", lambda data: answer)
    with TestClient(main.app) as test_client:
        yield test_client


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_page_is_arabic_and_rtl(client):
    page = client.get("/")
    assert page.status_code == 200
    assert 'dir="rtl"' in page.text
    assert "جدول" in page.text


def test_quota_starts_with_five_free(client):
    data = client.get("/api/quota").json()
    assert data["quota"]["free_left"] == 5
    assert data["pay"]["price_per_page"]
    assert data["pay"]["vodafone"]


def test_extract_returns_fields_and_uses_one_free_invoice(client):
    response = client.post("/api/extract", files={"file": ("a.png", photo(), "image/png")})
    assert response.status_code == 200
    body = response.json()
    assert body["invoice"]["vendor"] == "شركة النيل للأقمشة"
    assert body["invoice"]["total"] == 1368.0
    assert len(body["invoice"]["line_items"]) == 2
    assert body["quota"]["free_left"] == 4


def test_the_sixth_invoice_asks_for_money(client):
    for _ in range(5):
        assert client.post("/api/extract", files={"file": ("a.png", photo(), "image/png")}).status_code == 200
    blocked = client.post("/api/extract", files={"file": ("a.png", photo(), "image/png")})
    assert blocked.status_code == 402
    assert blocked.json()["error"] == "quota"


def test_a_code_opens_the_door_again(client):
    for _ in range(5):
        client.post("/api/extract", files={"file": ("a.png", photo(), "image/png")})
    assert client.post("/api/extract", files={"file": ("a.png", photo(), "image/png")}).status_code == 402

    redeemed = client.post("/api/redeem", json={"code": "jdw test abcd"})
    assert redeemed.status_code == 200
    assert redeemed.json()["quota"]["paid_left"] == 5

    again = client.post("/api/extract", files={"file": ("a.png", photo(), "image/png")})
    assert again.status_code == 200
    assert again.json()["quota"]["paid_left"] == 4


def test_a_bad_code_says_so(client):
    response = client.post("/api/redeem", json={"code": "JDW-NOPE-NOPE"})
    assert response.status_code == 400
    assert "مش موجود" in response.json()["message"]


def test_excel_is_a_real_workbook(client):
    payload = {
        "vendor": "شركة النيل للأقمشة",
        "invoice_number": "INV-2026-77",
        "date": "2026-11-04",
        "currency": "EGP",
        "subtotal": 1200,
        "tax": 168,
        "total": 1368,
        "line_items": [{"description": "قماش قطن", "quantity": 20, "unit_price": 45, "amount": 900}],
        "warnings": ["راجع الإجمالي"],
        "ocr_text": "سطر\nسطر تاني",
    }
    response = client.post("/api/excel", json=payload)
    assert response.status_code == 200
    assert response.content[:2] == b"PK"

    from openpyxl import load_workbook

    book = load_workbook(io.BytesIO(response.content))
    assert book.sheetnames == ["الفاتورة", "البنود", "النص المقروء"]
    head = book["الفاتورة"]
    assert head.sheet_view.rightToLeft is True
    assert head["B3"].value == "شركة النيل للأقمشة"
    items = book["البنود"]
    assert items["B2"].value == "قماش قطن"
    assert items["E2"].value == 900


def test_numbers_that_are_not_on_the_page_are_flagged():
    invoice = extract._from_gemini(
        {
            "raw_text": "شركة النيل\n1,200.00\n1,368.00",
            "vendor": "شركة النيل",
            "subtotal": 1200,
            "total": 1368,
            "tax": 999,
            "line_items": [{"description": "قماش", "amount": 777}],
        }
    )
    extract._check_numbers(invoice)
    notes = " ".join(invoice.warnings)
    assert "الضريبة" in notes
    assert "777" in notes


def test_a_total_that_does_not_add_up_is_flagged():
    invoice = Invoice(subtotal=1200, tax=168, total=1500, engine="gemini")
    extract._check_sums(invoice)
    assert any("مش مساوي" in note for note in invoice.warnings)


def test_legacy_text_endpoint_still_works(client):
    text = "NILE TEXTILES INVOICE\nInvoice date 04/11/2026\nCotton shirt 20 45.00 900.00\nTotal 900.00"
    body = client.post("/extract/text", json={"text": text}).json()
    assert body["vendor"] == "NILE TEXTILES"
    assert body["date"] == "2026-11-04"
    assert body["total"] == 900.0


def test_a_hashed_code_from_the_repo_redeems(client, tmp_path, monkeypatch):
    import hashlib
    import re

    from app import codes

    code = "JDW-AB2CD-EF3GH"
    key = re.sub(r"[^A-Z0-9]", "", code.upper())
    listing = tmp_path / "codes.sha256"
    listing.write_text(hashlib.sha256(key.encode()).hexdigest() + ",7\n")
    monkeypatch.setattr(codes, "HASHED", listing)
    monkeypatch.setattr(codes, "used", lambda _code: False)
    monkeypatch.setattr(codes, "mark", lambda *a, **k: None)

    response = client.post("/api/redeem", json={"code": "jdw ab2cd ef3gh"})
    assert response.status_code == 200
    assert response.json()["quota"]["paid_left"] == 7

"""The product endpoints, with the reader replaced by a fixed answer.

Real photos are closed in this build: the only images it will read are the synthetic
samples that ship with the repo, so every test here asks for a sample by name.
"""

import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app import extract, main
from app.models import Invoice, LineItem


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
    monkeypatch.setattr(main.extract, "read", lambda data: answer)
    with TestClient(main.app) as test_client:
        yield test_client


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_page_is_arabic_rtl_and_says_photos_are_paused(client):
    page = client.get("/")
    assert page.status_code == 200
    assert 'dir="rtl"' in page.text
    assert "جدول" in page.text
    assert "استقبال الفواتير الحقيقية موقوف" in page.text
    assert 'type="file"' not in page.text


def test_samples_are_listed(client):
    samples = client.get("/api/samples").json()["samples"]
    assert [item["id"] for item in samples] == ["nile", "samir", "delta"]


def test_a_sample_is_read_and_returns_fields(client):
    response = client.post("/api/extract", data={"sample": "nile"})
    assert response.status_code == 200
    body = response.json()
    assert body["invoice"]["vendor"] == "شركة النيل للأقمشة"
    assert body["invoice"]["total"] == 1368.0
    assert len(body["invoice"]["line_items"]) == 2


def test_a_real_photo_is_refused(client):
    photo = io.BytesIO()
    from PIL import Image

    Image.new("RGB", (600, 800), "white").save(photo, "PNG")
    response = client.post("/api/extract", files={"file": ("mine.png", photo.getvalue(), "image/png")})
    assert response.status_code in (400, 422)
    assert "التجريبية" in response.text


def test_an_unknown_sample_is_refused(client):
    response = client.post("/api/extract", data={"sample": "somebody-else"})
    assert response.status_code == 400


def test_quota_endpoint_still_reports_the_offer(client):
    data = client.get("/api/quota").json()
    assert data["quota"]["free_total"] == 5
    assert data["pay"]["vodafone"]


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
    book = load_workbook(io.BytesIO(response.content))
    assert book.sheetnames == ["الفاتورة", "البنود", "النص المقروء"]
    assert book["الفاتورة"].sheet_view.rightToLeft is True
    assert book["الفاتورة"]["B3"].value == "شركة النيل للأقمشة"
    assert book["البنود"]["E2"].value == 900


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


def test_text_rules_endpoint_still_works(client):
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

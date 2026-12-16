"""The endpoints, including one real image through tesseract."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import store
from app.main import app

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
client = TestClient(app)


@pytest.fixture
def db(tmp_path, monkeypatch):
    """A file per test, so one test never sees what another one saved."""
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "invoices.db")
    store.init()
    return TestClient(app)


def save(client, name="invoice_nile_textiles.png"):
    with open(SAMPLES / name, "rb") as handle:
        return client.post("/invoices", files={"file": (name, handle, "image/png")})


def test_root_is_the_page():
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "جدول" in response.text


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_extract_text():
    response = client.post("/extract/text", json={"text": "NILE TEXTILES\nTotal 1,368.00 EGP"})
    assert response.status_code == 200
    body = response.json()
    assert body["vendor"] == "NILE TEXTILES"
    assert body["total"] == 1368.0


def test_extract_image():
    with open(SAMPLES / "invoice_nile_textiles.png", "rb") as handle:
        response = client.post("/extract", files={"file": ("invoice.png", handle, "image/png")})
    assert response.status_code == 200
    body = response.json()
    assert body["vendor"] == "NILE TEXTILES"
    assert body["total"] == 1368.0
    assert len(body["line_items"]) == 2


def test_not_an_image():
    response = client.post("/extract", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert response.status_code == 400


def test_save_an_invoice(db):
    response = save(db)
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["vendor"] == "NILE TEXTILES"
    assert body["total"] == 1368.0
    assert "vendor" not in body["unread_fields"]
    assert "total" not in body["unread_fields"]
    assert body["created_at"] and body["updated_at"]
    assert "NILE TEXTILES" in body["ocr_text"]


def test_extract_keeps_nothing(db):
    with open(SAMPLES / "invoice_nile_textiles.png", "rb") as handle:
        db.post("/extract", files={"file": ("invoice.png", handle, "image/png")})
    assert db.get("/invoices").json() == []


def test_list_is_newest_first(db):
    save(db, "invoice_nile_textiles.png")
    save(db, "invoice_samir_trading.png")
    response = db.get("/invoices")
    assert response.status_code == 200
    assert [row["vendor"] for row in response.json()] == ["Samir Trading Co", "NILE TEXTILES"]


def test_get_one_invoice(db):
    invoice_id = save(db).json()["id"]
    response = db.get(f"/invoices/{invoice_id}")
    assert response.status_code == 200
    assert response.json()["id"] == invoice_id


def test_edit_a_field(db):
    saved = save(db, "receipt_delta_supplies.png").json()
    assert {"subtotal", "tax"} <= set(saved["unread_fields"])
    response = db.put(f"/invoices/{saved['id']}", json={"subtotal": 250.0, "tax": 0.0})
    assert response.status_code == 200
    body = response.json()
    assert body["subtotal"] == 250.0
    assert body["tax"] == 0.0
    assert "subtotal" not in body["unread_fields"]
    assert "tax" not in body["unread_fields"]
    assert body["ocr_text"] == saved["ocr_text"]


def test_edit_leaves_the_fields_it_was_not_sent(db):
    saved = save(db, "invoice_samir_trading.png").json()
    body = db.put(f"/invoices/{saved['id']}", json={"vendor": "Samir Trading Co."}).json()
    assert body["vendor"] == "Samir Trading Co."
    assert body["currency"] == saved["currency"]
    assert body["total"] == saved["total"]
    assert body["line_items"] == saved["line_items"]
    assert body["ocr_text"] == saved["ocr_text"]
    assert body["updated_at"] >= saved["updated_at"]


def test_edit_line_items(db):
    saved = save(db).json()
    items = [{"description": "Cotton shirt", "quantity": 20.0, "unit_price": 45.0, "amount": 900.0}]
    body = db.put(f"/invoices/{saved['id']}", json={"line_items": items}).json()
    assert body["line_items"] == items


def test_delete_then_it_is_gone(db):
    invoice_id = save(db).json()["id"]
    assert db.delete(f"/invoices/{invoice_id}").status_code == 204
    assert db.get(f"/invoices/{invoice_id}").status_code == 404
    assert db.get("/invoices").json() == []


def test_unknown_id_is_404(db):
    assert db.get("/invoices/999").status_code == 404
    assert db.put("/invoices/999", json={"vendor": "x"}).status_code == 404
    assert db.delete("/invoices/999").status_code == 404


def test_saved_invoice_is_still_there_after_a_restart(db):
    invoice_id = save(db).json()["id"]
    store.init()  # what the app does on startup, over the same file
    assert db.get(f"/invoices/{invoice_id}").status_code == 200

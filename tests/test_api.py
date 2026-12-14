"""The endpoints, including one real image through tesseract."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
client = TestClient(app)


def test_root_is_the_page():
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "جدول" in response.text


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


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

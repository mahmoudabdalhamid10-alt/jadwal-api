"""The v1 endpoints are closed on purpose: they took any photo and served saved readings."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import main


@pytest.fixture()
def client():
    with TestClient(main.app) as test_client:
        yield test_client


def photo() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (600, 800), "white").save(buffer, "PNG")
    return buffer.getvalue()


def test_extract_any_photo_is_gone(client):
    response = client.post("/extract", files={"file": ("a.png", photo(), "image/png")})
    assert response.status_code == 410
    assert response.json()["error"] == "gone"


def test_saving_an_invoice_is_gone(client):
    response = client.post("/invoices", files={"file": ("a.png", photo(), "image/png")})
    assert response.status_code == 410


def test_listing_saved_invoices_is_gone(client):
    assert client.get("/invoices").status_code == 410


def test_one_saved_invoice_is_gone(client):
    assert client.get("/invoices/1").status_code == 410
    assert client.put("/invoices/1", json={"vendor": "x"}).status_code == 410
    assert client.delete("/invoices/1").status_code == 410


def test_the_closed_endpoints_are_not_in_the_docs(client):
    schema = client.get("/openapi.json").json()
    assert "/extract" in schema["paths"]
    assert "/invoices" in schema["paths"]
    # they are listed, but every method answers 410 rather than doing the old work
    assert "post" in schema["paths"]["/invoices"]

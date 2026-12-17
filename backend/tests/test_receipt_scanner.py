"""Tests for Gemini Vision receipt scanner, validation, error fallbacks, and expense confirmation."""

import io
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.services import receipt_scanner

client = TestClient(app)


def _make_image_bytes(fmt: str = "JPEG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (80, 80), "white").save(buf, format=fmt)
    return buf.getvalue()


def _patch_fake_vision(monkeypatch, payload_dict=None, exc_to_raise=None):
    class FakeModels:
        async def generate_content(self, **kwargs):
            if exc_to_raise:
                raise exc_to_raise
            return SimpleNamespace(text=json.dumps(payload_dict))

    class FakeClient:
        def __init__(self, **kwargs):
            self.aio = SimpleNamespace(models=FakeModels())

    monkeypatch.setattr(receipt_scanner.genai, "Client", FakeClient)


def test_scan_jpg_png_and_pdf_with_gemini_vision(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test_key_vision")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

    expected = {
        "merchantName": "Goa Spice Bistro",
        "receiptNumber": "INV-1042",
        "receiptDate": "2026-12-12",
        "receiptTime": "20:15",
        "items": [
            {"name": "Fish Curry", "quantity": 1, "price": 450.0},
            {"name": "Garlic Naan", "quantity": 2, "price": 100.0},
        ],
        "subtotal": 650.0,
        "tax": 32.5,
        "discount": 0.0,
        "totalAmount": 682.5,
        "currency": "INR",
        "suggestedCategory": "Food",
        "paymentMethod": "UPI",
        "uncertainFields": [],
    }
    _patch_fake_vision(monkeypatch, payload_dict=expected)

    # JPG
    r_jpg = client.post(
        "/api/receipts/scan",
        files={"file": ("receipt.jpg", _make_image_bytes("JPEG"), "image/jpeg")},
    )
    assert r_jpg.status_code == 200
    body = r_jpg.json()
    assert body["merchantName"] == "Goa Spice Bistro"
    assert body["totalAmount"] == 682.5
    assert body["consistencyWarnings"] == []
    assert "Google Gemini Vision" in body["extractionMethod"]

    # PNG
    r_png = client.post(
        "/api/receipts/scan",
        files={"file": ("receipt.png", _make_image_bytes("PNG"), "image/png")},
    )
    assert r_png.status_code == 200
    assert r_png.json()["suggestedCategory"] == "Food"

    # PDF
    r_pdf = client.post(
        "/api/receipts/scan",
        files={"file": ("bill.pdf", b"%PDF-1.4\n%fake pdf bytes\n%%EOF", "application/pdf")},
    )
    assert r_pdf.status_code == 200
    assert r_pdf.json()["receiptNumber"] == "INV-1042"


def test_blurry_receipt_missing_total_and_total_mismatch_warnings(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test_key_vision")

    # Blurry image with missing total
    _patch_fake_vision(
        monkeypatch,
        payload_dict={
            "merchantName": "Coastal Cafe",
            "receiptDate": None,
            "items": [],
            "subtotal": None,
            "tax": None,
            "discount": None,
            "totalAmount": None,
            "suggestedCategory": "Food",
            "uncertainFields": ["totalAmount", "receiptDate"],
        },
    )
    r_blur = client.post(
        "/api/receipts/scan",
        files={"file": ("blurry.jpg", _make_image_bytes("JPEG"), "image/jpeg")},
    )
    assert r_blur.status_code == 200
    b = r_blur.json()
    assert b["totalAmount"] is None
    assert "totalAmount" in b["uncertainFields"]
    assert any("could not be read reliably" in w.lower() for w in b["consistencyWarnings"])

    # Mismatched subtotal + tax vs total
    _patch_fake_vision(
        monkeypatch,
        payload_dict={
            "merchantName": "Hotel Stay",
            "receiptDate": "2026-12-12",
            "items": [{"name": "Room", "quantity": 1, "price": 2000.0}],
            "subtotal": 2000.0,
            "tax": 240.0,
            "discount": 0.0,
            "totalAmount": 2500.0,
            "suggestedCategory": "Accommodation",
            "uncertainFields": [],
        },
    )
    r_mis = client.post(
        "/api/receipts/scan",
        files={"file": ("hotel.png", _make_image_bytes("PNG"), "image/png")},
    )
    assert r_mis.status_code == 200
    assert any("does not match total" in w.lower() for w in r_mis.json()["consistencyWarnings"])


def test_invalid_files_quota_exceeded_and_gemini_unavailable(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test_key_vision")

    # Unsupported extension
    r_txt = client.post(
        "/api/receipts/scan",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert r_txt.status_code == 400

    # Corrupt image bytes
    r_corrupt = client.post(
        "/api/receipts/scan",
        files={"file": ("bad.jpg", b"not-an-image", "image/jpeg")},
    )
    assert r_corrupt.status_code == 400

    # Oversized > 10 MB
    big_bytes = b"a" * (10 * 1024 * 1024 + 1)
    r_big = client.post(
        "/api/receipts/scan",
        files={"file": ("huge.png", big_bytes, "image/png")},
    )
    assert r_big.status_code == 400

    # Ensure secondary OCR fallback doesn't mask Gemini error tests
    monkeypatch.setattr(receipt_scanner, "_try_secondary_fallback", lambda *a, **kw: None)

    # Quota exceeded (429)
    _patch_fake_vision(monkeypatch, exc_to_raise=RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded"))
    r_quota = client.post(
        "/api/receipts/scan",
        files={"file": ("ok.jpg", _make_image_bytes("JPEG"), "image/jpeg")},
    )
    assert r_quota.status_code == 503
    assert "quota" in r_quota.json()["detail"].lower()

    # Missing GEMINI_API_KEY
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r_unconf = client.post(
        "/api/receipts/scan",
        files={"file": ("ok.jpg", _make_image_bytes("JPEG"), "image/jpeg")},
    )
    assert r_unconf.status_code == 503
    assert "not configured" in r_unconf.json()["detail"].lower()

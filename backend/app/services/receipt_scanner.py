"""Gemini Vision Receipt Scanner Service (with optional secondary OCR/PDF fallback).

Extracts structured receipt fields from uploaded JPG, JPEG, PNG, or PDF files
using the official google-genai SDK and validates totals without inventing data
or storing uploaded files permanently.
"""

import io
import logging
import os
import re
from datetime import datetime
from typing import Dict, List, Optional

from google import genai
from google.genai import types
from PIL import Image, UnidentifiedImageError

from app.schemas.receipt_schema import ReceiptExtractionResult
from app.services.gemini_service import get_gemini_model, is_gemini_configured

try:
    import pytesseract
    TESSERACT_CMD = os.getenv("TESSERACT_CMD", "").strip()
    if TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
except ImportError:
    pytesseract = None

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

logger = logging.getLogger(__name__)

MAX_RECEIPT_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB

MIME_BY_EXT: Dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".pdf": "application/pdf",
}

CATEGORY_KEYWORDS = {
    "Food": ["restaurant", "cafe", "coffee", "bistro", "kitchen", "pizza", "burger", "dining", "meal", "bakery", "bar"],
    "Accommodation": ["hotel", "resort", "inn", "hostel", "stay", "lodge", "suites", "room"],
    "Transportation": ["airlines", "flight", "rail", "train", "bus", "metro", "cab", "uber", "ola", "taxi", "fuel", "petrol"],
    "Local transport": ["auto", "rickshaw", "parking", "toll", "shuttle"],
    "Activities": ["museum", "ticket", "park", "tour", "safari", "entry", "adventure", "spa"],
    "Shopping": ["mart", "store", "mall", "shop", "apparel", "souvenir", "market"],
}

RECEIPT_PROMPT = (
    "You are a precise receipt data extractor. Analyze this uploaded receipt image or PDF and extract "
    "the fields into the requested JSON schema.\n"
    "Rules:\n"
    "1. NEVER invent or guess missing values. Return null for any unreadable or absent scalar field, and [] for items if unreadable.\n"
    "2. Format receiptDate as YYYY-MM-DD if clearly visible, otherwise null.\n"
    "3. Extract individual line items with name, quantity (default 1 if single item without explicit qty), and line price.\n"
    "4. Extract subtotal, tax, discount, totalAmount, currency (3-letter code like INR, USD, EUR if visible), "
    "receiptNumber, receiptTime, and paymentMethod if visible.\n"
    "5. Choose suggestedCategory from: Accommodation, Transportation, Food, Shopping, Activities, Local transport, Other.\n"
    "6. Add any blurry, partially cut-off, or uncertain field names to uncertainFields."
)


def suggest_category(text: str) -> str:
    """Suggest an expense category from extracted receipt text."""
    lower = text.lower()
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            return category
    return "Other"


def validate_receipt_totals(extracted: dict) -> List[str]:
    """Check consistency between item prices, subtotal, tax, discount, and totalAmount."""
    warnings: List[str] = []
    items = extracted.get("items") or []
    subtotal = extracted.get("subtotal")
    tax = extracted.get("tax") or 0.0
    discount = extracted.get("discount") or 0.0
    total = extracted.get("totalAmount")

    if total is None or total <= 0:
        warnings.append(
            "Total amount could not be read reliably from the receipt. Please enter or verify the total before saving."
        )

    item_prices = [
        float(it["price"]) * (float(it["quantity"]) if it.get("quantity") else 1.0)
        for it in items
        if it.get("price") is not None
    ]
    if item_prices and subtotal is not None:
        items_sum = round(sum(item_prices), 2)
        if abs(items_sum - float(subtotal)) > 1.0:
            warnings.append(
                f"Sum of extracted line items ({items_sum:.2f}) does not match subtotal ({float(subtotal):.2f})."
            )

    if subtotal is not None and total is not None:
        expected_total = round(float(subtotal) + float(tax) - float(discount), 2)
        if abs(expected_total - float(total)) > 1.0:
            warnings.append(
                f"Subtotal + Tax - Discount ({expected_total:.2f}) does not match Total ({float(total):.2f}). Please verify."
            )
    elif item_prices and subtotal is None and total is not None:
        expected_from_items = round(sum(item_prices) + float(tax) - float(discount), 2)
        if abs(expected_from_items - float(total)) > 1.0:
            warnings.append(
                f"Sum of items + Tax - Discount ({expected_from_items:.2f}) differs from Total ({float(total):.2f}). Please verify."
            )

    return warnings


def validate_receipt_file(file_bytes: bytes, filename: str) -> str:
    """Validate extension, file size, and image integrity before processing; return MIME type."""
    if not filename:
        raise ValueError("No receipt filename provided.")
    if not file_bytes:
        raise ValueError("Uploaded receipt file is empty.")
    if len(file_bytes) > MAX_RECEIPT_SIZE_BYTES:
        raise ValueError("Receipt file exceeds the 10 MB size limit.")

    ext = os.path.splitext(filename.lower())[1]
    if ext not in MIME_BY_EXT:
        raise ValueError("Unsupported file type. Please upload JPG, JPEG, PNG, or PDF.")

    if ext in {".jpg", ".jpeg", ".png"}:
        try:
            with Image.open(io.BytesIO(file_bytes)) as img:
                img.verify()
        except (UnidentifiedImageError, Exception) as exc:
            raise ValueError("Uploaded file is not a valid or readable image.") from exc

    return MIME_BY_EXT[ext]


def _clean_json_text(raw_text: str) -> str:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


async def _scan_with_gemini_vision(file_bytes: bytes, mime_type: str) -> ReceiptExtractionResult:
    """Use Google Gemini Vision via google-genai SDK to extract structured receipt data."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model_name = get_gemini_model()
    client = genai.Client(api_key=api_key, http_options={"timeout": 30000})

    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=ReceiptExtractionResult,
        temperature=0.1,
    )
    part = types.Part.from_bytes(data=file_bytes, mime_type=mime_type)

    try:
        response = await client.aio.models.generate_content(
            model=model_name,
            contents=[part, RECEIPT_PROMPT],
            config=config,
        )
    except Exception as exc:
        err_str = str(exc).lower()
        if any(k in err_str for k in ["api_key", "api key", "permission_denied", "unauthenticated", "401", "403"]):
            raise RuntimeError("Invalid Gemini API key. Check GEMINI_API_KEY in backend/.env.") from exc
        if any(k in err_str for k in ["quota", "resource_exhausted", "429", "rate limit"]):
            raise RuntimeError("Gemini API quota or rate limit exceeded. Please enter the expense manually or retry later.") from exc
        if "timeout" in err_str or "timed out" in err_str or "deadline" in err_str:
            raise RuntimeError("Gemini Vision request timed out. Please retry or enter manually.") from exc
        raise RuntimeError(f"Gemini Vision could not process this receipt: {type(exc).__name__}") from exc

    raw_text = _clean_json_text(getattr(response, "text", "") or "")
    if not raw_text:
        raise RuntimeError("Gemini Vision returned an empty response.")

    try:
        return ReceiptExtractionResult.model_validate_json(raw_text)
    except Exception as exc:
        raise RuntimeError("Gemini Vision returned an invalid receipt format.") from exc


def parse_receipt_text(raw_text: str) -> dict:
    """Secondary fallback parser for plain text extracted from PDF or optional local Tesseract."""
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    merchant = lines[0][:80] if lines else None

    amount: Optional[float] = None
    total_patterns = [
        r"(?:grand\s*total|total\s*amount|total|amount\s*due|net\s*payable)\s*[:\-]?\s*(?:rs\.?|inr|usd|\$|₹|€)?\s*([0-9]+(?:,[0-9]{2,3})*(?:\.[0-9]{1,2})?)",
        r"(?:₹|\$|rs\.?)\s*([0-9]+(?:,[0-9]{2,3})*(?:\.[0-9]{1,2})?)",
    ]
    for pattern in total_patterns:
        matches = re.findall(pattern, raw_text, flags=re.IGNORECASE)
        if matches:
            try:
                amount = float(matches[-1].replace(",", ""))
                break
            except ValueError:
                continue

    parsed_date: Optional[str] = None
    for pattern, fmt in [
        (r"\b(\d{4}-\d{2}-\d{2})\b", "%Y-%m-%d"),
        (r"\b(\d{2}/\d{2}/\d{4})\b", "%d/%m/%Y"),
        (r"\b(\d{2}-\d{2}-\d{4})\b", "%d-%m-%Y"),
    ]:
        m = re.search(pattern, raw_text)
        if m:
            try:
                parsed_date = datetime.strptime(m.group(1), fmt).strftime("%Y-%m-%d")
                break
            except ValueError:
                continue

    items: List[dict] = []
    item_regex = re.compile(r"^(.+?)\s+([0-9]+(?:\.[0-9]{1,2})?)$")
    for ln in lines[1:]:
        m = item_regex.match(ln)
        if m:
            name = m.group(1).strip()
            if not any(w in name.lower() for w in ["total", "subtotal", "tax", "gst", "discount"]):
                items.append({"name": name[:80], "quantity": 1.0, "price": float(m.group(2))})

    return {
        "merchantName": merchant,
        "receiptNumber": None,
        "receiptDate": parsed_date,
        "receiptTime": None,
        "items": items[:20],
        "subtotal": None,
        "tax": None,
        "discount": None,
        "totalAmount": amount,
        "currency": None,
        "suggestedCategory": suggest_category(raw_text),
        "paymentMethod": None,
        "uncertainFields": ["subtotal", "tax"] if amount is not None else ["totalAmount"],
    }


def _try_secondary_fallback(file_bytes: bytes, ext: str) -> Optional[dict]:
    """Optional secondary fallback (pypdf for PDF text, or Tesseract only if installed locally)."""
    if ext == ".pdf" and PdfReader is not None:
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            raw_text = "\n".join(page.extract_text() or "" for page in reader.pages)
            if raw_text.strip():
                return parse_receipt_text(raw_text)
        except Exception:
            return None
        return None

    if ext in {".jpg", ".jpeg", ".png"} and pytesseract is not None:
        try:
            image = Image.open(io.BytesIO(file_bytes))
            raw_text = pytesseract.image_to_string(image)
            if raw_text.strip():
                return parse_receipt_text(raw_text)
        except Exception:
            return None
    return None


def _format_response(data: dict, extraction_method: str, fallback_notice: Optional[str] = None) -> dict:
    warnings = validate_receipt_totals(data)
    if fallback_notice:
        warnings.insert(0, fallback_notice)

    return {
        **data,
        # Keep compatibility aliases used by existing clients
        "merchant": data.get("merchantName") or "",
        "amount": data.get("totalAmount"),
        "date": data.get("receiptDate") or datetime.now().strftime("%Y-%m-%d"),
        "extractionMethod": extraction_method,
        "consistencyWarnings": warnings,
        "aiDisclaimer": (
            "AI-extracted receipt data may contain errors. Please verify all fields "
            "against your uploaded receipt before confirming."
        ),
    }


async def scan_receipt_bytes(file_bytes: bytes, filename: str) -> dict:
    """Scan receipt bytes using Gemini Vision primarily, with safe fallback when available."""
    mime_type = validate_receipt_file(file_bytes, filename)
    ext = os.path.splitext(filename.lower())[1]

    if is_gemini_configured():
        try:
            extracted_model = await _scan_with_gemini_vision(file_bytes, mime_type)
            return _format_response(
                extracted_model.model_dump(),
                extraction_method=f"Google Gemini Vision ({get_gemini_model()})",
            )
        except RuntimeError as gemini_err:
            logger.warning("Gemini Vision scan failed: %s", gemini_err)
            secondary = _try_secondary_fallback(file_bytes, ext)
            if secondary is not None:
                return _format_response(
                    secondary,
                    extraction_method="Secondary Text/OCR Fallback",
                    fallback_notice=f"{gemini_err} Used secondary text fallback.",
                )
            raise gemini_err

    # Gemini not configured -> try secondary fallback if available, else clear message
    secondary = _try_secondary_fallback(file_bytes, ext)
    if secondary is not None:
        return _format_response(
            secondary,
            extraction_method="Secondary Text/OCR Fallback",
            fallback_notice="GEMINI_API_KEY is not configured; used secondary text extraction.",
        )

    raise RuntimeError(
        "Gemini Vision is not configured (set GEMINI_API_KEY in backend/.env). "
        "Please enter the expense manually."
    )

"""
Invoice extraction pipeline: PDF/image → base64 → Claude Vision → structured JSON → DB.

Pipeline stages:
  1. Accept PDF or image file path
  2. Convert to base64-encoded image(s) via PyMuPDF
  3. Send to Claude with the extraction system prompt
  4. Parse and validate Claude's JSON response
  5. Persist extracted data to the Invoice record in PostgreSQL
  6. Return extracted data (caller triggers audit)
"""

import base64
import json
import logging
from datetime import datetime
from pathlib import Path
from uuid import UUID

import anthropic
import fitz  # PyMuPDF
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import get_settings
from backend.database import async_session
from backend.models.invoice import Invoice, InvoiceStatus

logger = logging.getLogger("invoice_auditor.extractor")
settings = get_settings()

EXTRACTION_SYSTEM_PROMPT = """
You are a professional invoice data extraction engine for Indian B2B invoices.
Extract ALL fields with 100% accuracy. Return ONLY valid JSON, no explanation.

Required JSON structure:
{
  "vendor_name": "",
  "vendor_gstin": "",
  "invoice_number": "",
  "invoice_date": "YYYY-MM-DD",
  "due_date": "YYYY-MM-DD",
  "po_number": "",
  "line_items": [
    {
      "description": "",
      "hsn_code": "",
      "quantity": 0,
      "unit": "",
      "unit_rate": 0,
      "taxable_amount": 0,
      "gst_rate": 0,
      "cgst": 0,
      "sgst": 0,
      "igst": 0,
      "total": 0
    }
  ],
  "subtotal": 0,
  "total_gst": 0,
  "grand_total": 0,
  "currency": "INR",
  "payment_terms": "",
  "bank_details": {},
  "additional_charges": [],
  "notes": ""
}

Rules:
- If a field is not present on the invoice, use null.
- All monetary values must be numbers (not strings).
- Dates must be YYYY-MM-DD format.
- Do NOT wrap the JSON in markdown code blocks.
"""


def _file_to_base64_images(file_path: str) -> list[tuple[str, str]]:
    """Convert a PDF or image file into a list of (base64_data, media_type) tuples.

    For PDFs: renders every page at 200 DPI as a PNG.
    For images: reads the file directly and determines the media type.
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        doc = fitz.open(str(path))
        images = []
        for page_num in range(len(doc)):
            page = doc[page_num]
            # 200 DPI gives good quality without excessive size
            pix = page.get_pixmap(dpi=200)
            png_bytes = pix.tobytes("png")
            b64 = base64.b64encode(png_bytes).decode("utf-8")
            images.append((b64, "image/png"))
        doc.close()
        return images

    media_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".tiff": "image/tiff",
        ".tif": "image/tiff",
        ".webp": "image/webp",
    }
    media_type = media_map.get(suffix, "image/png")
    raw = path.read_bytes()
    b64 = base64.b64encode(raw).decode("utf-8")
    return [(b64, media_type)]


def _parse_claude_json(text: str) -> dict:
    """Robustly parse JSON from Claude's response, stripping markdown fences if present."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        first_newline = cleaned.index("\n")
        cleaned = cleaned[first_newline + 1:]
    if cleaned.endswith("```"):
        cleaned = cleaned[: cleaned.rfind("```")]
    cleaned = cleaned.strip()
    return json.loads(cleaned)


def _safe_float(val) -> float | None:
    if val is None:
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _safe_date(val: str | None) -> datetime | None:
    if not val:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(val, fmt)
        except ValueError:
            continue
    return None


import random

DEMO_INVOICES = [
    {
        "vendor_name": "Mahindra Logistics Ltd",
        "vendor_gstin": "27AABCM1234F1Z5",
        "invoice_number": "ML-2026-00847",
        "invoice_date": "2026-02-15",
        "due_date": "2026-03-17",
        "po_number": "PO-2026-3321",
        "line_items": [
            {"description": "Freight Transport - Mumbai to Delhi", "hsn_code": "996511", "quantity": 12, "unit": "trips", "unit_rate": 18500, "taxable_amount": 222000, "gst_rate": 5, "cgst": 5550, "sgst": 5550, "igst": 0, "total": 233100},
            {"description": "Warehouse Handling Charges", "hsn_code": "996812", "quantity": 12, "unit": "loads", "unit_rate": 2200, "taxable_amount": 26400, "gst_rate": 18, "cgst": 2376, "sgst": 2376, "igst": 0, "total": 31152},
            {"description": "Packaging Material (corrugated boxes)", "hsn_code": "4819", "quantity": 500, "unit": "pcs", "unit_rate": 45, "taxable_amount": 22500, "gst_rate": 18, "cgst": 2025, "sgst": 2025, "igst": 0, "total": 26550},
            {"description": "Miscellaneous Handling Fee", "hsn_code": "", "quantity": 1, "unit": "lot", "unit_rate": 3500, "taxable_amount": 3500, "gst_rate": 18, "cgst": 315, "sgst": 315, "igst": 0, "total": 4130},
        ],
        "subtotal": 274400,
        "total_gst": 20532,
        "grand_total": 294932,
        "currency": "INR",
        "payment_terms": "Net 30 days",
        "bank_details": {"bank": "HDFC Bank", "account": "50200012345678", "ifsc": "HDFC0001234"},
        "additional_charges": [{"description": "Fuel Surcharge", "amount": 4500}],
        "notes": "Rate revision pending for Q2-2026",
    },
    {
        "vendor_name": "Tata Steel Processing",
        "vendor_gstin": "33AAACT5678G1Z2",
        "invoice_number": "TS-INV-2026-1192",
        "invoice_date": "2026-01-28",
        "due_date": "2026-02-27",
        "po_number": "PO-2026-0087",
        "line_items": [
            {"description": "HR Steel Coils 3mm", "hsn_code": "7208", "quantity": 25, "unit": "MT", "unit_rate": 52000, "taxable_amount": 1300000, "gst_rate": 18, "cgst": 117000, "sgst": 117000, "igst": 0, "total": 1534000},
            {"description": "CR Steel Sheets 1.5mm", "hsn_code": "7209", "quantity": 10, "unit": "MT", "unit_rate": 61000, "taxable_amount": 615000, "gst_rate": 18, "cgst": 55350, "sgst": 55350, "igst": 0, "total": 725700},
            {"description": "Cutting & Slitting Charges", "hsn_code": "998314", "quantity": 35, "unit": "MT", "unit_rate": 1800, "taxable_amount": 63000, "gst_rate": 18, "cgst": 5670, "sgst": 5670, "igst": 0, "total": 74340},
            {"description": "Documentation & Admin Fee", "hsn_code": "", "quantity": 1, "unit": "lot", "unit_rate": 5000, "taxable_amount": 5000, "gst_rate": 18, "cgst": 450, "sgst": 450, "igst": 0, "total": 5900},
        ],
        "subtotal": 1983000,
        "total_gst": 356940,
        "grand_total": 2339940,
        "currency": "INR",
        "payment_terms": "Net 45 days from delivery",
        "bank_details": {"bank": "SBI", "account": "31234567890", "ifsc": "SBIN0005678"},
        "additional_charges": [],
        "notes": "",
    },
    {
        "vendor_name": "Wipro IT Services",
        "vendor_gstin": "29AABCW1234H1Z3",
        "invoice_number": "WIS-2026-Q1-0334",
        "invoice_date": "2026-03-01",
        "due_date": "2026-03-31",
        "po_number": "PO-IT-2026-120",
        "line_items": [
            {"description": "Cloud Infrastructure Management", "hsn_code": "998314", "quantity": 1, "unit": "month", "unit_rate": 285000, "taxable_amount": 285000, "gst_rate": 18, "cgst": 25650, "sgst": 25650, "igst": 0, "total": 336300},
            {"description": "Application Support (L2/L3)", "hsn_code": "998313", "quantity": 160, "unit": "hours", "unit_rate": 1400, "taxable_amount": 224000, "gst_rate": 18, "cgst": 20160, "sgst": 20160, "igst": 0, "total": 264320},
            {"description": "Service Charge - Incident Management", "hsn_code": "998314", "quantity": 1, "unit": "lot", "unit_rate": 18000, "taxable_amount": 18000, "gst_rate": 18, "cgst": 1620, "sgst": 1620, "igst": 0, "total": 21240},
            {"description": "License & Subscription Pass-through", "hsn_code": "8471", "quantity": 50, "unit": "users", "unit_rate": 950, "taxable_amount": 47500, "gst_rate": 18, "cgst": 4275, "sgst": 4275, "igst": 0, "total": 56050},
        ],
        "subtotal": 574500,
        "total_gst": 103410,
        "grand_total": 677910,
        "currency": "INR",
        "payment_terms": "Net 30 days",
        "bank_details": {"bank": "ICICI Bank", "account": "602345678901", "ifsc": "ICIC0003456"},
        "additional_charges": [{"description": "Convenience Fee", "amount": 2500}],
        "notes": "Contract ref: MSA-2025-WIS-007. Annual rate revision due April 2026.",
    },
]


async def extract_invoice(file_path: str, invoice_id: str) -> dict:
    """Full extraction pipeline: file → Claude Vision → structured data → DB.

    When ANTHROPIC_API_KEY is not set, returns realistic demo data so the full
    pipeline can be tested end-to-end without API costs.

    Args:
        file_path: Path to the uploaded invoice file on disk.
        invoice_id: UUID string of the invoice record.

    Returns:
        The extracted invoice data dictionary.
    """
    if not settings.ANTHROPIC_API_KEY:
        logger.info("No API key configured — using demo extraction for invoice %s", invoice_id)
        extracted = random.choice(DEMO_INVOICES).copy()
        extracted["invoice_number"] = f"{extracted['invoice_number'].rsplit('-', 1)[0]}-{random.randint(1000, 9999)}"
        return await _persist_extracted(extracted, invoice_id)

    logger.info("Starting extraction for invoice %s from %s", invoice_id, file_path)

    async with async_session() as db:
        result = await db.execute(
            select(Invoice).where(Invoice.id == UUID(invoice_id))
        )
        invoice = result.scalar_one_or_none()
        if not invoice:
            raise ValueError(f"Invoice {invoice_id} not found in database.")

        invoice.status = InvoiceStatus.EXTRACTING
        await db.commit()

    images = _file_to_base64_images(file_path)
    logger.info("Converted %s to %d image(s)", file_path, len(images))

    content_blocks: list[dict] = []
    for b64_data, media_type in images:
        content_blocks.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": media_type,
                "data": b64_data,
            },
        })
    content_blocks.append({
        "type": "text",
        "text": "Extract all invoice data from the image(s) above. Return ONLY the JSON structure specified in the system prompt.",
    })

    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

    extracted: dict | None = None
    last_error: Exception | None = None

    for attempt in range(3):
        try:
            response = client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=4096,
                system=EXTRACTION_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": content_blocks}],
            )
            raw_text = response.content[0].text
            extracted = _parse_claude_json(raw_text)
            break
        except json.JSONDecodeError as e:
            last_error = e
            logger.warning("Attempt %d: Claude returned invalid JSON: %s", attempt + 1, e)
        except anthropic.APIError as e:
            last_error = e
            logger.warning("Attempt %d: Anthropic API error: %s", attempt + 1, e)

    if extracted is None:
        async with async_session() as db:
            result = await db.execute(
                select(Invoice).where(Invoice.id == UUID(invoice_id))
            )
            invoice = result.scalar_one_or_none()
            if invoice:
                invoice.status = InvoiceStatus.FAILED
                await db.commit()
        raise RuntimeError(f"Extraction failed after 3 attempts: {last_error}")

    return await _persist_extracted(extracted, invoice_id)


async def _persist_extracted(extracted: dict, invoice_id: str) -> dict:
    """Save extracted data to the Invoice record in the database.

    Retries a few times to handle the race between the upload route committing
    and the background task opening its own session (especially on SQLite).
    """
    import asyncio as _aio

    for attempt in range(5):
        async with async_session() as db:
            result = await db.execute(
                select(Invoice).where(Invoice.id == UUID(invoice_id))
            )
            invoice = result.scalar_one_or_none()
            if invoice:
                break
        logger.info("Retry %d: Invoice %s not yet visible, waiting...", attempt + 1, invoice_id)
        await _aio.sleep(0.5 * (attempt + 1))
    else:
        raise ValueError(f"Invoice {invoice_id} not found after retries.")

    async with async_session() as db:
        result = await db.execute(
            select(Invoice).where(Invoice.id == UUID(invoice_id))
        )
        invoice = result.scalar_one_or_none()

        invoice.extracted_data = extracted
        invoice.vendor_name = extracted.get("vendor_name")
        invoice.vendor_gstin = extracted.get("vendor_gstin")
        invoice.invoice_number = extracted.get("invoice_number")
        invoice.invoice_date = _safe_date(extracted.get("invoice_date"))
        invoice.due_date = _safe_date(extracted.get("due_date"))
        invoice.po_number = extracted.get("po_number")
        invoice.line_items = extracted.get("line_items", [])
        invoice.subtotal = _safe_float(extracted.get("subtotal"))
        invoice.total_gst = _safe_float(extracted.get("total_gst"))
        invoice.grand_total = _safe_float(extracted.get("grand_total"))
        invoice.currency = extracted.get("currency", "INR")
        invoice.payment_terms = extracted.get("payment_terms")
        invoice.bank_details = extracted.get("bank_details")
        invoice.additional_charges = extracted.get("additional_charges")
        invoice.notes = extracted.get("notes")
        invoice.status = InvoiceStatus.EXTRACTED

        await db.commit()

    logger.info(
        "Extraction complete for invoice %s — vendor: %s, total: %s",
        invoice_id,
        extracted.get("vendor_name"),
        extracted.get("grand_total"),
    )

    return extracted

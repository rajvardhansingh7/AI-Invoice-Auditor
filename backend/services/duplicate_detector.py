"""
Duplicate invoice detection service.

Uses fuzzy matching on vendor_name + invoice_number + grand_total + date (±7 days)
to flag potential duplicate submissions. A weighted composite score determines
overall match confidence.

Why this matters: duplicate invoice payment is one of the most common forms of
vendor fraud — sometimes intentional, sometimes accidental when different
departments submit the same invoice. Catching it before payment saves real money.
"""

import logging
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from thefuzz import fuzz

from backend.models.invoice import Invoice, InvoiceStatus

logger = logging.getLogger("invoice_auditor.duplicate_detector")

SIMILARITY_THRESHOLD = 85   # composite score (0-100) above which we flag
DATE_WINDOW_DAYS = 7
AMOUNT_TOLERANCE = 0.01     # 1% tolerance on grand_total

# Weights for the composite similarity score
WEIGHT_VENDOR = 0.25
WEIGHT_INVOICE_NUM = 0.35
WEIGHT_AMOUNT = 0.20
WEIGHT_DATE = 0.20


async def find_duplicates(
    invoice_data: dict,
    current_invoice_id: str,
    db: AsyncSession,
) -> dict:
    """Search for potential duplicate invoices in the database.

    Scoring method (weighted composite):
      - vendor_name:    25% — fuzzy token_sort_ratio
      - invoice_number: 35% — fuzzy ratio (exact or near-exact)
      - grand_total:    20% — 100 if within 1% tolerance, else proportional
      - invoice_date:   20% — 100 if within ±7 days, scaled by proximity

    Args:
        invoice_data: Extracted invoice data dict.
        current_invoice_id: UUID string of the invoice being checked (excluded from matches).
        db: Active database session.

    Returns:
        dict with keys: has_duplicates, duplicates, highest_confidence.
    """
    vendor_name = invoice_data.get("vendor_name") or ""
    invoice_number = invoice_data.get("invoice_number") or ""
    grand_total = float(invoice_data.get("grand_total") or 0)
    invoice_date_str = invoice_data.get("invoice_date")

    if not vendor_name and not invoice_number:
        return {"has_duplicates": False, "duplicates": [], "highest_confidence": 0}

    query = (
        select(Invoice)
        .where(Invoice.id != UUID(current_invoice_id))
        .where(Invoice.status.in_([
            InvoiceStatus.EXTRACTED,
            InvoiceStatus.AUDITING,
            InvoiceStatus.AUDITED,
        ]))
    )

    if vendor_name:
        query = query.where(Invoice.vendor_name.isnot(None))

    result = await db.execute(query.limit(200))
    candidates = result.scalars().all()

    duplicates = []

    for candidate in candidates:
        score_parts = {}

        cand_vendor = candidate.vendor_name or ""
        if vendor_name and cand_vendor:
            vendor_sim = fuzz.token_sort_ratio(vendor_name.lower(), cand_vendor.lower())
        else:
            vendor_sim = 0
        score_parts["vendor"] = vendor_sim

        cand_inv_num = candidate.invoice_number or ""
        if invoice_number and cand_inv_num:
            inv_num_sim = fuzz.ratio(invoice_number.lower(), cand_inv_num.lower())
        else:
            inv_num_sim = 0
        score_parts["invoice_number"] = inv_num_sim

        cand_total = float(candidate.grand_total or 0)
        if grand_total > 0 and cand_total > 0:
            amount_diff = abs(grand_total - cand_total) / max(grand_total, cand_total)
            amount_sim = max(0, 100 * (1 - amount_diff / 0.05)) if amount_diff <= 0.05 else 0
        else:
            amount_sim = 0
        score_parts["amount"] = amount_sim

        date_sim = 0
        if invoice_date_str and candidate.invoice_date:
            from datetime import datetime
            try:
                if isinstance(invoice_date_str, str):
                    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
                        try:
                            inv_date = datetime.strptime(invoice_date_str, fmt)
                            break
                        except ValueError:
                            continue
                    else:
                        inv_date = None
                else:
                    inv_date = invoice_date_str

                if inv_date:
                    cand_date = candidate.invoice_date
                    if hasattr(cand_date, 'replace'):
                        cand_date = cand_date.replace(tzinfo=None)
                    if hasattr(inv_date, 'replace'):
                        inv_date = inv_date.replace(tzinfo=None)
                    day_diff = abs((inv_date - cand_date).days)
                    if day_diff <= DATE_WINDOW_DAYS:
                        date_sim = 100 * (1 - day_diff / DATE_WINDOW_DAYS)
            except Exception:
                date_sim = 0
        score_parts["date"] = date_sim

        composite = (
            WEIGHT_VENDOR * score_parts["vendor"]
            + WEIGHT_INVOICE_NUM * score_parts["invoice_number"]
            + WEIGHT_AMOUNT * score_parts["amount"]
            + WEIGHT_DATE * score_parts["date"]
        )

        if composite >= SIMILARITY_THRESHOLD:
            duplicates.append({
                "invoice_id": str(candidate.id),
                "invoice_number": candidate.invoice_number,
                "vendor_name": candidate.vendor_name,
                "grand_total": candidate.grand_total,
                "invoice_date": candidate.invoice_date.isoformat() if candidate.invoice_date else None,
                "composite_score": round(composite, 1),
                "score_breakdown": {k: round(v, 1) for k, v in score_parts.items()},
            })

    duplicates.sort(key=lambda d: d["composite_score"], reverse=True)

    return {
        "has_duplicates": len(duplicates) > 0,
        "duplicates": duplicates,
        "highest_confidence": duplicates[0]["composite_score"] if duplicates else 0,
        "candidates_checked": len(candidates),
    }

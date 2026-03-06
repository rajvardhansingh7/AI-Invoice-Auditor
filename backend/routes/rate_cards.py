import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models import RateCard

router = APIRouter(prefix="/rate-cards", tags=["rate-cards"])


class RateCardCreate(BaseModel):
    vendor_name: str
    vendor_gstin: str | None = None
    effective_from: datetime | None = None
    effective_to: datetime | None = None
    items: list[dict]
    contract_reference: str | None = None
    notes: str | None = None


@router.post("/")
async def create_rate_card(
    payload: RateCardCreate,
    db: AsyncSession = Depends(get_db),
):
    """Upload a vendor rate card for price comparison during audits."""
    rate_card = RateCard(
        vendor_name=payload.vendor_name,
        vendor_gstin=payload.vendor_gstin,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        items=payload.items,
        contract_reference=payload.contract_reference,
        notes=payload.notes,
    )
    db.add(rate_card)
    await db.flush()

    return {
        "id": str(rate_card.id),
        "vendor_name": rate_card.vendor_name,
        "items_count": len(rate_card.items),
        "message": "Rate card uploaded successfully.",
    }


@router.get("/")
async def list_rate_cards(
    vendor: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """List all rate cards, optionally filtered by vendor name."""
    query = select(RateCard).order_by(RateCard.created_at.desc())
    if vendor:
        query = query.where(RateCard.vendor_name.ilike(f"%{vendor}%"))

    result = await db.execute(query)
    cards = result.scalars().all()

    return [
        {
            "id": str(c.id),
            "vendor_name": c.vendor_name,
            "vendor_gstin": c.vendor_gstin,
            "effective_from": c.effective_from.isoformat() if c.effective_from else None,
            "effective_to": c.effective_to.isoformat() if c.effective_to else None,
            "items_count": len(c.items) if c.items else 0,
            "contract_reference": c.contract_reference,
        }
        for c in cards
    ]

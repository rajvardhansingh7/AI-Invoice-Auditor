from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, case
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models import AuditResult, AuditStatus, Invoice, InvoiceStatus

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
async def get_dashboard_summary(db: AsyncSession = Depends(get_db)):
    """Aggregated stats for the main dashboard: totals, overcharges, recovery rate."""

    total_invoices = (
        await db.execute(select(func.count(Invoice.id)))
    ).scalar() or 0

    total_billed = (
        await db.execute(select(func.coalesce(func.sum(Invoice.grand_total), 0)))
    ).scalar() or 0

    total_overcharges = (
        await db.execute(
            select(func.coalesce(func.sum(AuditResult.total_overcharge_amount), 0))
            .where(AuditResult.status == AuditStatus.COMPLETED)
        )
    ).scalar() or 0

    audited_count = (
        await db.execute(
            select(func.count(Invoice.id)).where(Invoice.status == InvoiceStatus.AUDITED)
        )
    ).scalar() or 0

    recovery_rate = (
        (total_overcharges / total_billed * 100) if total_billed > 0 else 0
    )

    return {
        "total_invoices": total_invoices,
        "total_billed_amount": round(total_billed, 2),
        "total_overcharges_found": round(total_overcharges, 2),
        "recovery_rate_percent": round(recovery_rate, 2),
        "audited_count": audited_count,
    }


@router.get("/vendors")
async def get_vendors(
    db: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
):
    """Vendor list with aggregated risk scores and total overcharges."""

    query = (
        select(
            Invoice.vendor_name,
            Invoice.vendor_gstin,
            func.count(Invoice.id).label("invoice_count"),
            func.coalesce(func.sum(Invoice.grand_total), 0).label("total_billed"),
            func.coalesce(func.avg(AuditResult.risk_score), 0).label("avg_risk_score"),
            func.coalesce(func.sum(AuditResult.total_overcharge_amount), 0).label("total_overcharge"),
        )
        .outerjoin(AuditResult, AuditResult.invoice_id == Invoice.id)
        .where(Invoice.vendor_name.isnot(None))
        .group_by(Invoice.vendor_name, Invoice.vendor_gstin)
        .order_by(func.avg(AuditResult.risk_score).desc().nulls_last())
    )

    total_query = (
        select(func.count())
        .select_from(
            select(Invoice.vendor_name)
            .where(Invoice.vendor_name.isnot(None))
            .group_by(Invoice.vendor_name)
            .subquery()
        )
    )
    total = (await db.execute(total_query)).scalar() or 0

    query = query.offset((page - 1) * per_page).limit(per_page)
    result = await db.execute(query)
    rows = result.all()

    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "vendors": [
            {
                "vendor_name": row.vendor_name,
                "vendor_gstin": row.vendor_gstin,
                "invoice_count": row.invoice_count,
                "total_billed": round(float(row.total_billed), 2),
                "avg_risk_score": round(float(row.avg_risk_score), 1),
                "total_overcharge": round(float(row.total_overcharge), 2),
            }
            for row in rows
        ],
    }


@router.get("/overcharges-by-vendor")
async def overcharges_by_vendor(
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    """Top vendors by total overcharge amount — used for the bar chart."""
    query = (
        select(
            Invoice.vendor_name,
            func.coalesce(func.sum(AuditResult.total_overcharge_amount), 0).label("overcharge"),
        )
        .join(AuditResult, AuditResult.invoice_id == Invoice.id)
        .where(Invoice.vendor_name.isnot(None))
        .group_by(Invoice.vendor_name)
        .order_by(func.sum(AuditResult.total_overcharge_amount).desc())
        .limit(limit)
    )
    result = await db.execute(query)
    rows = result.all()

    return [
        {"vendor": row.vendor_name, "overcharge": round(float(row.overcharge), 2)}
        for row in rows
    ]


@router.get("/discrepancy-types")
async def discrepancy_type_breakdown(db: AsyncSession = Depends(get_db)):
    """Breakdown of discrepancy types — used for the donut chart."""
    results = await db.execute(
        select(AuditResult.discrepancies)
        .where(AuditResult.status == AuditStatus.COMPLETED)
        .where(AuditResult.discrepancies.isnot(None))
    )
    rows = results.scalars().all()

    type_counts: dict[str, int] = {}
    for discrepancies in rows:
        if not isinstance(discrepancies, list):
            continue
        for d in discrepancies:
            dtype = d.get("type", "unknown")
            type_counts[dtype] = type_counts.get(dtype, 0) + 1

    return [{"type": k, "count": v} for k, v in sorted(type_counts.items(), key=lambda x: -x[1])]

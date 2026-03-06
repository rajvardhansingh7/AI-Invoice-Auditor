import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import async_session, get_db
from backend.models import AuditResult, AuditStatus, Invoice, InvoiceStatus

router = APIRouter(prefix="/invoices", tags=["audit"])
logger = logging.getLogger("invoice_auditor.routes.audit")

_audit_progress: dict[str, list[dict]] = {}


@router.post("/{invoice_id}/audit")
async def trigger_audit(
    invoice_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Trigger an async audit for a given invoice.

    The invoice must already be in EXTRACTED (or AUDITED for re-audit) status.
    Returns immediately with the audit_id and an SSE stream URL for live progress.
    """
    result = await db.execute(select(Invoice).where(Invoice.id == invoice_id))
    invoice = result.scalar_one_or_none()

    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found.")

    if invoice.status not in (InvoiceStatus.EXTRACTED, InvoiceStatus.AUDITED):
        raise HTTPException(
            status_code=400,
            detail=f"Invoice must be extracted before auditing. Current status: {invoice.status.value}",
        )

    audit_id = uuid.uuid4()
    invoice_id_str = str(invoice_id)

    async with async_session() as fresh_db:
        audit = AuditResult(
            id=audit_id,
            invoice_id=invoice_id,
            status=AuditStatus.PENDING,
            started_at=datetime.now(timezone.utc),
        )
        fresh_db.add(audit)
        inv = (await fresh_db.execute(
            select(Invoice).where(Invoice.id == invoice_id)
        )).scalar_one()
        inv.status = InvoiceStatus.AUDITING
        await fresh_db.commit()

    _audit_progress[invoice_id_str] = []
    asyncio.create_task(_run_audit_pipeline(invoice_id_str, str(audit_id)))

    return {
        "message": "Audit started",
        "audit_id": str(audit_id),
        "invoice_id": invoice_id_str,
        "stream_url": f"/api/v1/invoices/{invoice_id}/audit/stream",
    }


async def _run_audit_pipeline(invoice_id: str, audit_id: str) -> None:
    """Background task that runs the full 6-check audit pipeline."""
    from backend.services.auditor import run_full_audit

    async def progress_callback(stage: str, status: str):
        _audit_progress.setdefault(invoice_id, []).append({
            "stage": stage,
            "status": status,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    try:
        await run_full_audit(invoice_id, audit_id, progress_callback=progress_callback)
    except Exception as exc:
        logger.exception("Audit pipeline failed for invoice %s: %s", invoice_id, exc)
        _audit_progress.setdefault(invoice_id, []).append({
            "stage": "error",
            "status": "failed",
            "error": str(exc),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })


@router.get("/{invoice_id}/audit/stream")
async def stream_audit_progress(invoice_id: uuid.UUID):
    """SSE endpoint for live audit progress streaming."""

    async def event_generator():
        key = str(invoice_id)
        sent = 0
        idle_cycles = 0
        max_idle = 300

        while idle_cycles < max_idle:
            events = _audit_progress.get(key, [])
            if sent < len(events):
                idle_cycles = 0
                while sent < len(events):
                    event = events[sent]
                    yield f"data: {json.dumps(event)}\n\n"
                    sent += 1
                    if event.get("stage") in ("done", "error"):
                        return
            else:
                idle_cycles += 1
            await asyncio.sleep(0.3)

        yield f"data: {json.dumps({'stage': 'timeout', 'status': 'failed'})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/{invoice_id}/audit")
async def get_audit_results(
    invoice_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get the latest audit result for an invoice."""
    result = await db.execute(
        select(AuditResult)
        .where(AuditResult.invoice_id == invoice_id)
        .order_by(AuditResult.created_at.desc())
    )
    audit = result.scalar_one_or_none()

    if not audit:
        raise HTTPException(status_code=404, detail="No audit results found for this invoice.")

    return {
        "id": str(audit.id),
        "invoice_id": str(audit.invoice_id),
        "status": audit.status.value,
        "risk_score": audit.risk_score,
        "recommendation": audit.recommendation,
        "total_overcharge_amount": audit.total_overcharge_amount,
        "summary": audit.summary,
        "discrepancies": audit.discrepancies,
        "calculation_check": audit.calculation_check,
        "gst_check": audit.gst_check,
        "rate_card_check": audit.rate_card_check,
        "duplicate_check": audit.duplicate_check,
        "surcharge_check": audit.surcharge_check,
        "ai_analysis": audit.ai_analysis,
        "started_at": audit.started_at.isoformat() if audit.started_at else None,
        "completed_at": audit.completed_at.isoformat() if audit.completed_at else None,
    }


@router.get("/{invoice_id}/report")
async def download_audit_report(
    invoice_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Download the PDF audit report for an invoice."""
    result = await db.execute(
        select(AuditResult)
        .where(AuditResult.invoice_id == invoice_id)
        .order_by(AuditResult.created_at.desc())
    )
    audit = result.scalar_one_or_none()

    if not audit or not audit.report_path:
        raise HTTPException(status_code=404, detail="Audit report not yet generated.")

    return FileResponse(
        path=audit.report_path,
        media_type="application/pdf",
        filename=f"audit_report_{invoice_id}.pdf",
    )

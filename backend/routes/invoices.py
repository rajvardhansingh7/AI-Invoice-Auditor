import asyncio
import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import get_settings
from backend.database import async_session, get_db
from backend.models import Invoice, InvoiceStatus

router = APIRouter(prefix="/invoices", tags=["invoices"])
settings = get_settings()
logger = logging.getLogger("invoice_auditor.routes.invoices")


async def _run_extraction(file_path: str, invoice_id: str) -> None:
    """Background task that runs extraction and catches errors gracefully."""
    from backend.services.extractor import extract_invoice

    try:
        await extract_invoice(file_path, invoice_id)
    except Exception as exc:
        logger.exception("Extraction failed for invoice %s: %s", invoice_id, exc)


@router.post("/upload")
async def upload_invoice(
    files: list[UploadFile] = File(...),
    db: AsyncSession = Depends(get_db),
):
    """Upload one or more invoice files (PDF, PNG, JPG, TIFF).

    After saving, each file is sent to the extraction pipeline as a background task.
    Track progress by polling GET /api/v1/invoices/{id} and watching the status field.
    """
    allowed_types = {
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/tiff",
    }
    saved = []

    for file in files:
        if file.content_type not in allowed_types:
            raise HTTPException(
                status_code=400,
                detail=f"File type '{file.content_type}' not supported. Use PDF, PNG, JPG, or TIFF.",
            )

        content = await file.read()
        if len(content) > settings.max_file_size_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"File '{file.filename}' exceeds max size of {settings.MAX_FILE_SIZE_MB}MB.",
            )

        file_id = uuid.uuid4()
        upload_dir = Path(settings.UPLOAD_DIR)
        upload_dir.mkdir(parents=True, exist_ok=True)

        ext = Path(file.filename).suffix
        file_path = upload_dir / f"{file_id}{ext}"
        file_path.write_bytes(content)

        saved.append({"id": file_id, "file_name": file.filename, "path": str(file_path)})

    async with async_session() as fresh_db:
        for item in saved:
            invoice = Invoice(
                id=item["id"],
                file_name=item["file_name"],
                file_path=item["path"],
                file_size=len(content),
                file_type="application/pdf",
                status=InvoiceStatus.UPLOADED,
            )
            fresh_db.add(invoice)
        await fresh_db.commit()

    for item in saved:
        asyncio.create_task(_run_extraction(item["path"], str(item["id"])))

    results = [{"id": str(s["id"]), "file_name": s["file_name"]} for s in saved]
    return {"uploaded": len(results), "invoices": results}


@router.get("/")
async def list_invoices(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    status: InvoiceStatus | None = None,
    vendor: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """List all invoices with pagination and optional filters."""
    query = select(Invoice).order_by(Invoice.created_at.desc())

    if status:
        query = query.where(Invoice.status == status)
    if vendor:
        query = query.where(Invoice.vendor_name.ilike(f"%{vendor}%"))

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    query = query.offset((page - 1) * per_page).limit(per_page)
    result = await db.execute(query)
    invoices = result.scalars().all()

    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "invoices": [
            {
                "id": str(inv.id),
                "file_name": inv.file_name,
                "vendor_name": inv.vendor_name,
                "invoice_number": inv.invoice_number,
                "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
                "grand_total": inv.grand_total,
                "status": inv.status.value,
                "created_at": inv.created_at.isoformat(),
            }
            for inv in invoices
        ],
    }


@router.get("/{invoice_id}")
async def get_invoice(
    invoice_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get a single invoice with all extracted data."""
    result = await db.execute(select(Invoice).where(Invoice.id == invoice_id))
    invoice = result.scalar_one_or_none()

    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found.")

    return {
        "id": str(invoice.id),
        "file_name": invoice.file_name,
        "file_path": invoice.file_path,
        "file_type": invoice.file_type,
        "status": invoice.status.value,
        "vendor_name": invoice.vendor_name,
        "vendor_gstin": invoice.vendor_gstin,
        "invoice_number": invoice.invoice_number,
        "invoice_date": invoice.invoice_date.isoformat() if invoice.invoice_date else None,
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "po_number": invoice.po_number,
        "line_items": invoice.line_items,
        "subtotal": invoice.subtotal,
        "total_gst": invoice.total_gst,
        "grand_total": invoice.grand_total,
        "currency": invoice.currency,
        "payment_terms": invoice.payment_terms,
        "bank_details": invoice.bank_details,
        "additional_charges": invoice.additional_charges,
        "notes": invoice.notes,
        "extracted_data": invoice.extracted_data,
        "created_at": invoice.created_at.isoformat(),
        "updated_at": invoice.updated_at.isoformat(),
    }

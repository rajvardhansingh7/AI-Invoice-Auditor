"""
PDF audit report generator using ReportLab.

Produces a professional single-page (or multi-page) PDF containing:
  - Header with title + generation timestamp
  - Invoice summary table (vendor, number, date, totals)
  - Risk score + recommendation
  - Discrepancy table with severity-coded rows
  - Total overcharge summary
"""

import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable,
)
from sqlalchemy import select

from backend.config import get_settings
from backend.database import async_session
from backend.models.audit_result import AuditResult
from backend.models.invoice import Invoice

logger = logging.getLogger("invoice_auditor.report_generator")
settings = get_settings()

SEVERITY_COLORS = {
    "CRITICAL": colors.HexColor("#FF4444"),
    "HIGH": colors.HexColor("#FF6B6B"),
    "MEDIUM": colors.HexColor("#FFB800"),
    "LOW": colors.HexColor("#00D4AA"),
}

ACCENT = colors.HexColor("#00D4AA")
DARK_BG = colors.HexColor("#1a1a24")
TEXT_COLOR = colors.HexColor("#333333")


def _get_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        "ReportTitle", parent=styles["Title"],
        fontSize=18, textColor=colors.HexColor("#0A0A0F"),
        spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        "SectionHeader", parent=styles["Heading2"],
        fontSize=12, textColor=colors.HexColor("#0A0A0F"),
        spaceBefore=12, spaceAfter=6,
        borderWidth=0, borderPadding=0,
    ))
    styles.add(ParagraphStyle(
        "CellText", parent=styles["Normal"],
        fontSize=8, leading=10,
    ))
    styles.add(ParagraphStyle(
        "SmallGrey", parent=styles["Normal"],
        fontSize=8, textColor=colors.grey,
    ))
    return styles


def _build_invoice_summary_table(invoice_data: dict, styles) -> Table:
    data = [
        ["Vendor", str(invoice_data.get("vendor_name") or "N/A")],
        ["GSTIN", str(invoice_data.get("vendor_gstin") or "N/A")],
        ["Invoice #", str(invoice_data.get("invoice_number") or "N/A")],
        ["Invoice Date", str(invoice_data.get("invoice_date") or "N/A")],
        ["Subtotal", f"Rs. {invoice_data.get('subtotal') or 0:,.2f}"],
        ["Total GST", f"Rs. {invoice_data.get('total_gst') or 0:,.2f}"],
        ["Grand Total", f"Rs. {invoice_data.get('grand_total') or 0:,.2f}"],
    ]
    table = Table(data, colWidths=[80, 380])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f0f0f0")),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dddddd")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    return table


def _build_risk_section(audit_data: dict, styles) -> list:
    risk_score = audit_data.get("risk_score", 0)
    recommendation = audit_data.get("recommendation", "")
    overcharge = audit_data.get("total_overcharge_amount", 0)

    risk_color = "#00D4AA" if risk_score <= 30 else "#FFB800" if risk_score <= 60 else "#FF4444"
    risk_label = "LOW" if risk_score <= 30 else "MEDIUM" if risk_score <= 60 else "HIGH"

    elements = []
    elements.append(Paragraph(
        f'Risk Score: <font color="{risk_color}" size="14"><b>{risk_score}/100</b></font> '
        f'<font color="{risk_color}">({risk_label})</font>',
        styles["Normal"],
    ))
    elements.append(Spacer(1, 4))

    if overcharge > 0:
        elements.append(Paragraph(
            f'<font color="#FF4444"><b>Total Overcharge Detected: Rs. {overcharge:,.2f}</b></font>',
            styles["Normal"],
        ))
        elements.append(Spacer(1, 4))

    if recommendation:
        elements.append(Paragraph(
            f"<b>Recommendation:</b> {recommendation}", styles["Normal"],
        ))

    return elements


def _build_discrepancy_table(discrepancies: list, styles) -> Table | Paragraph:
    if not discrepancies:
        return Paragraph(
            '<font color="#00D4AA"><b>All Clear</b></font> — No discrepancies detected.',
            styles["Normal"],
        )

    header = ["#", "Severity", "Type", "Item", "Overcharge", "Detail"]
    rows = [header]

    for i, d in enumerate(discrepancies[:25], 1):
        detail_text = str(d.get("detail") or d.get("explanation") or "")
        if len(detail_text) > 80:
            detail_text = detail_text[:77] + "..."

        rows.append([
            str(i),
            str(d.get("severity", "—")),
            str(d.get("type", "")).replace("_", " ").title(),
            str(d.get("line_item") or d.get("description") or "—")[:30],
            f"Rs. {float(d.get('overcharge') or 0):,.2f}",
            Paragraph(detail_text, styles["CellText"]),
        ])

    table = Table(rows, colWidths=[20, 50, 80, 80, 65, 175])

    style_commands = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0A0A0F")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dddddd")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8f8f8")]),
    ]

    for i, d in enumerate(discrepancies[:25], 1):
        sev = d.get("severity", "LOW")
        sev_color = SEVERITY_COLORS.get(sev, colors.grey)
        style_commands.append(("TEXTCOLOR", (1, i), (1, i), sev_color))
        style_commands.append(("FONTNAME", (1, i), (1, i), "Helvetica-Bold"))

    table.setStyle(TableStyle(style_commands))
    return table


async def generate_audit_report(invoice_id: str, audit_id: str) -> str:
    """Generate a PDF audit report and return the file path.

    Args:
        invoice_id: UUID of the audited invoice.
        audit_id: UUID of the audit result.

    Returns:
        Absolute path to the generated PDF report file.
    """
    async with async_session() as db:
        inv_result = await db.execute(
            select(Invoice).where(Invoice.id == UUID(invoice_id))
        )
        invoice = inv_result.scalar_one_or_none()
        if not invoice:
            raise ValueError(f"Invoice {invoice_id} not found.")

        aud_result = await db.execute(
            select(AuditResult).where(AuditResult.id == UUID(audit_id))
        )
        audit = aud_result.scalar_one_or_none()
        if not audit:
            raise ValueError(f"AuditResult {audit_id} not found.")

        reports_dir = Path(settings.UPLOAD_DIR) / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        file_path = reports_dir / f"audit_{invoice_id}.pdf"

        styles = _get_styles()
        doc = SimpleDocTemplate(
            str(file_path),
            pagesize=A4,
            leftMargin=15 * mm, rightMargin=15 * mm,
            topMargin=15 * mm, bottomMargin=15 * mm,
        )

        elements = []

        # Title
        elements.append(Paragraph("AI Invoice Audit Report", styles["ReportTitle"]))
        elements.append(Paragraph(
            f"Generated: {datetime.now(timezone.utc).strftime('%d %b %Y, %H:%M UTC')}",
            styles["SmallGrey"],
        ))
        elements.append(Spacer(1, 4))
        elements.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#dddddd")))
        elements.append(Spacer(1, 8))

        # Invoice summary
        invoice_data = invoice.extracted_data or {}
        invoice_data.setdefault("vendor_name", invoice.vendor_name)
        invoice_data.setdefault("vendor_gstin", invoice.vendor_gstin)
        invoice_data.setdefault("invoice_number", invoice.invoice_number)
        invoice_data.setdefault("invoice_date", invoice.invoice_date.isoformat() if invoice.invoice_date else None)
        invoice_data.setdefault("subtotal", invoice.subtotal)
        invoice_data.setdefault("total_gst", invoice.total_gst)
        invoice_data.setdefault("grand_total", invoice.grand_total)

        elements.append(Paragraph("Invoice Summary", styles["SectionHeader"]))
        elements.append(_build_invoice_summary_table(invoice_data, styles))
        elements.append(Spacer(1, 10))

        # Risk + recommendation
        audit_data = {
            "risk_score": audit.risk_score,
            "recommendation": audit.recommendation,
            "total_overcharge_amount": audit.total_overcharge_amount,
            "summary": audit.summary,
        }
        elements.append(Paragraph("Audit Result", styles["SectionHeader"]))
        elements.extend(_build_risk_section(audit_data, styles))

        if audit.summary:
            elements.append(Spacer(1, 6))
            elements.append(Paragraph(
                f"<b>Summary:</b> {audit.summary}", styles["Normal"],
            ))

        elements.append(Spacer(1, 10))

        # Discrepancies
        discrepancies = audit.discrepancies or []
        elements.append(Paragraph(
            f"Discrepancies ({len(discrepancies)})", styles["SectionHeader"],
        ))
        elements.append(_build_discrepancy_table(discrepancies, styles))

        # Footer
        elements.append(Spacer(1, 16))
        elements.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#dddddd")))
        elements.append(Spacer(1, 4))
        elements.append(Paragraph(
            "This report was generated by AI Invoice Auditor. "
            "All findings should be reviewed by a qualified finance professional.",
            styles["SmallGrey"],
        ))

        doc.build(elements)

        # Save path to audit record
        audit.report_path = str(file_path.resolve())
        await db.commit()

        logger.info("Report generated: %s", file_path)
        return str(file_path.resolve())

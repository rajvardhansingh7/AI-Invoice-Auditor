"""
Seed the database with realistic demo invoices and run audits.

Usage:  python seed_demo.py

Creates 5 invoices from 3 different vendors, each with deliberate discrepancies
that the audit engine will catch. Then runs the audit pipeline on each so the
dashboard is fully populated with charts, stats, and findings on first load.
"""

import asyncio
import uuid
import sys
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend.database import create_tables, async_session
from backend.models.invoice import Invoice, InvoiceStatus
from backend.models.rate_card import RateCard
from backend.services.auditor import run_full_audit
from backend.models.audit_result import AuditResult, AuditStatus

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
            {"description": "Packaging Material", "hsn_code": "4819", "quantity": 500, "unit": "pcs", "unit_rate": 45, "taxable_amount": 22500, "gst_rate": 18, "cgst": 2025, "sgst": 2025, "igst": 0, "total": 26550},
            {"description": "Miscellaneous Handling Fee", "hsn_code": "", "quantity": 1, "unit": "lot", "unit_rate": 3500, "taxable_amount": 3500, "gst_rate": 18, "cgst": 315, "sgst": 315, "igst": 0, "total": 4130},
        ],
        "subtotal": 274400,
        "total_gst": 20532,
        "grand_total": 294932,
        "currency": "INR",
        "payment_terms": "Net 30 days",
        "bank_details": {"bank": "HDFC Bank", "account": "50200012345678"},
        "additional_charges": [{"description": "Fuel Surcharge", "amount": 4500}],
        "notes": "Packaging HSN 4819 should be taxed at 12% not 18%",
    },
    {
        "vendor_name": "Tata Steel Processing",
        "vendor_gstin": "33AAACT5678G1Z2",
        "invoice_number": "TS-INV-2026-1192",
        "invoice_date": "2026-01-28",
        "due_date": "2026-02-27",
        "po_number": "PO-2026-0087",
        "line_items": [
            {"description": "HR Steel Coils 3mm", "hsn_code": "7208", "quantity": 25, "unit": "MT", "unit_rate": 52000, "taxable_amount": 1305000, "gst_rate": 18, "cgst": 117000, "sgst": 117000, "igst": 0, "total": 1534000},
            {"description": "CR Steel Sheets 1.5mm", "hsn_code": "7209", "quantity": 10, "unit": "MT", "unit_rate": 61000, "taxable_amount": 610000, "gst_rate": 18, "cgst": 55350, "sgst": 55350, "igst": 0, "total": 725700},
            {"description": "Documentation & Admin Fee", "hsn_code": "", "quantity": 1, "unit": "lot", "unit_rate": 5000, "taxable_amount": 5000, "gst_rate": 18, "cgst": 450, "sgst": 450, "igst": 0, "total": 5900},
        ],
        "subtotal": 1920000,
        "total_gst": 345600,
        "grand_total": 2265600,
        "currency": "INR",
        "payment_terms": "Net 45 days",
        "bank_details": {"bank": "SBI", "account": "31234567890"},
        "additional_charges": [],
        "notes": "Taxable amount for HR Coils is inflated by Rs 5,000 (should be 1,300,000)",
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
            {"description": "Service Charge - Incident Mgmt", "hsn_code": "998314", "quantity": 1, "unit": "lot", "unit_rate": 18000, "taxable_amount": 18000, "gst_rate": 18, "cgst": 1620, "sgst": 1620, "igst": 0, "total": 21240},
        ],
        "subtotal": 527000,
        "total_gst": 94860,
        "grand_total": 621860,
        "currency": "INR",
        "payment_terms": "Net 30 days",
        "bank_details": {"bank": "ICICI Bank", "account": "602345678901"},
        "additional_charges": [{"description": "Convenience Fee", "amount": 2500}],
        "notes": "",
    },
    {
        "vendor_name": "Mahindra Logistics Ltd",
        "vendor_gstin": "27AABCM1234F1Z5",
        "invoice_number": "ML-2026-00923",
        "invoice_date": "2026-02-28",
        "due_date": "2026-03-30",
        "po_number": "PO-2026-3380",
        "line_items": [
            {"description": "Freight Transport - Chennai to Bangalore", "hsn_code": "996511", "quantity": 8, "unit": "trips", "unit_rate": 12500, "taxable_amount": 100000, "gst_rate": 5, "cgst": 2500, "sgst": 2500, "igst": 0, "total": 105000},
            {"description": "Handling Charges", "hsn_code": "996812", "quantity": 8, "unit": "loads", "unit_rate": 1800, "taxable_amount": 14400, "gst_rate": 18, "cgst": 1296, "sgst": 1296, "igst": 0, "total": 16992},
        ],
        "subtotal": 114400,
        "total_gst": 7592,
        "grand_total": 121992,
        "currency": "INR",
        "payment_terms": "Net 30 days",
        "bank_details": {"bank": "HDFC Bank", "account": "50200012345678"},
        "additional_charges": [],
        "notes": "",
    },
    {
        "vendor_name": "Reliance Retail Printing",
        "vendor_gstin": "27AABCR9999K1Z1",
        "invoice_number": "RRP-INV-2026-0451",
        "invoice_date": "2026-02-10",
        "due_date": "2026-03-12",
        "po_number": "PO-MKT-2026-055",
        "line_items": [
            {"description": "Brochure Printing (A4, glossy)", "hsn_code": "4911", "quantity": 5000, "unit": "pcs", "unit_rate": 12, "taxable_amount": 60000, "gst_rate": 18, "cgst": 5400, "sgst": 5400, "igst": 0, "total": 70800},
            {"description": "Banner Printing (flex)", "hsn_code": "4911", "quantity": 200, "unit": "sqft", "unit_rate": 35, "taxable_amount": 7000, "gst_rate": 12, "cgst": 420, "sgst": 420, "igst": 0, "total": 7840},
            {"description": "Processing Fee", "hsn_code": "", "quantity": 1, "unit": "lot", "unit_rate": 1500, "taxable_amount": 1500, "gst_rate": 18, "cgst": 135, "sgst": 135, "igst": 0, "total": 1770},
        ],
        "subtotal": 68500,
        "total_gst": 11910,
        "grand_total": 80410,
        "currency": "INR",
        "payment_terms": "Net 15 days",
        "bank_details": {"bank": "Axis Bank", "account": "917020012345678"},
        "additional_charges": [],
        "notes": "Brochures billed at 18% GST but HSN 4911 (printed matter) should be 12%",
    },
]

RATE_CARDS = [
    {
        "vendor_name": "Mahindra Logistics Ltd",
        "vendor_gstin": "27AABCM1234F1Z5",
        "items": [
            {"description": "Freight Transport - Mumbai to Delhi", "unit_rate": 17500, "unit": "per trip"},
            {"description": "Warehouse Handling Charges", "unit_rate": 2000, "unit": "per load"},
            {"description": "Packaging Material", "unit_rate": 40, "unit": "per pc"},
        ],
        "contract_reference": "MSA-2025-ML-012",
    },
    {
        "vendor_name": "Wipro IT Services",
        "vendor_gstin": "29AABCW1234H1Z3",
        "items": [
            {"description": "Cloud Infrastructure Management", "unit_rate": 260000, "unit": "per month"},
            {"description": "Application Support (L2/L3)", "unit_rate": 1250, "unit": "per hour"},
        ],
        "contract_reference": "MSA-2025-WIS-007",
    },
]


def _parse_date(s):
    if not s:
        return None
    return datetime.strptime(s, "%Y-%m-%d")


async def main():
    print("Creating database tables...")
    await create_tables()

    print("Seeding rate cards...")
    async with async_session() as db:
        for rc in RATE_CARDS:
            card = RateCard(
                vendor_name=rc["vendor_name"],
                vendor_gstin=rc.get("vendor_gstin"),
                items=rc["items"],
                contract_reference=rc.get("contract_reference"),
            )
            db.add(card)
        await db.commit()
    print(f"  Added {len(RATE_CARDS)} rate cards.")

    invoice_ids = []
    print("Seeding invoices...")
    for data in DEMO_INVOICES:
        inv_id = uuid.uuid4()
        async with async_session() as db:
            inv = Invoice(
                id=inv_id,
                file_name=f"{data['invoice_number']}.pdf",
                file_path=f"uploads/demo_{inv_id}.pdf",
                file_size=125000,
                file_type="application/pdf",
                status=InvoiceStatus.EXTRACTED,
                vendor_name=data["vendor_name"],
                vendor_gstin=data["vendor_gstin"],
                invoice_number=data["invoice_number"],
                invoice_date=_parse_date(data.get("invoice_date")),
                due_date=_parse_date(data.get("due_date")),
                po_number=data.get("po_number"),
                extracted_data=data,
                line_items=data["line_items"],
                subtotal=data["subtotal"],
                total_gst=data["total_gst"],
                grand_total=data["grand_total"],
                currency=data.get("currency", "INR"),
                payment_terms=data.get("payment_terms"),
                bank_details=data.get("bank_details"),
                additional_charges=data.get("additional_charges"),
                notes=data.get("notes"),
            )
            db.add(inv)
            await db.commit()
        invoice_ids.append(str(inv_id))
        print(f"  [{data['vendor_name']}] {data['invoice_number']} -> {inv_id}")

    print("\nRunning audits on all invoices...")
    for inv_id in invoice_ids:
        audit_id = str(uuid.uuid4())
        async with async_session() as db:
            audit = AuditResult(
                id=uuid.UUID(audit_id),
                invoice_id=uuid.UUID(inv_id),
                status=AuditStatus.PENDING,
                started_at=datetime.now(timezone.utc),
            )
            db.add(audit)
            await db.commit()

        try:
            result = await run_full_audit(inv_id, audit_id)
            print(f"  Invoice {inv_id[:8]}... -> risk={result['risk_score']}, overcharge=Rs.{result['total_overcharge_amount']:,.2f}, findings={result['discrepancies_count']}")
        except Exception as e:
            print(f"  Invoice {inv_id[:8]}... -> AUDIT FAILED: {e}")

    print("\nDone! Start the servers:")
    print("  Backend:  uvicorn backend.main:app --reload --port 8000")
    print("  Frontend: cd frontend && npm run dev")
    print("  Open:     http://localhost:5173")


if __name__ == "__main__":
    asyncio.run(main())

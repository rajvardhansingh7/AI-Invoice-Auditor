"""
Core audit engine — rule-based + AI-powered invoice auditing.

THIS IS THE CORE INTELLIGENCE OF THE SYSTEM. Do not simplify this file.

Six audit checks run sequentially:
  1. Calculation verification  — quantity × rate = taxable, GST math, grand total
  2. GST/HSN validation        — HSN code → legal GST slab verification
  3. Rate card comparison       — invoice rate vs contracted rate (>2% tolerance)
  4. Duplicate invoice detection— fuzzy match on vendor + number + amount + date
  5. Mystery surcharge detection— vague line items with no contract basis
  6. AI anomaly analysis        — Claude deep reasoning on all findings + history

The orchestrator `run_full_audit` loads the invoice, runs all checks, calls Claude
for the final analysis, then persists the consolidated AuditResult to the DB.
"""

import json
import logging
from datetime import datetime, timezone
from uuid import UUID

import anthropic
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import get_settings
from backend.database import async_session
from backend.models.audit_result import AuditResult, AuditStatus
from backend.models.invoice import Invoice, InvoiceStatus
from backend.models.rate_card import RateCard
from backend.services.duplicate_detector import find_duplicates
from backend.services.gst_validator import validate_gst_rate

logger = logging.getLogger("invoice_auditor.auditor")
settings = get_settings()

# ── Thresholds ────────────────────────────────────────────────────────────────
CALC_TOLERANCE = 1.0        # Flag calculation mismatches > ₹1
RATE_CARD_TOLERANCE = 0.02  # Flag rate differences > 2%

AUDIT_ANALYSIS_PROMPT = """
You are a senior finance auditor with 15 years of experience in vendor billing for Indian companies.

Analyze this invoice and the preliminary audit findings below.

Invoice Data: {invoice_json}
Preliminary Findings: {findings}
Vendor History: {vendor_history}
Contract Terms: {contract_terms}

Your job:
1. Identify ALL discrepancies — calculation errors, wrong GST, inflated rates, fake charges
2. For each discrepancy: state the exact overcharge amount in INR
3. Classify severity: CRITICAL (fraud risk) / HIGH (clear overcharge) / MEDIUM (possible error) / LOW (minor variance)
4. Distinguish legitimate variances (fuel surcharge during price spike) from genuine overcharges
5. Recommend specific action: "Reject invoice", "Request credit note for ₹X", "Query line item Y", "Approve"

Return ONLY valid JSON (no markdown fences, no explanation):
{{
  "risk_score": 0-100,
  "recommendation": "",
  "total_overcharge_amount": 0,
  "discrepancies": [
    {{
      "type": "",
      "line_item": "",
      "billed_amount": 0,
      "correct_amount": 0,
      "overcharge": 0,
      "severity": "CRITICAL|HIGH|MEDIUM|LOW",
      "explanation": "",
      "action": ""
    }}
  ],
  "summary": ""
}}
"""

VAGUE_CHARGE_KEYWORDS = [
    "handling",
    "miscellaneous",
    "misc",
    "other charges",
    "surcharge",
    "convenience fee",
    "admin fee",
    "service charge",
    "processing fee",
    "documentation charge",
]


# ── CHECK 1: Calculation Verification ─────────────────────────────────────────

async def check_calculations(line_items: list[dict], totals: dict) -> dict:
    """Re-compute all arithmetic on the invoice and flag mismatches > ₹1.

    Checks per line item:
      - quantity × unit_rate  ≈  taxable_amount
      - taxable_amount × gst_rate / 100  ≈  total GST (CGST+SGST or IGST)
      - taxable_amount + gst  ≈  line total

    Checks on totals:
      - sum of line taxable_amounts  ≈  subtotal
      - sum of line GST  ≈  total_gst
      - subtotal + total_gst  ≈  grand_total
    """
    findings = []
    computed_subtotal = 0.0
    computed_total_gst = 0.0
    computed_grand_total = 0.0

    for idx, item in enumerate(line_items or []):
        desc = item.get("description", f"Line {idx + 1}")
        qty = float(item.get("quantity") or 0)
        rate = float(item.get("unit_rate") or 0)
        taxable = float(item.get("taxable_amount") or 0)
        gst_rate = float(item.get("gst_rate") or 0)
        cgst = float(item.get("cgst") or 0)
        sgst = float(item.get("sgst") or 0)
        igst = float(item.get("igst") or 0)
        line_total = float(item.get("total") or 0)

        expected_taxable = round(qty * rate, 2)
        if abs(expected_taxable - taxable) > CALC_TOLERANCE and qty > 0 and rate > 0:
            findings.append({
                "type": "calculation_error",
                "line_item": desc,
                "detail": f"qty({qty}) × rate(₹{rate}) = ₹{expected_taxable}, but invoice shows ₹{taxable}",
                "billed_amount": taxable,
                "correct_amount": expected_taxable,
                "overcharge": round(taxable - expected_taxable, 2),
                "severity": "HIGH" if abs(taxable - expected_taxable) > 100 else "MEDIUM",
            })

        actual_gst = cgst + sgst + igst
        expected_gst = round(taxable * gst_rate / 100, 2)
        if abs(expected_gst - actual_gst) > CALC_TOLERANCE and gst_rate > 0:
            findings.append({
                "type": "gst_calculation_error",
                "line_item": desc,
                "detail": f"taxable(₹{taxable}) × {gst_rate}% = ₹{expected_gst}, but GST on invoice is ₹{actual_gst}",
                "billed_amount": actual_gst,
                "correct_amount": expected_gst,
                "overcharge": round(actual_gst - expected_gst, 2),
                "severity": "HIGH" if abs(actual_gst - expected_gst) > 100 else "MEDIUM",
            })

        expected_line_total = round(taxable + actual_gst, 2)
        if abs(expected_line_total - line_total) > CALC_TOLERANCE and line_total > 0:
            findings.append({
                "type": "line_total_error",
                "line_item": desc,
                "detail": f"taxable(₹{taxable}) + GST(₹{actual_gst}) = ₹{expected_line_total}, but line total is ₹{line_total}",
                "billed_amount": line_total,
                "correct_amount": expected_line_total,
                "overcharge": round(line_total - expected_line_total, 2),
                "severity": "MEDIUM",
            })

        computed_subtotal += taxable
        computed_total_gst += actual_gst
        computed_grand_total += taxable + actual_gst

    invoice_subtotal = float(totals.get("subtotal") or 0)
    invoice_total_gst = float(totals.get("total_gst") or 0)
    invoice_grand_total = float(totals.get("grand_total") or 0)

    if abs(round(computed_subtotal, 2) - invoice_subtotal) > CALC_TOLERANCE and invoice_subtotal > 0:
        findings.append({
            "type": "subtotal_mismatch",
            "line_item": "Invoice Subtotal",
            "detail": f"Sum of line items = ₹{round(computed_subtotal, 2)}, but invoice subtotal is ₹{invoice_subtotal}",
            "billed_amount": invoice_subtotal,
            "correct_amount": round(computed_subtotal, 2),
            "overcharge": round(invoice_subtotal - computed_subtotal, 2),
            "severity": "HIGH",
        })

    if abs(round(computed_total_gst, 2) - invoice_total_gst) > CALC_TOLERANCE and invoice_total_gst > 0:
        findings.append({
            "type": "total_gst_mismatch",
            "line_item": "Total GST",
            "detail": f"Sum of line GST = ₹{round(computed_total_gst, 2)}, but invoice total GST is ₹{invoice_total_gst}",
            "billed_amount": invoice_total_gst,
            "correct_amount": round(computed_total_gst, 2),
            "overcharge": round(invoice_total_gst - computed_total_gst, 2),
            "severity": "HIGH",
        })

    expected_grand = round(computed_subtotal + computed_total_gst, 2)
    if abs(expected_grand - invoice_grand_total) > CALC_TOLERANCE and invoice_grand_total > 0:
        findings.append({
            "type": "grand_total_mismatch",
            "line_item": "Grand Total",
            "detail": f"Computed grand total = ₹{expected_grand}, but invoice shows ₹{invoice_grand_total}",
            "billed_amount": invoice_grand_total,
            "correct_amount": expected_grand,
            "overcharge": round(invoice_grand_total - expected_grand, 2),
            "severity": "CRITICAL" if abs(invoice_grand_total - expected_grand) > 500 else "HIGH",
        })

    return {
        "passed": len(findings) == 0,
        "findings": findings,
        "computed_subtotal": round(computed_subtotal, 2),
        "computed_total_gst": round(computed_total_gst, 2),
        "computed_grand_total": round(computed_grand_total, 2),
    }


# ── CHECK 2: GST / HSN Validation ────────────────────────────────────────────

async def check_gst_hsn(line_items: list[dict]) -> dict:
    """Validate each line item's GST rate against the legally mandated rate for its HSN/SAC code."""
    findings = []

    for idx, item in enumerate(line_items or []):
        hsn = item.get("hsn_code")
        if not hsn:
            continue

        applied_rate = float(item.get("gst_rate") or 0)
        result = validate_gst_rate(str(hsn), applied_rate)

        if result["valid"] is False:
            taxable = float(item.get("taxable_amount") or 0)
            correct_gst = round(taxable * result["correct_rate"] / 100, 2)
            billed_gst = round(taxable * applied_rate / 100, 2)

            findings.append({
                "type": "wrong_gst_slab",
                "line_item": item.get("description", f"Line {idx + 1}"),
                "hsn_code": str(hsn),
                "detail": result["message"],
                "applied_rate": applied_rate,
                "correct_rate": result["correct_rate"],
                "billed_amount": billed_gst,
                "correct_amount": correct_gst,
                "overcharge": round(billed_gst - correct_gst, 2),
                "severity": "HIGH" if abs(result["difference"]) >= 6 else "MEDIUM",
            })
        elif result["valid"] is None:
            findings.append({
                "type": "unknown_hsn_code",
                "line_item": item.get("description", f"Line {idx + 1}"),
                "hsn_code": str(hsn),
                "detail": result["message"],
                "severity": "LOW",
                "overcharge": 0,
            })

    return {
        "passed": all(f.get("type") != "wrong_gst_slab" for f in findings),
        "findings": findings,
    }


# ── CHECK 3: Rate Card Comparison ────────────────────────────────────────────

async def check_rate_card(vendor_name: str, line_items: list[dict], db: AsyncSession) -> dict:
    """Compare each line item rate against the vendor's contracted rate card.

    If no rate card exists for the vendor, this check is skipped.
    Flags items where the invoice rate exceeds the contracted rate by more than 2%.
    """
    if not vendor_name:
        return {"passed": True, "findings": [], "rate_card_found": False}

    result = await db.execute(
        select(RateCard)
        .where(RateCard.vendor_name.ilike(f"%{vendor_name}%"))
        .order_by(RateCard.created_at.desc())
        .limit(1)
    )
    rate_card = result.scalar_one_or_none()

    if not rate_card:
        return {"passed": True, "findings": [], "rate_card_found": False}

    card_items = {
        item.get("description", "").lower().strip(): item
        for item in (rate_card.items or [])
    }

    findings = []
    for idx, inv_item in enumerate(line_items or []):
        inv_desc = (inv_item.get("description") or "").lower().strip()
        inv_rate = float(inv_item.get("unit_rate") or 0)

        if inv_rate <= 0:
            continue

        matched_card_item = card_items.get(inv_desc)

        if matched_card_item is None:
            # Try partial matching
            for card_desc, card_item in card_items.items():
                if card_desc in inv_desc or inv_desc in card_desc:
                    matched_card_item = card_item
                    break

        if matched_card_item is None:
            continue

        contracted_rate = float(matched_card_item.get("unit_rate") or matched_card_item.get("rate") or 0)
        if contracted_rate <= 0:
            continue

        deviation = (inv_rate - contracted_rate) / contracted_rate

        if deviation > RATE_CARD_TOLERANCE:
            qty = float(inv_item.get("quantity") or 1)
            overcharge_per_unit = round(inv_rate - contracted_rate, 2)
            total_overcharge = round(overcharge_per_unit * qty, 2)

            findings.append({
                "type": "rate_card_overcharge",
                "line_item": inv_item.get("description", f"Line {idx + 1}"),
                "invoice_rate": inv_rate,
                "contracted_rate": contracted_rate,
                "deviation_percent": round(deviation * 100, 2),
                "overcharge_per_unit": overcharge_per_unit,
                "billed_amount": round(inv_rate * qty, 2),
                "correct_amount": round(contracted_rate * qty, 2),
                "overcharge": total_overcharge,
                "severity": "CRITICAL" if deviation > 0.20 else ("HIGH" if deviation > 0.10 else "MEDIUM"),
                "detail": (
                    f"Invoice rate ₹{inv_rate} exceeds contracted rate ₹{contracted_rate} "
                    f"by {round(deviation * 100, 1)}% (₹{overcharge_per_unit}/unit × {qty} units = ₹{total_overcharge})"
                ),
            })

    return {
        "passed": len(findings) == 0,
        "findings": findings,
        "rate_card_found": True,
        "rate_card_vendor": rate_card.vendor_name,
        "rate_card_id": str(rate_card.id),
    }


# ── CHECK 4: Duplicate Invoice Detection ─────────────────────────────────────

async def check_duplicates(invoice_data: dict, current_invoice_id: str, db: AsyncSession) -> dict:
    """Delegate to the duplicate_detector service for fuzzy matching."""
    return await find_duplicates(invoice_data, current_invoice_id, db)


# ── CHECK 5: Mystery Surcharge Detection ─────────────────────────────────────

async def check_surcharges(line_items: list[dict], additional_charges: list[dict] | None) -> dict:
    """Flag any line items or additional charges with vague descriptions and no contract basis.

    The business reason: vendors sometimes add ambiguous charges like "handling fee"
    or "miscellaneous" that aren't backed by any contractual agreement. These need
    human review because they may be legitimate (e.g., a fuel surcharge during a
    diesel price spike) or entirely fabricated.
    """
    findings = []

    all_items = list(line_items or [])
    for charge in (additional_charges or []):
        if isinstance(charge, dict):
            all_items.append(charge)
        elif isinstance(charge, str):
            all_items.append({"description": charge, "total": 0})

    for idx, item in enumerate(all_items):
        desc = (item.get("description") or "").lower().strip()
        if not desc:
            continue

        matched_keywords = [kw for kw in VAGUE_CHARGE_KEYWORDS if kw in desc]

        if matched_keywords:
            amount = float(item.get("total") or item.get("amount") or item.get("taxable_amount") or 0)
            findings.append({
                "type": "mystery_surcharge",
                "line_item": item.get("description", f"Charge {idx + 1}"),
                "matched_keywords": matched_keywords,
                "amount": amount,
                "overcharge": amount,  # entire amount is suspect until justified
                "severity": "HIGH" if amount > 500 else "MEDIUM",
                "detail": (
                    f"Vague charge '{item.get('description')}' (₹{amount}) matches "
                    f"suspicious keywords: {', '.join(matched_keywords)}. "
                    f"No contract basis found — requires justification."
                ),
            })

    return {
        "passed": len(findings) == 0,
        "findings": findings,
    }


# ── CHECK 6: AI Anomaly Analysis ─────────────────────────────────────────────

async def run_ai_analysis(
    invoice_data: dict,
    findings: dict,
    vendor_history: list[dict] | None = None,
    contract_terms: str | None = None,
) -> dict:
    """Send everything to Claude for deep analysis.

    This is the final check — Claude sees the full invoice, all preliminary findings,
    vendor history, and contract terms. It applies 15 years of finance auditor reasoning
    to catch patterns that rule-based checks miss: rate escalation patterns over time,
    correlations between vague charges and contract renewal dates, etc.
    """
    if not settings.ANTHROPIC_API_KEY:
        return {
            "skipped": True,
            "reason": "ANTHROPIC_API_KEY not configured — AI analysis unavailable.",
        }

    prompt = AUDIT_ANALYSIS_PROMPT.format(
        invoice_json=json.dumps(invoice_data, indent=2, default=str),
        findings=json.dumps(findings, indent=2, default=str),
        vendor_history=json.dumps(vendor_history or [], indent=2, default=str),
        contract_terms=contract_terms or "No contract terms on file.",
    )

    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

    try:
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt}],
        )
        raw_text = response.content[0].text

        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned[cleaned.index("\n") + 1:]
        if cleaned.endswith("```"):
            cleaned = cleaned[: cleaned.rfind("```")]

        ai_result = json.loads(cleaned.strip())
        return ai_result

    except json.JSONDecodeError as e:
        logger.error("Claude returned unparseable JSON for AI analysis: %s", e)
        return {"error": f"AI response was not valid JSON: {e}", "raw_response": raw_text[:500]}
    except anthropic.APIError as e:
        logger.error("Anthropic API error during AI analysis: %s", e)
        return {"error": f"API error: {e}"}


# ── Orchestrator ──────────────────────────────────────────────────────────────

async def run_full_audit(invoice_id: str, audit_id: str, progress_callback=None) -> dict:
    """Execute all 6 audit checks and persist consolidated results.

    Args:
        invoice_id: UUID string of the invoice to audit.
        audit_id: UUID string of the AuditResult record to populate.
        progress_callback: Optional callable(stage, status) for SSE progress.

    Returns:
        The consolidated audit result dictionary.
    """

    async def _emit(stage: str, status: str):
        if progress_callback:
            await progress_callback(stage, status)

    async with async_session() as db:
        result = await db.execute(
            select(Invoice).where(Invoice.id == UUID(invoice_id))
        )
        invoice = result.scalar_one_or_none()
        if not invoice:
            raise ValueError(f"Invoice {invoice_id} not found.")
        if not invoice.extracted_data:
            raise ValueError(f"Invoice {invoice_id} has no extracted data — run extraction first.")

        result = await db.execute(
            select(AuditResult).where(AuditResult.id == UUID(audit_id))
        )
        audit = result.scalar_one_or_none()
        if not audit:
            raise ValueError(f"AuditResult {audit_id} not found.")

        audit.status = AuditStatus.IN_PROGRESS
        await db.commit()

        extracted = invoice.extracted_data
        line_items = extracted.get("line_items", [])
        totals = {
            "subtotal": extracted.get("subtotal"),
            "total_gst": extracted.get("total_gst"),
            "grand_total": extracted.get("grand_total"),
        }

        all_findings = []

        # ── CHECK 1: Calculation verification ──
        await _emit("calculation_check", "running")
        try:
            calc_result = await check_calculations(line_items, totals)
            audit.calculation_check = calc_result
            all_findings.extend(calc_result.get("findings", []))
        except Exception as e:
            logger.exception("Calculation check failed: %s", e)
            audit.calculation_check = {"error": str(e)}
        await _emit("calculation_check", "completed")

        # ── CHECK 2: GST / HSN validation ──
        await _emit("gst_validation", "running")
        try:
            gst_result = await check_gst_hsn(line_items)
            audit.gst_check = gst_result
            all_findings.extend(gst_result.get("findings", []))
        except Exception as e:
            logger.exception("GST check failed: %s", e)
            audit.gst_check = {"error": str(e)}
        await _emit("gst_validation", "completed")

        # ── CHECK 3: Rate card comparison ──
        await _emit("rate_card_comparison", "running")
        try:
            rc_result = await check_rate_card(
                invoice.vendor_name or extracted.get("vendor_name", ""),
                line_items,
                db,
            )
            audit.rate_card_check = rc_result
            all_findings.extend(rc_result.get("findings", []))
        except Exception as e:
            logger.exception("Rate card check failed: %s", e)
            audit.rate_card_check = {"error": str(e)}
        await _emit("rate_card_comparison", "completed")

        # ── CHECK 4: Duplicate detection ──
        await _emit("duplicate_detection", "running")
        try:
            dup_result = await check_duplicates(extracted, invoice_id, db)
            audit.duplicate_check = dup_result
            if dup_result.get("has_duplicates"):
                all_findings.append({
                    "type": "duplicate_invoice",
                    "detail": f"Potential duplicate(s) found: {len(dup_result.get('duplicates', []))} match(es)",
                    "duplicates": dup_result.get("duplicates", []),
                    "severity": "CRITICAL",
                    "overcharge": float(extracted.get("grand_total") or 0),
                })
        except Exception as e:
            logger.exception("Duplicate check failed: %s", e)
            audit.duplicate_check = {"error": str(e)}
        await _emit("duplicate_detection", "completed")

        # ── CHECK 5: Surcharge detection ──
        await _emit("surcharge_detection", "running")
        try:
            sc_result = await check_surcharges(
                line_items, extracted.get("additional_charges")
            )
            audit.surcharge_check = sc_result
            all_findings.extend(sc_result.get("findings", []))
        except Exception as e:
            logger.exception("Surcharge check failed: %s", e)
            audit.surcharge_check = {"error": str(e)}
        await _emit("surcharge_detection", "completed")

        # ── CHECK 6: AI anomaly analysis ──
        await _emit("ai_anomaly_analysis", "running")
        try:
            vendor_history = await _get_vendor_history(
                invoice.vendor_name or extracted.get("vendor_name", ""), invoice_id, db
            )
            ai_result = await run_ai_analysis(
                invoice_data=extracted,
                findings={
                    "calculation_check": audit.calculation_check,
                    "gst_check": audit.gst_check,
                    "rate_card_check": audit.rate_card_check,
                    "duplicate_check": audit.duplicate_check,
                    "surcharge_check": audit.surcharge_check,
                },
                vendor_history=vendor_history,
            )
            audit.ai_analysis = ai_result

            if not ai_result.get("error") and not ai_result.get("skipped"):
                ai_discrepancies = ai_result.get("discrepancies", [])
                all_findings.extend(ai_discrepancies)
        except Exception as e:
            logger.exception("AI analysis failed: %s", e)
            audit.ai_analysis = {"error": str(e)}
        await _emit("ai_anomaly_analysis", "completed")

        # ── Consolidate results ──
        total_overcharge = sum(
            float(f.get("overcharge") or 0) for f in all_findings if float(f.get("overcharge") or 0) > 0
        )

        risk_score = _compute_risk_score(all_findings, total_overcharge, extracted)
        recommendation = _compute_recommendation(risk_score, total_overcharge, all_findings)

        if isinstance(audit.ai_analysis, dict) and "risk_score" in audit.ai_analysis:
            ai_risk = audit.ai_analysis["risk_score"]
            risk_score = max(risk_score, int(ai_risk))
            if audit.ai_analysis.get("recommendation"):
                recommendation = audit.ai_analysis["recommendation"]

        audit.discrepancies = all_findings
        audit.risk_score = risk_score
        audit.total_overcharge_amount = round(total_overcharge, 2)
        audit.recommendation = recommendation
        audit.summary = _build_summary(all_findings, total_overcharge, risk_score)
        audit.status = AuditStatus.COMPLETED
        audit.completed_at = datetime.now(timezone.utc)

        invoice.status = InvoiceStatus.AUDITED
        await db.commit()

        # Generate PDF report
        try:
            from backend.services.report_generator import generate_audit_report
            await generate_audit_report(invoice_id, audit_id)
        except Exception as e:
            logger.warning("Report generation failed (non-fatal): %s", e)

        await _emit("done", "completed")

        logger.info(
            "Audit complete for invoice %s — risk: %d, overcharge: ₹%.2f, findings: %d",
            invoice_id, risk_score, total_overcharge, len(all_findings),
        )

        return {
            "audit_id": audit_id,
            "invoice_id": invoice_id,
            "risk_score": risk_score,
            "total_overcharge_amount": round(total_overcharge, 2),
            "recommendation": recommendation,
            "discrepancies_count": len(all_findings),
        }


# ── Helper functions ──────────────────────────────────────────────────────────

def _compute_risk_score(findings: list[dict], total_overcharge: float, extracted: dict) -> int:
    """Heuristic risk score (0-100) based on finding count, severity, and overcharge ratio."""
    if not findings:
        return 0

    severity_weights = {"CRITICAL": 25, "HIGH": 15, "MEDIUM": 8, "LOW": 3}
    weighted = sum(severity_weights.get(f.get("severity", "LOW"), 3) for f in findings)

    grand_total = float(extracted.get("grand_total") or 1)
    overcharge_ratio = total_overcharge / grand_total if grand_total > 0 else 0

    score = min(100, int(weighted + overcharge_ratio * 50))
    return max(0, score)


def _compute_recommendation(risk_score: int, total_overcharge: float, findings: list[dict]) -> str:
    """Generate a human-readable recommendation based on risk level."""
    has_critical = any(f.get("severity") == "CRITICAL" for f in findings)

    if has_critical or risk_score >= 70:
        return f"Reject invoice — ₹{total_overcharge:,.2f} in overcharges detected. Immediate escalation recommended."
    elif risk_score >= 40:
        return f"Request credit note for ₹{total_overcharge:,.2f}. Query flagged line items with vendor before payment."
    elif risk_score >= 15:
        return f"Minor discrepancies found (₹{total_overcharge:,.2f}). Review flagged items, likely safe to approve with adjustments."
    else:
        return "Approve — no significant discrepancies found."


def _build_summary(findings: list[dict], total_overcharge: float, risk_score: int) -> str:
    """Build a concise text summary of the audit results."""
    if not findings:
        return "All checks passed. No discrepancies detected."

    type_counts: dict[str, int] = {}
    for f in findings:
        ftype = f.get("type", "unknown")
        type_counts[ftype] = type_counts.get(ftype, 0) + 1

    parts = [f"{count} {ftype.replace('_', ' ')}(s)" for ftype, count in type_counts.items()]
    breakdown = ", ".join(parts)

    return (
        f"Found {len(findings)} discrepanc{'y' if len(findings) == 1 else 'ies'}: {breakdown}. "
        f"Total overcharge: ₹{total_overcharge:,.2f}. Risk score: {risk_score}/100."
    )


async def _get_vendor_history(vendor_name: str, current_invoice_id: str, db: AsyncSession) -> list[dict]:
    """Pull recent invoices from the same vendor for historical context."""
    if not vendor_name:
        return []

    result = await db.execute(
        select(Invoice)
        .where(Invoice.vendor_name.ilike(f"%{vendor_name}%"))
        .where(Invoice.id != UUID(current_invoice_id))
        .where(Invoice.status.in_([InvoiceStatus.EXTRACTED, InvoiceStatus.AUDITED]))
        .order_by(Invoice.created_at.desc())
        .limit(10)
    )
    past_invoices = result.scalars().all()

    return [
        {
            "invoice_number": inv.invoice_number,
            "date": inv.invoice_date.isoformat() if inv.invoice_date else None,
            "grand_total": inv.grand_total,
            "line_item_count": len(inv.line_items) if inv.line_items else 0,
        }
        for inv in past_invoices
    ]

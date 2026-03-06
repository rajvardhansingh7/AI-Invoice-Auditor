# 🧾 AI Invoice Auditor — Cursor Project Prompt
## Model: claude-opus-4-6 | Full-Stack Professional Build

---

## 🎯 PROJECT OVERVIEW

Build a **production-grade AI Invoice Auditor SaaS** that automatically detects overcharges, billing errors, GST discrepancies, and fraud patterns in vendor invoices. This is a real financial tool — every design and logic decision must be driven by how finance teams actually work.

---

## 🏗️ TECH STACK

```
Frontend:   React + Vite + TailwindCSS + Framer Motion
Backend:    FastAPI (Python)
AI Engine:  Anthropic Claude claude-opus-4-6 via API
OCR:        pdf2image + pytesseract OR PyMuPDF (fitz)
Database:   PostgreSQL (via SQLAlchemy) + Redis (job queue)
Storage:    Cloudinary or local /uploads
Deployment: Railway / Render / Fly.io
```

---

## 📁 PROJECT STRUCTURE

```
invoice-auditor/
├── backend/
│   ├── main.py                    # FastAPI app entry
│   ├── config.py                  # Env vars (ANTHROPIC_API_KEY goes here)
│   ├── routes/
│   │   ├── invoices.py            # Upload, list, get invoice routes
│   │   ├── audit.py               # Trigger audit, get results
│   │   └── dashboard.py           # Analytics & summary endpoints
│   ├── services/
│   │   ├── extractor.py           # OCR + Claude extraction pipeline
│   │   ├── auditor.py             # Business logic: discrepancy rules
│   │   ├── gst_validator.py       # HSN code → GST slab verification
│   │   ├── duplicate_detector.py  # Fuzzy match duplicate invoices
│   │   └── report_generator.py    # PDF audit report builder
│   ├── models/
│   │   ├── invoice.py             # Invoice DB model
│   │   ├── audit_result.py        # AuditResult DB model
│   │   └── rate_card.py           # Vendor rate card model
│   └── database.py
│
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── pages/
│   │   │   ├── Dashboard.jsx      # Main analytics dashboard
│   │   │   ├── Upload.jsx         # Drag-drop invoice uploader
│   │   │   ├── AuditDetail.jsx    # Per-invoice audit breakdown
│   │   │   └── VendorProfile.jsx  # Vendor billing history
│   │   ├── components/
│   │   │   ├── InvoiceCard.jsx
│   │   │   ├── DiscrepancyTable.jsx
│   │   │   ├── RiskBadge.jsx
│   │   │   ├── AuditTimeline.jsx
│   │   │   └── SummaryStats.jsx
│   │   └── hooks/
│   │       ├── useInvoiceUpload.js
│   │       └── useAuditStream.js  # SSE for live audit progress
│   └── index.html
│
├── .env.example                   # Template (no real keys)
└── README.md
```

---

## ⚙️ BACKEND INSTRUCTIONS

### 1. FastAPI Setup (`main.py`)
```python
# Build a FastAPI app with:
# - CORS enabled for frontend origin
# - /api/v1 prefix for all routes
# - Background task queue for invoice processing
# - Server-Sent Events (SSE) endpoint for live audit progress streaming
# - Global exception handler returning structured error JSON
```

### 2. Invoice Extraction Service (`extractor.py`)

```python
# PIPELINE:
# Step 1: Accept PDF or image file
# Step 2: Convert to base64 image (use PyMuPDF for PDFs → images)
# Step 3: Send to Claude claude-opus-4-6 with this EXACT system prompt:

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
"""

# Step 4: Parse Claude's JSON response
# Step 5: Store extracted data in PostgreSQL
# Step 6: Trigger audit pipeline
```

### 3. Audit Engine (`auditor.py`) — THE CORE INTELLIGENCE

```python
# Build a rule-based + AI-powered audit system with these checks:

# CHECK 1: CALCULATION VERIFICATION
# Re-compute: quantity × unit_rate = taxable_amount
# Re-compute: taxable_amount × gst_rate / 100 = gst_amount
# Re-compute: sum of line items = grand_total
# Flag any mismatch > ₹1

# CHECK 2: GST/HSN VALIDATION
# Load HSN master table (embed top 500 HSN codes with correct GST slabs)
# Check: does the GST rate on invoice match the legal GST rate for that HSN?
# Flag: wrong slab applied (e.g., 18% charged on an item that should be 12%)

# CHECK 3: RATE CARD COMPARISON
# If vendor has an uploaded rate card:
#   - Compare each line item rate to contracted rate
#   - Flag if invoice rate > contracted rate by > 2%
# If no rate card: use Claude to estimate if rates seem anomalous vs historical

# CHECK 4: DUPLICATE INVOICE DETECTION
# Fuzzy match on: vendor_name + invoice_number + grand_total + date (±7 days)
# Flag any invoice matching >85% similarity as potential duplicate

# CHECK 5: MYSTERY SURCHARGE DETECTION
# Flag any line item where description contains vague terms:
#   ["handling", "miscellaneous", "misc", "other charges", "surcharge",
#    "convenience fee", "admin fee", "service charge"] 
# AND no contract basis exists for it

# CHECK 6: AI ANOMALY ANALYSIS (Claude claude-opus-4-6)
# Send extracted invoice + audit findings to Claude with this prompt:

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

Return JSON:
{
  "risk_score": 0-100,
  "recommendation": "",
  "total_overcharge_amount": 0,
  "discrepancies": [
    {
      "type": "",
      "line_item": "",
      "billed_amount": 0,
      "correct_amount": 0,
      "overcharge": 0,
      "severity": "CRITICAL|HIGH|MEDIUM|LOW",
      "explanation": "",
      "action": ""
    }
  ],
  "summary": ""
}
"""
```

### 4. GST Validator (`gst_validator.py`)
```python
# Embed HSN → GST rate mapping for at least these categories:
# Logistics/courier services: SAC 996812 → 18%
# Raw materials (steel): HSN 7208 → 18%
# Packaging material: HSN 4819 → 12%  
# Food items (processed): HSN 2106 → 5% or 18%
# IT services: SAC 998314 → 18%
# Build lookup function: validate_gst_rate(hsn_code, applied_rate) → {valid: bool, correct_rate: int, difference: float}
```

---

## 🎨 FRONTEND INSTRUCTIONS

### Design System
```
Theme: Dark professional finance dashboard
Primary: #0A0A0F (near-black background)
Surface: #111118 (card background)  
Accent: #00D4AA (teal-green — "money saved" color)
Danger: #FF4444 (overcharge alerts)
Warning: #FFB800 (medium risk)
Text: #E8E8F0 (primary), #6B6B8A (muted)
Font: 'Syne' (headers) + 'JetBrains Mono' (numbers/data)
Border: 1px solid rgba(255,255,255,0.06)
```

### Dashboard Page (`Dashboard.jsx`)
```jsx
// Layout: Full-width dark dashboard

// TOP ROW — 4 stat cards with animated counters:
// [Total Invoices Processed] [Total Billed Amount ₹] [Overcharges Found ₹] [Recovery Rate %]
// Each card: subtle glow on hover, number counts up on mount with Framer Motion

// MIDDLE ROW:
// Left (60%): Bar chart — "Overcharges by Vendor" (Recharts)
// Right (40%): Donut chart — "Discrepancy Types breakdown"

// BOTTOM ROW:
// Full-width table: Recent Invoices with columns:
// [Invoice #] [Vendor] [Date] [Billed] [Overcharge] [Risk Score] [Status] [Action]
// Risk score shown as colored pill: 0-30 green, 31-60 orange, 61-100 red
// Clicking a row opens AuditDetail slide-over panel

// Add real-time refresh: poll /api/v1/dashboard/summary every 30 seconds
```

### Upload Page (`Upload.jsx`)
```jsx
// Hero drag-and-drop zone:
// - Animated dashed border that pulses
// - Accepts PDF, PNG, JPG, TIFF
// - Shows file preview thumbnail on drop
// - Multi-file upload support (batch processing)

// After upload: show live progress with stages:
// [Uploading] → [OCR Extraction] → [AI Analysis] → [Audit Rules] → [Complete]
// Use SSE (EventSource) to stream real-time progress from backend
// Each stage: animated checkmark when done, spinner while running

// Post-processing: show mini summary card with key findings
// Button: "View Full Audit Report"
```

### Audit Detail Page (`AuditDetail.jsx`)
```jsx
// Two-panel layout:
// LEFT (40%): Rendered invoice preview (PDF viewer or image)
//   - Highlight discrepant line items with red overlay
//   - Click a highlight → right panel scrolls to that discrepancy

// RIGHT (60%): Audit findings
//   - Risk score meter (gauge chart, 0-100)
//   - Recommendation banner (approve/reject/query)
//   - Discrepancy cards — one per finding:
//     [Type badge] [Description] [Billed: ₹X vs Correct: ₹Y] [Overcharge: ₹Z] [Severity]
//   - Total overcharge summary box (highlighted in accent color)
//   - Action buttons: [Download Report PDF] [Mark Resolved] [Escalate]
```

---

## 🔌 API ENDPOINTS TO BUILD

```
POST   /api/v1/invoices/upload          → Upload invoice file(s)
GET    /api/v1/invoices/                → List all invoices (paginated)
GET    /api/v1/invoices/{id}            → Get invoice + extracted data
POST   /api/v1/invoices/{id}/audit      → Trigger audit (async)
GET    /api/v1/invoices/{id}/audit/stream → SSE live audit progress
GET    /api/v1/invoices/{id}/report     → Download audit report PDF
POST   /api/v1/rate-cards/              → Upload vendor rate card
GET    /api/v1/dashboard/summary        → Aggregated stats
GET    /api/v1/vendors/                 → Vendor list with risk scores
```

---

## 🌍 DEPLOYMENT INSTRUCTIONS

```bash
# Backend: Deploy to Railway
# 1. railway init
# 2. Add env vars: ANTHROPIC_API_KEY, DATABASE_URL, REDIS_URL
# 3. railway up

# Frontend: Deploy to Vercel
# 1. vercel --prod
# 2. Set VITE_API_URL to Railway backend URL

# Database: Railway PostgreSQL plugin
# Redis: Railway Redis plugin
```

---

## 🔐 ENVIRONMENT VARIABLES

```env
# backend/.env (DO NOT COMMIT)
ANTHROPIC_API_KEY=             # ← You will fill this in
DATABASE_URL=postgresql://...
REDIS_URL=redis://...
MAX_FILE_SIZE_MB=50
ALLOWED_ORIGINS=http://localhost:5173,https://yourdomain.com

# frontend/.env
VITE_API_URL=http://localhost:8000
```

---

## 🚀 GETTING STARTED STEPS FOR CURSOR

Tell Cursor AI to execute these in order:

1. **"Set up the FastAPI backend with all routes and database models"**
2. **"Build the invoice extraction pipeline using PyMuPDF and Claude claude-opus-4-6"**
3. **"Implement all 6 audit checks in auditor.py with the business rules above"**
4. **"Create the React frontend with the dark dashboard design system"**
5. **"Add SSE streaming for real-time audit progress on the upload page"**
6. **"Build the invoice detail page with side-by-side PDF preview and findings"**
7. **"Add PDF report generation for completed audits"**
8. **"Write the deployment config for Railway + Vercel"**

---

## ✅ SUCCESS CHECKLIST

- [ ] Upload a PDF invoice → structured JSON extracted in < 30 seconds
- [ ] Calculation errors are caught with exact ₹ discrepancy
- [ ] Wrong GST rate flagged with correct rate shown
- [ ] Duplicate invoices detected across vendors
- [ ] Dashboard shows total overcharges recovered
- [ ] Works on real logistics, raw material, and marketing invoices
- [ ] Deployed live with working URL

---

## 💡 KEY INSIGHT FOR THE WRITE-UP

> The hardest problem isn't extraction — it's *context*. 
> A 3% price increase might be a legitimate annual revision or outright fraud.
> The system must know the difference by tracking vendor history, contract dates, 
> and market conditions. This is why Claude claude-opus-4-6's reasoning, not just OCR, 
> is the core of the audit engine.

---

*Built for the Finance Team AI Invoice Auditor Challenge*
*Model: claude-opus-4-6 | Stack: FastAPI + React + PostgreSQL*

# AI Invoice Auditor

A production-grade AI-powered system that automatically detects overcharges, billing errors, GST discrepancies, and fraud patterns in vendor invoices. Built for Indian B2B finance teams.

**Live Demo:** [Frontend (Vercel)](https://ai-invoice-auditor.vercel.app) | [Backend API (Render)](https://ai-invoice-auditor-api.onrender.com/health)

---

## What It Does

Upload a vendor invoice (PDF/image) and the system:

1. **Extracts** all structured data — line items, GST, totals, vendor info
2. **Audits** the invoice through 6 independent checks
3. **Scores** the risk (0-100) and recommends action (Approve / Request Credit Note / Reject)
4. **Generates** a PDF audit report with all findings

### The 6 Audit Checks

| # | Check | What It Catches |
|---|-------|-----------------|
| 1 | **Calculation Verification** | qty x rate != taxable amount, GST math errors, wrong grand total |
| 2 | **GST/HSN Validation** | Wrong GST slab applied (e.g. 18% charged when HSN mandates 12%) |
| 3 | **Rate Card Comparison** | Invoice rate exceeds contracted rate by >2% |
| 4 | **Duplicate Detection** | Fuzzy match on vendor + invoice number + amount + date |
| 5 | **Mystery Surcharge Detection** | Vague charges like "handling fee", "miscellaneous" with no contract basis |
| 6 | **AI Anomaly Analysis** | Deep reasoning on all findings + vendor history (requires API key) |

---

## Tech Stack

```
Frontend:   React 19 + Vite + TailwindCSS 4 + Framer Motion + Recharts
Backend:    FastAPI (Python) + SQLAlchemy (async)
Database:   SQLite (local/demo) or PostgreSQL (production)
AI Engine:  Anthropic Claude (optional — runs in demo mode without API key)
PDF:        PyMuPDF (extraction) + ReportLab (report generation)
Matching:   thefuzz + python-Levenshtein (duplicate detection)
```

---

## Screenshots

### Dashboard
Dark analytics dashboard with animated stat cards, overcharge-by-vendor bar chart, discrepancy type breakdown, and recent invoices table.

### Upload
Drag-and-drop upload with real-time SSE progress — watch extraction and all 6 audit stages complete live.

### Audit Detail
Side-by-side invoice preview + findings panel with risk gauge, severity-coded discrepancy table, and PDF report download.

---

## Quick Start (Local)

### Prerequisites
- Python 3.11+
- Node.js 18+

### 1. Clone & install

```bash
git clone https://github.com/rajvardhansingh7/AI-Invoice-Auditor.git
cd AI-Invoice-Auditor

# Backend
pip install -r requirements.txt
cp .env.example backend/.env

# Frontend
cd frontend
npm install
cd ..
```

### 2. Seed demo data

```bash
python seed_demo.py
```

This creates 5 realistic invoices from 4 Indian vendors (Mahindra Logistics, Tata Steel, Wipro IT, Reliance Retail), adds rate cards, and runs the full audit pipeline. The dashboard will be populated with charts and findings immediately.

### 3. Start servers

```bash
# Terminal 1 — Backend (port 8000)
python -m uvicorn backend.main:app --reload --port 8000

# Terminal 2 — Frontend (port 5173)
cd frontend && npm run dev
```

Open **http://localhost:5173**

---

## Demo Mode

When `ANTHROPIC_API_KEY` is empty (default), the system runs in **demo mode**:

- **Extraction** returns realistic Indian B2B invoice data (no API calls)
- **Checks 1-5** run fully — calculation, GST, rate card, duplicate, surcharge detection all work on real logic
- **Check 6** (AI analysis) is skipped gracefully
- **PDF reports** are generated for every audit

This means the entire app works end-to-end without spending a single API credit.

---

## API Endpoints

```
POST   /api/v1/invoices/upload             Upload invoice file(s)
GET    /api/v1/invoices/                   List all invoices (paginated)
GET    /api/v1/invoices/{id}               Get invoice + extracted data
POST   /api/v1/invoices/{id}/audit         Trigger audit (async)
GET    /api/v1/invoices/{id}/audit/stream  SSE live audit progress
GET    /api/v1/invoices/{id}/audit         Get audit results
GET    /api/v1/invoices/{id}/report        Download PDF audit report
POST   /api/v1/rate-cards/                 Upload vendor rate card
GET    /api/v1/rate-cards/                 List rate cards
GET    /api/v1/dashboard/summary           Aggregated stats
GET    /api/v1/dashboard/vendors           Vendor list with risk scores
GET    /api/v1/dashboard/overcharges-by-vendor  Chart data
GET    /api/v1/dashboard/discrepancy-types      Chart data
GET    /health                             Health check
```

---

## Project Structure

```
AI-Invoice-Auditor/
├── backend/
│   ├── main.py                  # FastAPI app, CORS, auto-seed on boot
│   ├── config.py                # Environment config (pydantic-settings)
│   ├── database.py              # SQLAlchemy async engine (SQLite/PostgreSQL)
│   ├── models/
│   │   ├── invoice.py           # Invoice model with status tracking
│   │   ├── audit_result.py      # AuditResult with per-check JSON fields
│   │   └── rate_card.py         # Vendor contracted rates
│   ├── routes/
│   │   ├── invoices.py          # Upload, list, get
│   │   ├── audit.py             # Trigger audit, SSE stream, results
│   │   ├── dashboard.py         # Analytics endpoints
│   │   └── rate_cards.py        # Rate card CRUD
│   └── services/
│       ├── extractor.py         # PDF → Claude Vision → structured JSON
│       ├── auditor.py           # 6-check audit engine (DO NOT SIMPLIFY)
│       ├── gst_validator.py     # HSN code → legal GST rate lookup
│       ├── duplicate_detector.py # Fuzzy matching with weighted scoring
│       └── report_generator.py  # ReportLab PDF generation
├── frontend/
│   ├── src/
│   │   ├── pages/               # Dashboard, Upload, AuditDetail, VendorProfile
│   │   ├── components/          # RiskBadge, DiscrepancyTable, AuditTimeline, etc.
│   │   ├── hooks/               # useInvoiceUpload, useAuditStream (SSE)
│   │   └── lib/api.js           # Axios API client
│   ├── vercel.json              # SPA routing config
│   └── vite.config.js
├── seed_demo.py                 # Populate DB with realistic demo data
├── render.yaml                  # Render deployment config
├── requirements.txt             # Python dependencies
└── .env.example                 # Environment template
```

---

## Deployment

### Backend → Render (Free)

1. Connect your GitHub repo on [render.com](https://render.com)
2. Create a **Web Service** with:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
3. Add env vars: `DATABASE_URL=sqlite+aiosqlite:///./invoice_auditor.db`, `ALLOWED_ORIGINS=*`
4. The app auto-seeds demo data on first boot

### Frontend → Vercel (Free)

1. Import repo on [vercel.com](https://vercel.com)
2. Set **Root Directory** to `frontend`
3. Add env var: `VITE_API_URL=https://your-render-url.onrender.com`
4. Deploy

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | No | `""` | Leave empty for demo mode |
| `DATABASE_URL` | No | `sqlite+aiosqlite:///./invoice_auditor.db` | SQLite or PostgreSQL connection string |
| `ALLOWED_ORIGINS` | No | `http://localhost:5173` | CORS origins (use `*` for deployment) |
| `UPLOAD_DIR` | No | `uploads` | File upload directory |
| `MAX_FILE_SIZE_MB` | No | `50` | Max upload size |
| `VITE_API_URL` | Frontend | `""` | Backend URL for production |

---

## Key Design Decision

> The hardest problem isn't extraction — it's *context*.
> A 3% price increase might be a legitimate annual revision or outright fraud.
> The system must know the difference by tracking vendor history, contract dates,
> and market conditions. This is why Claude's reasoning, not just OCR,
> is the core of the audit engine.

The audit intelligence lives in `backend/services/auditor.py` — this file is intentionally complex because real financial auditing requires nuanced, multi-layered checks. Never simplify it.

---

## License

MIT

---

Built by [Rajvardhan Singh](https://github.com/rajvardhansingh7)

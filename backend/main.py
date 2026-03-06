import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.config import get_settings
from backend.database import create_tables

logger = logging.getLogger("invoice_auditor")
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting AI Invoice Auditor backend...")
    await create_tables()
    logger.info("Database tables ready.")
    await _auto_seed_if_empty()
    yield
    logger.info("Shutting down.")


async def _auto_seed_if_empty():
    """Seed demo data on first boot (needed for ephemeral filesystems like Render)."""
    from backend.database import async_session
    from backend.models.invoice import Invoice
    from sqlalchemy import select, func

    async with async_session() as db:
        count = (await db.execute(select(func.count()).select_from(Invoice))).scalar()
        if count and count > 0:
            logger.info("Database already has %d invoices, skipping seed.", count)
            return

    logger.info("Empty database detected — seeding demo data...")
    try:
        import importlib
        seed = importlib.import_module("seed_demo")
        await seed.main()
        logger.info("Demo data seeded successfully.")
    except Exception as e:
        logger.warning("Auto-seed failed (non-fatal): %s", e)


app = FastAPI(
    title="AI Invoice Auditor",
    description="Automatically detect overcharges, billing errors, GST discrepancies, and fraud patterns in vendor invoices.",
    version="1.0.0",
    lifespan=lifespan,
)

_origins = settings.allowed_origins_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if "*" in _origins else _origins,
    allow_origin_regex=r"https://.*\.vercel\.app" if "*" not in _origins else None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_server_error",
            "message": "An unexpected error occurred. Please try again later.",
            "detail": str(exc) if settings.ANTHROPIC_API_KEY == "" else None,
        },
    )


from backend.routes.invoices import router as invoices_router
from backend.routes.audit import router as audit_router
from backend.routes.dashboard import router as dashboard_router
from backend.routes.rate_cards import router as rate_cards_router

app.include_router(invoices_router, prefix="/api/v1")
app.include_router(audit_router, prefix="/api/v1")
app.include_router(dashboard_router, prefix="/api/v1")
app.include_router(rate_cards_router, prefix="/api/v1")


upload_dir = Path(settings.UPLOAD_DIR)
upload_dir.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(upload_dir)), name="uploads")


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "AI Invoice Auditor"}

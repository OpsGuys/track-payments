import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.api.settings import get_email_settings, get_gas_settings
from app.services.email_invoices import fetch_and_persist_email_invoices
from app.services.gas_scraper import fetch_and_persist_gas_invoices
from app.services.leasing_scraper import fetch_and_persist_leasing_invoices

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("/run-email")
async def run_email_job(db: AsyncSession = Depends(get_db)) -> dict:
    logger.info("POST /api/jobs/run-email called")

    creds = await get_email_settings(db)
    host = creds.get("email_host", "")
    user = creds.get("email_user", "")
    password = creds.get("email_password", "")
    if not host or not user or not password:
        raise HTTPException(
            status_code=400,
            detail="Email credentials not configured. Go to Settings to set them up.",
        )

    port = int(creds.get("email_port", "993"))
    use_ssl = creds.get("email_use_ssl", "true").lower() == "true"
    lookback_months = int(creds.get("email_lookback_months", "1"))

    try:
        count = await fetch_and_persist_email_invoices(
            session=db,
            email_host=host,
            email_port=port,
            email_use_ssl=use_ssl,
            email_user=user,
            email_password=password,
            lookback_months=lookback_months,
            limit=50,
        )
        logger.info("POST /api/jobs/run-email completed - processed=%d", count)
        return {"ok": True, "processed": count}
    except Exception as e:
        logger.exception("POST /api/jobs/run-email failed: %s", e)
        raise


@router.post("/run-gas")
async def run_gas_job(db: AsyncSession = Depends(get_db)) -> dict:
    logger.info("POST /api/jobs/run-gas called")

    creds = await get_gas_settings(db)
    username = creds.get("gas_username", "")
    password = creds.get("gas_password", "")
    if not username or not password:
        raise HTTPException(
            status_code=400,
            detail="Gas portal credentials not configured. Go to Settings to set them up.",
        )

    try:
        count = await fetch_and_persist_gas_invoices(
            session=db,
            username=username,
            password=password,
        )
        logger.info("POST /api/jobs/run-gas completed - processed=%d", count)
        return {"ok": True, "processed": count}
    except Exception as e:
        logger.exception("POST /api/jobs/run-gas failed: %s", e)
        raise


@router.post("/run-leasing")
async def run_leasing_job(db: AsyncSession = Depends(get_db)) -> dict:
    logger.info("POST /api/jobs/run-leasing called")
    try:
        count = await fetch_and_persist_leasing_invoices(db)
        logger.info("POST /api/jobs/run-leasing completed - processed=%d", count)
        return {"ok": True, "processed": count}
    except Exception as e:
        logger.exception("POST /api/jobs/run-leasing failed: %s", e)
        raise

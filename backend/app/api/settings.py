"""API for managing application settings stored in the database."""
import imaplib
import logging
from datetime import datetime
from typing import Optional

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import AppSetting

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/settings", tags=["settings"])

EMAIL_KEYS = (
    "email_host", "email_port", "email_use_ssl",
    "email_user", "email_password", "email_lookback_months",
)

GAS_KEYS = ("gas_username", "gas_password")
GAS_BASE_URL = "https://invoice.gas-elinpelin.eu"


class EmailSettings(BaseModel):
    email_host: str = ""
    email_port: int = 993
    email_use_ssl: bool = True
    email_user: str = ""
    email_password: str = ""
    email_lookback_months: int = 1


class EmailSettingsResponse(BaseModel):
    email_host: str = ""
    email_port: int = 993
    email_use_ssl: bool = True
    email_user: str = ""
    has_password: bool = False
    email_lookback_months: int = 1
    updated_at: Optional[str] = None


async def _get_setting(db: AsyncSession, key: str) -> Optional[str]:
    result = await db.execute(select(AppSetting).where(AppSetting.key == key))
    row = result.scalar_one_or_none()
    return row.value if row else None


async def _set_setting(db: AsyncSession, key: str, value: str) -> None:
    result = await db.execute(select(AppSetting).where(AppSetting.key == key))
    existing = result.scalar_one_or_none()
    if existing:
        existing.value = value
        existing.updated_at = datetime.utcnow()
    else:
        db.add(AppSetting(key=key, value=value, updated_at=datetime.utcnow()))
    await db.flush()


async def get_email_settings(db: AsyncSession) -> dict[str, str]:
    """Read all email_* settings from the DB."""
    result = await db.execute(
        select(AppSetting).where(AppSetting.key.in_(EMAIL_KEYS))
    )
    rows = {row.key: row.value for row in result.scalars().all()}
    return rows


@router.get("/email", response_model=EmailSettingsResponse)
async def get_email(db: AsyncSession = Depends(get_db)) -> EmailSettingsResponse:
    rows = await get_email_settings(db)
    updated_at = None
    result = await db.execute(
        select(AppSetting.updated_at)
        .where(AppSetting.key == "email_host")
    )
    row = result.scalar_one_or_none()
    if row:
        updated_at = row.isoformat()

    return EmailSettingsResponse(
        email_host=rows.get("email_host", ""),
        email_port=int(rows.get("email_port", "993")),
        email_use_ssl=rows.get("email_use_ssl", "true").lower() == "true",
        email_user=rows.get("email_user", ""),
        has_password=bool(rows.get("email_password", "")),
        email_lookback_months=int(rows.get("email_lookback_months", "1")),
        updated_at=updated_at,
    )


@router.put("/email", response_model=EmailSettingsResponse)
async def save_email(body: EmailSettings, db: AsyncSession = Depends(get_db)) -> EmailSettingsResponse:
    await _set_setting(db, "email_host", body.email_host)
    await _set_setting(db, "email_port", str(body.email_port))
    await _set_setting(db, "email_use_ssl", str(body.email_use_ssl).lower())
    await _set_setting(db, "email_user", body.email_user)
    await _set_setting(db, "email_lookback_months", str(body.email_lookback_months))
    if body.email_password:
        await _set_setting(db, "email_password", body.email_password)
    logger.info("save_email: saved email settings for user=%s host=%s lookback=%d months",
                body.email_user, body.email_host, body.email_lookback_months)

    return EmailSettingsResponse(
        email_host=body.email_host,
        email_port=body.email_port,
        email_use_ssl=body.email_use_ssl,
        email_user=body.email_user,
        has_password=bool(body.email_password or await _get_setting(db, "email_password")),
        email_lookback_months=body.email_lookback_months,
        updated_at=datetime.utcnow().isoformat(),
    )


class EmailTestResult(BaseModel):
    success: bool
    message: str


@router.post("/email/test", response_model=EmailTestResult)
async def test_email(db: AsyncSession = Depends(get_db)) -> EmailTestResult:
    """Test saved email credentials by attempting an IMAP login."""
    rows = await get_email_settings(db)
    host = rows.get("email_host", "")
    user = rows.get("email_user", "")
    password = rows.get("email_password", "")
    port = int(rows.get("email_port", "993"))
    use_ssl = rows.get("email_use_ssl", "true").lower() == "true"

    if not host or not user or not password:
        return EmailTestResult(success=False, message="Credentials incomplete. Save host, user, and password first.")

    try:
        if use_ssl:
            conn = imaplib.IMAP4_SSL(host, port=port)
        else:
            conn = imaplib.IMAP4(host, port=port)
        conn.login(user, password)
        status, data = conn.select("INBOX", readonly=True)
        msg_count = data[0].decode() if data and data[0] else "?"
        conn.logout()
        logger.info("test_email: success for %s@%s — %s messages in INBOX", user, host, msg_count)
        return EmailTestResult(success=True, message=f"Connected successfully. INBOX has {msg_count} messages.")
    except imaplib.IMAP4.error as e:
        logger.warning("test_email: IMAP error for %s@%s — %s", user, host, e)
        return EmailTestResult(success=False, message=f"IMAP login failed: {e}")
    except Exception as e:
        logger.warning("test_email: connection error for %s@%s — %s", user, host, e)
        return EmailTestResult(success=False, message=f"Connection failed: {e}")


# ---------------------------------------------------------------------------
# Gas portal settings (invoice.gas-elinpelin.eu)
# ---------------------------------------------------------------------------

class GasSettings(BaseModel):
    gas_username: str = ""
    gas_password: str = ""


class GasSettingsResponse(BaseModel):
    gas_username: str = ""
    has_password: bool = False
    updated_at: Optional[str] = None


class GasTestResult(BaseModel):
    success: bool
    message: str


async def get_gas_settings(db: AsyncSession) -> dict[str, str]:
    """Read all gas_* settings from the DB."""
    result = await db.execute(
        select(AppSetting).where(AppSetting.key.in_(GAS_KEYS))
    )
    return {row.key: row.value for row in result.scalars().all()}


@router.get("/gas", response_model=GasSettingsResponse)
async def get_gas(db: AsyncSession = Depends(get_db)) -> GasSettingsResponse:
    rows = await get_gas_settings(db)
    updated_at = None
    result = await db.execute(
        select(AppSetting.updated_at).where(AppSetting.key == "gas_username")
    )
    row = result.scalar_one_or_none()
    if row:
        updated_at = row.isoformat()

    return GasSettingsResponse(
        gas_username=rows.get("gas_username", ""),
        has_password=bool(rows.get("gas_password", "")),
        updated_at=updated_at,
    )


@router.put("/gas", response_model=GasSettingsResponse)
async def save_gas(body: GasSettings, db: AsyncSession = Depends(get_db)) -> GasSettingsResponse:
    await _set_setting(db, "gas_username", body.gas_username)
    if body.gas_password:
        await _set_setting(db, "gas_password", body.gas_password)
    logger.info("save_gas: saved gas settings for user=%s", body.gas_username)

    return GasSettingsResponse(
        gas_username=body.gas_username,
        has_password=bool(body.gas_password or await _get_setting(db, "gas_password")),
        updated_at=datetime.utcnow().isoformat(),
    )


@router.post("/gas/test", response_model=GasTestResult)
async def test_gas(db: AsyncSession = Depends(get_db)) -> GasTestResult:
    """Test saved gas portal credentials by attempting a login."""
    rows = await get_gas_settings(db)
    username = rows.get("gas_username", "")
    password = rows.get("gas_password", "")

    if not username or not password:
        return GasTestResult(success=False, message="Credentials incomplete. Save username and password first.")

    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=15) as client:
            login_url = f"{GAS_BASE_URL}/session/login"
            resp = await client.post(
                login_url,
                data={"username": username, "password": password},
            )
            if resp.status_code == 200 and "/session/login" not in str(resp.url):
                logger.info("test_gas: login succeeded for user=%s", username)
                return GasTestResult(success=True, message="Login successful.")
            logger.warning("test_gas: login failed for user=%s status=%s url=%s", username, resp.status_code, resp.url)
            return GasTestResult(success=False, message="Login failed. Check username and password.")
    except Exception as e:
        logger.warning("test_gas: connection error — %s", e)
        return GasTestResult(success=False, message=f"Connection failed: {e}")

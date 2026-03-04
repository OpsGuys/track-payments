"""Fetch gas invoices from the invoice.gas-elinpelin.eu portal API."""
import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import uuid4

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Invoice

logger = logging.getLogger(__name__)

GAS_BASE_URL = "https://invoice.gas-elinpelin.eu"
BGN_EUR_RATE = Decimal("1.95583")


async def _login(client: httpx.AsyncClient, username: str, password: str) -> bool:
    resp = await client.post(
        f"{GAS_BASE_URL}/api/Account/Login",
        json={"Email": username, "Password": password},
    )
    if resp.status_code != 200:
        logger.error("gas_scraper: login failed status=%s body=%s", resp.status_code, resp.text[:300])
        return False
    data = resp.json()
    if not data.get("Success"):
        logger.error("gas_scraper: login unsuccessful: %s", data)
        return False
    logger.info("gas_scraper: login succeeded for user=%s", username)
    return True


async def _fetch_invoice_list(client: httpx.AsyncClient) -> list[dict]:
    resp = await client.get(f"{GAS_BASE_URL}/api/Clients/Invoices")
    if resp.status_code != 200:
        logger.error("gas_scraper: failed to fetch invoice list status=%s", resp.status_code)
        return []
    data = resp.json()
    items = data.get("Items", [])
    logger.info("gas_scraper: fetched %d invoices from list (total=%s)", len(items), data.get("Count"))
    return items


async def _fetch_invoice_detail(client: httpx.AsyncClient, invoice_id: int) -> Optional[dict]:
    resp = await client.get(f"{GAS_BASE_URL}/api/Clients/Invoices/{invoice_id}")
    if resp.status_code != 200:
        logger.warning("gas_scraper: failed to fetch detail for id=%s status=%s", invoice_id, resp.status_code)
        return None
    return resp.json()


def _extract_consumption_mwh(detail: dict) -> Optional[Decimal]:
    """Sum up MWh quantities from invoice line items."""
    for item in detail.get("Items", []):
        product = item.get("Product") or {}
        if product.get("Unit") == "MWh":
            qty = item.get("Quantity")
            if qty is not None:
                return Decimal(str(qty))
    return None


def _parse_api_date(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except (ValueError, TypeError):
        return None


MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def _format_billing_period(s: Optional[str]) -> tuple[Optional[str], Optional[date]]:
    """Convert DateOfService string to ('January 2026', date(2026,1,31))."""
    d = _parse_api_date(s)
    if not d:
        return None, None
    label = f"{MONTH_NAMES[d.month - 1]} {d.year}"
    return label, d


async def upsert_gas_invoice(session: AsyncSession, record: dict) -> Optional[Invoice]:
    external_id = record.get("external_id") or ""
    source = "gas_portal"
    invoice_type = "gas"

    result = await session.execute(
        select(Invoice).where(
            Invoice.invoice_type == invoice_type,
            Invoice.source == source,
            Invoice.external_id == external_id,
        )
    )
    existing = result.scalar_one_or_none()

    if existing:
        logger.info("gas_scraper: updating invoice id=%s external_id=%s", existing.id, external_id)
        existing.client_name = record.get("client_name")
        existing.total_amount = record.get("total_amount")
        existing.total_consumption_mwh = record.get("total_consumption_mwh")
        existing.currency = record.get("currency")
        existing.due_date = record.get("due_date")
        existing.billing_period = record.get("billing_period")
        existing.billing_date = record.get("billing_date")
        existing.raw_metadata = record.get("raw_metadata")
        existing.updated_at = datetime.utcnow()
        await session.flush()
        return existing

    logger.info("gas_scraper: inserting new invoice external_id=%s amount=%s mwh=%s period=%s",
                external_id, record.get("total_amount"), record.get("total_consumption_mwh"),
                record.get("billing_period"))
    inv = Invoice(
        id=uuid4(),
        invoice_type=invoice_type,
        source=source,
        external_id=external_id,
        client_name=record.get("client_name"),
        total_amount=record.get("total_amount"),
        total_consumption_mwh=record.get("total_consumption_mwh"),
        currency=record.get("currency"),
        due_date=record.get("due_date"),
        billing_period=record.get("billing_period"),
        billing_date=record.get("billing_date"),
        raw_metadata=record.get("raw_metadata"),
    )
    session.add(inv)
    await session.flush()
    return inv


async def fetch_and_persist_gas_invoices(
    session: AsyncSession,
    username: str,
    password: str,
) -> int:
    """Login to gas portal, fetch all invoices, and persist them."""
    upserted = 0

    async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
        if not await _login(client, username, password):
            raise RuntimeError("Gas portal login failed")

        invoice_list = await _fetch_invoice_list(client)
        if not invoice_list:
            logger.warning("gas_scraper: no invoices returned from portal")
            return 0

        for i, inv_summary in enumerate(invoice_list, 1):
            inv_id = inv_summary.get("ID")
            inv_number = inv_summary.get("Number", "")
            logger.info("gas_scraper: processing invoice %d/%d id=%s number=%s",
                        i, len(invoice_list), inv_id, inv_number)

            detail = await _fetch_invoice_detail(client, inv_id)
            if not detail:
                logger.warning("gas_scraper: skipping invoice %s - could not fetch detail", inv_id)
                continue

            consumption_mwh = _extract_consumption_mwh(detail)
            client_info = detail.get("Client") or {}
            billing_period, billing_date = _format_billing_period(detail.get("DateOfService"))

            original_currency = detail.get("BaseCurrencyCode") or detail.get("CurrencyCode") or ""
            raw_amount = Decimal(str(detail["TotalAmount"])) if detail.get("TotalAmount") is not None else None

            if raw_amount is not None and original_currency.upper() == "BGN":
                amount_eur = (raw_amount / BGN_EUR_RATE).quantize(Decimal("0.01"))
            else:
                amount_eur = raw_amount

            record = {
                "external_id": inv_number,
                "client_name": client_info.get("Name"),
                "total_amount": amount_eur,
                "total_consumption_mwh": consumption_mwh,
                "currency": "EUR",
                "due_date": _parse_api_date(detail.get("DueDate")),
                "billing_period": billing_period,
                "billing_date": billing_date,
                "raw_metadata": {
                    "portal_id": inv_id,
                    "date": detail.get("Date"),
                    "date_of_service": detail.get("DateOfService"),
                    "original_currency": original_currency,
                    "original_amount": float(raw_amount) if raw_amount is not None else None,
                    "net_amount": detail.get("NetAmount"),
                    "tax_amount": detail.get("TaxAmount"),
                    "items": [
                        {
                            "product": (item.get("Product") or {}).get("Name"),
                            "unit": (item.get("Product") or {}).get("Unit"),
                            "quantity": item.get("Quantity"),
                            "price": item.get("Price"),
                            "sum": item.get("Sum"),
                        }
                        for item in detail.get("Items", [])
                    ],
                },
            }

            try:
                await upsert_gas_invoice(session, record)
                upserted += 1
            except Exception:
                logger.exception("gas_scraper: error upserting invoice %s", inv_number)
                await session.rollback()

    logger.info("gas_scraper: done — %d invoice(s) upserted", upserted)
    return upserted

"""Fetch emails from inbox, extract Electrohold PDF invoices, parse and persist."""
import email
import imaplib
import logging
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Invoice
from app.services.electrohold_parser import parse_electrohold_pdf

logger = logging.getLogger(__name__)

ELECTROHOLD_SENDER = "info@invoices.electrohold.bg"


def _fetch_emails_with_pdfs(
    host: str,
    port: int,
    use_ssl: bool,
    user: str,
    password: str,
    lookback_months: int = 1,
    limit: Optional[int] = 50,
) -> list[tuple[bytes, Optional[str], Optional[str]]]:
    """Connect via IMAP, search from sender, return list of (pdf_bytes, message_id, filename)."""
    logger.info(
        "email_fetch: start - host=%s port=%s ssl=%s user=%s sender_filter=%s lookback=%d months limit=%s",
        host, port, use_ssl, user, ELECTROHOLD_SENDER, lookback_months, limit,
    )
    if not host or not user:
        logger.warning("email_fetch: host or user not configured, skipping")
        return []
    if not password:
        logger.warning("email_fetch: password is empty - login will likely fail")

    port = port or (993 if use_ssl else 143)
    raw_pdfs: list[tuple[bytes, Optional[str], Optional[str]]] = []
    since_date = (datetime.utcnow() - timedelta(days=lookback_months * 30)).strftime("%d-%b-%Y")

    try:
        logger.info("email_fetch: connecting to %s:%s (ssl=%s)", host, port, use_ssl)
        if use_ssl:
            conn = imaplib.IMAP4_SSL(host, port=port)
        else:
            conn = imaplib.IMAP4(host, port=port)
        logger.info("email_fetch: connected, logging in as %s", user)
        conn.login(user, password)
        logger.info("email_fetch: login OK")

        status, mailbox_data = conn.select("INBOX", readonly=True)
        logger.info("email_fetch: SELECT INBOX status=%s messages=%s", status, mailbox_data)

        search_criteria = f'(FROM "{ELECTROHOLD_SENDER}" SINCE {since_date})'
        logger.info("email_fetch: UID SEARCH with criteria: %s", search_criteria)
        status, data = conn.uid("SEARCH", None, search_criteria)
        logger.info("email_fetch: search status=%s raw_ids_length=%s", status, len(data[0]) if data and data[0] else 0)

        if status != "OK" or not data or not data[0]:
            logger.warning("email_fetch: no emails matched search (status=%s, data=%s)", status, data)
            conn.logout()
            return []

        ids = data[0].split()
        logger.info("email_fetch: matched %d email UID(s)", len(ids))
        if limit:
            ids = ids[-limit:]
            logger.info("email_fetch: limited to last %d", limit)

        for idx, uid in enumerate(ids):
            try:
                logger.info("email_fetch: UID FETCH message %d/%d uid=%s", idx + 1, len(ids), uid)
                status, msg_data = conn.uid("FETCH", uid, "(BODY.PEEK[])")
                if status != "OK" or not msg_data:
                    logger.warning("email_fetch: fetch failed for uid=%s status=%s", uid, status)
                    continue
                raw = msg_data[0]
                if isinstance(raw, tuple):
                    raw = raw[1]
                msg = email.message_from_bytes(raw)
                msg_id = msg.get("Message-ID")
                subject = msg.get("Subject", "(no subject)")
                from_addr = msg.get("From", "(unknown)")
                msg_date = msg.get("Date", "(no date)")
                all_keys = list(msg.keys())
                logger.info(
                    "email_fetch: uid=%s from=%s date=%s subject=%s headers=%s",
                    uid, from_addr, msg_date, subject, all_keys,
                )

                pdf_count_for_msg = 0
                part_index = 0
                for part in msg.walk():
                    part_index += 1
                    if part.get_content_maintype() == "multipart":
                        continue
                    content_type = part.get_content_type()
                    filename = part.get_filename()
                    disp = str(part.get("Content-Disposition", ""))
                    logger.info(
                        "email_fetch: uid=%s part=%d type=%s filename=%s disposition=%s",
                        uid, part_index, content_type, filename, disp,
                    )
                    if filename and filename.lower().endswith(".pdf"):
                        payload = part.get_payload(decode=True)
                        if payload:
                            logger.info(
                                "email_fetch: uid=%s found PDF attachment: %s (%d bytes)",
                                uid, filename, len(payload),
                            )
                            raw_pdfs.append((payload, msg_id, filename))
                            pdf_count_for_msg += 1
                        else:
                            logger.warning("email_fetch: uid=%s PDF %s has empty payload", uid, filename)
                if pdf_count_for_msg == 0:
                    logger.info("email_fetch: uid=%s - no PDF attachments found in this email", uid)
            except Exception as e:
                logger.exception("email_fetch: error processing uid=%s: %s", uid, e)
                continue

        logger.info("email_fetch: done - total PDFs extracted: %d", len(raw_pdfs))
        conn.logout()
    except imaplib.IMAP4.error as e:
        logger.error("email_fetch: IMAP error: %s", e, exc_info=True)
    except Exception as e:
        logger.exception("email_fetch: unexpected error: %s", e)
    return raw_pdfs


def _safe_decimal(val) -> Optional[Decimal]:
    """Convert any value to Decimal, stripping units/currency text."""
    if val is None:
        return None
    if isinstance(val, Decimal):
        return val
    s = str(val)
    s = re.sub(r"[^\d.,\-]", "", s)
    s = s.replace(",", ".")
    if not s:
        return None
    try:
        return Decimal(s)
    except Exception:
        return None


def _safe_date(val) -> Optional[date]:
    """Convert a string to a date object, handling various formats."""
    if val is None:
        return None
    if isinstance(val, date):
        return val
    s = str(val).strip()
    if s in ("YYYY-MM-DD", "null", "None", ""):
        return None
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass
    m = re.search(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", s)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            pass
    return None


async def upsert_electricity_invoice(session: AsyncSession, record: dict) -> Optional[Invoice]:
    external_id = record.get("external_id") or ""
    source = "email"
    invoice_type = "electricity"

    total_amount = _safe_decimal(record.get("total_amount"))
    total_consumption = _safe_decimal(record.get("total_consumption_kwh"))
    due_date = _safe_date(record.get("due_date"))

    logger.info(
        "upsert_electricity: external_id=%s client=%s amount=%s consumption=%s due=%s",
        external_id, record.get("client_number"), total_amount, total_consumption, due_date,
    )
    result = await session.execute(
        select(Invoice).where(
            Invoice.invoice_type == invoice_type,
            Invoice.source == source,
            Invoice.external_id == (external_id or None),
        )
    )
    existing = result.scalar_one_or_none()
    if existing:
        logger.info("upsert_electricity: updating existing invoice id=%s", existing.id)
        existing.client_name = record.get("client_name")
        existing.address = record.get("address")
        existing.client_number = record.get("client_number")
        existing.total_amount = total_amount
        existing.total_consumption_kwh = total_consumption
        existing.due_date = due_date
        existing.raw_metadata = record.get("raw_metadata")
        existing.updated_at = datetime.utcnow()
        await session.flush()
        return existing
    logger.info("upsert_electricity: inserting new invoice external_id=%s", external_id)
    inv = Invoice(
        id=uuid4(),
        invoice_type=invoice_type,
        source=source,
        external_id=external_id or None,
        client_name=record.get("client_name"),
        address=record.get("address"),
        client_number=record.get("client_number"),
        total_amount=total_amount,
        total_consumption_kwh=total_consumption,
        due_date=due_date,
        raw_metadata=record.get("raw_metadata"),
    )
    session.add(inv)
    await session.flush()
    return inv


async def _get_parsed_filenames(session: AsyncSession) -> set[str]:
    result = await session.execute(
        select(Invoice.raw_metadata["pdf_filename"].astext).where(
            Invoice.invoice_type == "electricity",
            Invoice.source == "email",
            Invoice.raw_metadata["pdf_filename"].astext.isnot(None),
        )
    )
    return {row[0] for row in result.all() if row[0]}


async def fetch_and_persist_email_invoices(
    session: AsyncSession,
    email_host: str,
    email_port: int,
    email_use_ssl: bool,
    email_user: str,
    email_password: str,
    lookback_months: int = 1,
    limit: Optional[int] = 50,
) -> int:
    """Fetch emails from Electrohold sender, parse new PDFs, upsert invoices."""
    logger.info("fetch_and_persist_email_invoices: starting (lookback=%d months)", lookback_months)
    pdfs = _fetch_emails_with_pdfs(
        host=email_host,
        port=email_port,
        use_ssl=email_use_ssl,
        user=email_user,
        password=email_password,
        lookback_months=lookback_months,
        limit=limit,
    )
    logger.info("fetch_and_persist_email_invoices: got %d PDF(s) from mailbox", len(pdfs))

    already_parsed = await _get_parsed_filenames(session)
    logger.info("fetch_and_persist_email_invoices: %d filename(s) already in DB", len(already_parsed))

    count = 0
    skipped = 0
    for i, (pdf_bytes, msg_id, pdf_filename) in enumerate(pdfs):
        if pdf_filename and pdf_filename in already_parsed:
            logger.info(
                "fetch_and_persist_email_invoices: SKIP PDF %d/%d '%s' - already parsed",
                i + 1, len(pdfs), pdf_filename,
            )
            skipped += 1
            continue

        logger.info(
            "fetch_and_persist_email_invoices: parsing PDF %d/%d '%s' (%d bytes, msg_id=%s)",
            i + 1, len(pdfs), pdf_filename, len(pdf_bytes), msg_id,
        )
        try:
            records = parse_electrohold_pdf(pdf_bytes)
            logger.info("fetch_and_persist_email_invoices: PDF %d produced %d record(s)", i + 1, len(records))
            for j, record in enumerate(records):
                if pdf_filename:
                    meta = record.get("raw_metadata") or {}
                    meta["pdf_filename"] = pdf_filename
                    record["raw_metadata"] = meta
                logger.info(
                    "fetch_and_persist_email_invoices: record %d/%d - name=%s client_number=%s amount=%s consumption=%s due=%s external_id=%s",
                    j + 1, len(records),
                    record.get("client_name"), record.get("client_number"),
                    record.get("total_amount"), record.get("total_consumption_kwh"),
                    record.get("due_date"), record.get("external_id"),
                )
                await upsert_electricity_invoice(session, record)
                count += 1
                if pdf_filename:
                    already_parsed.add(pdf_filename)
        except Exception as e:
            logger.exception("fetch_and_persist_email_invoices: error parsing PDF %d: %s", i + 1, e)
    logger.info(
        "fetch_and_persist_email_invoices: done - %d invoice(s) upserted, %d skipped (already parsed)",
        count, skipped,
    )
    return count

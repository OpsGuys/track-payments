"""Parse leasing invoices from PDF files in a local directory.

Drop PDF files from the UniCredit e-Leasing portal into the
`leasing-invoices/` folder. Only F01 (invoice) files are parsed;
L09/L10 cover letters are skipped.

Extracted fields:
  - Document number (ФАКТУРА No / СМЕТКА No)
  - Contract number (from реф / IBAN suffix)
  - Description (Наименование — line item text)
  - Issue date, Due date
  - IBAN, Amount (EUR & BGN), Currency
  - Lease type (car / motorcycle mapped from contract number)
"""
import logging
import os
import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Optional
from uuid import uuid4

import pdfplumber
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Invoice

logger = logging.getLogger(__name__)

PDF_DIR = os.environ.get("LEASING_PDF_DIR", "/data/leasing-invoices")

CONTRACT_TYPE: dict[str, str] = {
    "167735": "motorcycle",
    "162365": "car",
}


def _parse_date(s: str) -> Optional[date]:
    if not s or not s.strip():
        return None
    s = s.strip()
    for fmt in ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            continue
    return None


def _parse_decimal(s: str) -> Optional[Decimal]:
    if not s:
        return None
    s = "".join(c for c in s if c.isdigit() or c in ".,-")
    s = s.replace(",", ".").replace(" ", "")
    if not s:
        return None
    try:
        return Decimal(s)
    except Exception:
        return None


def _is_cover_letter(filename: str) -> bool:
    """L09/L10 files are notification letters, not invoices."""
    name = filename.upper()
    return "_L09_" in name or "_L10_" in name or "_L11_" in name


def parse_leasing_pdf(pdf_path: str) -> Optional[dict]:
    """Extract invoice data from a single UniCredit leasing PDF."""
    filename = Path(pdf_path).name
    logger.info("parse_leasing_pdf: %s", filename)

    if _is_cover_letter(filename):
        logger.info("parse_leasing_pdf: skipping cover letter %s", filename)
        return None

    try:
        full_text = ""
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text() or ""
                full_text += page_text + "\n"
    except Exception as e:
        logger.error("parse_leasing_pdf: failed to read %s: %s", pdf_path, e)
        return None

    if not full_text.strip():
        logger.warning("parse_leasing_pdf: no text in %s", pdf_path)
        return None

    logger.debug("parse_leasing_pdf: text:\n%s", full_text[:2000])

    # --- Document number: ФАКТУРА No XXXX or СМЕТКА No XXXX ---
    doc_match = re.search(
        r"(?:ФАКТУРА|СМЕТКА)\s+No\s+(\d+)",
        full_text,
    )
    doc_num = doc_match.group(1) if doc_match else ""
    doc_type = ""
    if doc_match:
        doc_type = "ФАКТУРА" if "ФАКТУРА" in doc_match.group(0) else "СМЕТКА"

    # --- Issue date: Дата: DD.MM.YYYY ---
    date_match = re.search(r"Дата:\s*(\d{1,2}\.\d{1,2}\.\d{4})", full_text)
    issue_date = _parse_date(date_match.group(1)) if date_match else None

    # --- Contract number: from реф.XXXXX / реф XXXXX / IBAN UC suffix ---
    contract = ""
    ref_match = re.search(r"реф\.?\s*(\d{5,})", full_text)
    if ref_match:
        contract = ref_match.group(1)
    else:
        iban_match = re.search(r"IBAN:\s*BG\w+UC(\d{5,})", full_text)
        if iban_match:
            contract = iban_match.group(1)
        else:
            id_match = re.search(r"идентификатор\s+(\d{5,})", full_text)
            if id_match:
                contract = id_match.group(1)

    # --- Description (Наименование): the line-item text after "1 " ---
    # The table header is: No Наименование Колич/Сума ...
    # The first line item starts with: 1 <description text>
    desc = ""
    desc_match = re.search(
        r"No\s+Наименование\s+Колич.+?\n"
        r"1\s+(.+?)(?:\n|$)",
        full_text,
        re.DOTALL,
    )
    if desc_match:
        desc = desc_match.group(1).strip()

    # --- Due date ---
    # Pattern 1: "Плащането е дължимо до: DD.MM.YYYY"
    due_date: Optional[date] = None
    due_match = re.search(
        r"Плащането е дължимо до:\s*(\d{1,2}\.\d{1,2}\.\d{4})",
        full_text,
    )
    if due_match:
        due_date = _parse_date(due_match.group(1))
    else:
        # Pattern 2: "падеж DD.MM.YYYY" inside description
        padej_match = re.search(r"падеж\s+(\d{1,2}\.\d{1,2}\.\d{4})", full_text)
        if padej_match:
            due_date = _parse_date(padej_match.group(1))

    # --- IBAN ---
    iban = ""
    iban_full = re.search(r"IBAN:\s*(BG\w{18,})", full_text)
    if iban_full:
        iban = iban_full.group(1)

    # --- Amounts: "Обща ст/ст: EUR_VALUE BGN_VALUE" ---
    amount_eur: Optional[Decimal] = None
    amount_bgn: Optional[Decimal] = None
    total_match = re.search(
        r"Обща ст/ст:\s*([\d.,]+)\s+([\d.,]+)",
        full_text,
    )
    if total_match:
        amount_eur = _parse_decimal(total_match.group(1))
        amount_bgn = _parse_decimal(total_match.group(2))

    lease_type = CONTRACT_TYPE.get(contract, "car")

    logger.info(
        "parse_leasing_pdf: doc=%s(%s) contract=%s type=%s desc=%s "
        "date=%s due=%s eur=%s bgn=%s iban=%s",
        doc_num, doc_type, contract, lease_type, desc[:80],
        issue_date, due_date, amount_eur, amount_bgn, iban,
    )

    if not doc_num:
        logger.warning("parse_leasing_pdf: no doc number in %s, using filename stem", filename)
        doc_num = Path(pdf_path).stem

    return {
        "external_id": doc_num,
        "amount": amount_eur,
        "currency": "EUR",
        "due_date": due_date,
        "issue_date": issue_date,
        "contract_number": contract,
        "iban": iban,
        "contract_or_asset_description": desc or f"Договор {contract}" if contract else filename,
        "lease_type": lease_type,
        "raw_metadata": {
            "doc_num": doc_num,
            "doc_type": doc_type,
            "contract": contract,
            "description": desc,
            "lease_type": lease_type,
            "issue_date": str(issue_date) if issue_date else None,
            "due_date": str(due_date) if due_date else None,
            "iban": iban,
            "amount_eur": str(amount_eur) if amount_eur else None,
            "amount_bgn": str(amount_bgn) if amount_bgn else None,
            "pdf_filename": filename,
        },
    }


def scan_leasing_pdfs() -> list[dict]:
    """Scan the leasing-invoices directory and parse all PDF files."""
    pdf_dir = Path(PDF_DIR)
    if not pdf_dir.exists():
        logger.warning("scan_leasing_pdfs: directory %s does not exist", PDF_DIR)
        return []

    pdf_files = sorted(pdf_dir.glob("*.pdf")) + sorted(pdf_dir.glob("*.PDF"))
    logger.info("scan_leasing_pdfs: found %d PDF file(s) in %s", len(pdf_files), PDF_DIR)

    results: list[dict] = []
    for pdf_path in pdf_files:
        record = parse_leasing_pdf(str(pdf_path))
        if record:
            results.append(record)

    logger.info("scan_leasing_pdfs: parsed %d invoice(s) (skipped cover letters)", len(results))
    return results


async def upsert_leasing_invoice(session: AsyncSession, record: dict) -> Optional[Invoice]:
    source = "leasing_pdf"
    invoice_type = "leasing"
    external_id = record.get("external_id")
    result = await session.execute(
        select(Invoice).where(
            Invoice.invoice_type == invoice_type,
            Invoice.source == source,
            Invoice.external_id == external_id,
        )
    )
    existing = result.scalar_one_or_none()
    if existing:
        existing.amount = record.get("amount")
        existing.due_date = record.get("due_date")
        existing.contract_number = record.get("contract_number")
        existing.contract_or_asset_description = record.get("contract_or_asset_description")
        existing.lease_type = record.get("lease_type")
        existing.raw_metadata = record.get("raw_metadata")
        existing.updated_at = datetime.utcnow()
        await session.flush()
        logger.info("upsert_leasing_invoice: updated doc=%s", external_id)
        return existing

    inv = Invoice(
        id=uuid4(),
        invoice_type=invoice_type,
        source=source,
        external_id=external_id,
        amount=record.get("amount"),
        due_date=record.get("due_date"),
        contract_number=record.get("contract_number"),
        contract_or_asset_description=record.get("contract_or_asset_description"),
        lease_type=record.get("lease_type"),
        raw_metadata=record.get("raw_metadata"),
    )
    session.add(inv)
    await session.flush()
    logger.info("upsert_leasing_invoice: inserted doc=%s", external_id)
    return inv


async def fetch_and_persist_leasing_invoices(session: AsyncSession) -> int:
    """Scan the leasing PDF directory and upsert all invoices."""
    records = scan_leasing_pdfs()

    db_result = await session.execute(
        select(Invoice.external_id).where(
            Invoice.invoice_type == "leasing",
            Invoice.source == "leasing_pdf",
        )
    )
    already_in_db = {row[0] for row in db_result.all() if row[0]}
    logger.info("fetch_and_persist_leasing_invoices: %d already in DB", len(already_in_db))

    inserted = 0
    updated = 0
    for record in records:
        ext_id = record["external_id"]
        if ext_id in already_in_db:
            updated += 1
        else:
            inserted += 1
        await upsert_leasing_invoice(session, record)

    logger.info(
        "fetch_and_persist_leasing_invoices: %d new, %d updated, %d total from %d PDFs",
        inserted, updated, len(records), len(records),
    )
    return len(records)

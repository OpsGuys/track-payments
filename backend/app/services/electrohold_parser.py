"""Parse Electrohold electricity invoice PDFs."""
import io
import logging
import re
from datetime import datetime
from decimal import Decimal
from typing import Optional

import pdfplumber

logger = logging.getLogger(__name__)


def _refine_with_ollama(record: dict, full_text: str) -> None:
    """Optionally refine record using local Ollama; no-op if Ollama unavailable."""
    try:
        from app.services.ollama_parser import extract_electricity_invoice_ollama, merge_ollama_into_record
        ollama_result = extract_electricity_invoice_ollama(full_text)
        if ollama_result:
            merge_ollama_into_record(record, ollama_result)
    except Exception as e:
        logger.debug("electrohold_parser: Ollama refinement skipped: %s", e)


def _parse_date(s: Optional[str]) -> Optional[str]:
    """Return YYYY-MM-DD or None."""
    if not s:
        return None
    s = s.strip()
    for fmt in ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            dt = datetime.strptime(re.sub(r"\s+", " ", s)[:10], fmt)
            return dt.strftime("%Y-%m-%d")
        except (ValueError, TypeError):
            continue
    # Try to find DD.MM.YYYY pattern
    m = re.search(r"(\d{1,2})[./\-](\d{1,2})[./\-](\d{2,4})", s)
    if m:
        d, mo, y = m.groups()
        if len(y) == 2:
            y = "20" + y
        return f"{y}-{mo.zfill(2)}-{d.zfill(2)}"
    return None


def _parse_decimal(s: Optional[str]) -> Optional[Decimal]:
    if not s:
        return None
    s = re.sub(r"[^\d.,\-]", "", s.replace(" ", ""))
    s = s.replace(",", ".")
    if not s:
        return None
    try:
        return Decimal(s)
    except Exception:
        return None


def _parse_client_number(text: str) -> Optional[str]:
    # 12-digit client number (Electrohold)
    m = re.search(r"(?:клиент|client|номер|number|ЕИК|EIK|№)\s*[:\s]*(\d{12})", text, re.I)
    if m:
        return m.group(1)
    m = re.search(r"\b(\d{12})\b", text)
    if m:
        return m.group(1)
    return None


def parse_electrohold_pdf(pdf_bytes: bytes) -> list[dict]:
    """
    Extract electricity invoice fields from an Electrohold PDF.
    Returns a list of dicts (one per logical invoice if multiple pages/sections).
    Keys: client_name, address, client_number, total_amount, total_consumption_kwh, due_date, external_id, raw_metadata
    """
    results = []
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            full_text = ""
            tables_data = []
            for page in pdf.pages:
                full_text += (page.extract_text() or "") + "\n"
                for t in page.extract_tables() or []:
                    tables_data.append(t)

            record = {
                "client_name": None,
                "address": None,
                "client_number": None,
                "total_amount": None,
                "total_consumption_kwh": None,
                "due_date": None,
                "external_id": None,
                "raw_metadata": {"tables": tables_data, "text_snippet": full_text[:5000]},
            }

            # --- Invoice number: "№ 0474519862 / 28.02.2026" ---
            inv_match = re.search(r"№\s*(\d{10,})", full_text)
            if inv_match:
                record["external_id"] = inv_match.group(1).strip()
            else:
                inv_match = re.search(r"(?:фактур[аи]|invoice)\s*№?\s*[:\s]*([A-Z0-9\-]+)", full_text, re.I)
                if inv_match:
                    record["external_id"] = inv_match.group(1).strip()

            # --- Client number: 12-digit number after КЛИЕНТСКИ НОМЕР ---
            record["client_number"] = _parse_client_number(full_text)

            # --- Name: line starting with "Получател" ---
            name_match = re.search(r"Получател\s+(.+)", full_text)
            if name_match:
                record["client_name"] = name_match.group(1).strip()[:500]
            else:
                name_match = re.search(r"Име\s+([А-ЯЁA-Z][А-ЯЁA-Zа-яёa-z\s]+)", full_text)
                if name_match:
                    record["client_name"] = name_match.group(1).strip()[:500]

            # --- Address: "За обект" line (property address) ---
            obj_match = re.search(r"За обект\s+(.+)", full_text)
            if obj_match:
                record["address"] = obj_match.group(1).strip()[:1000]
            else:
                addr_after_recipient = re.search(
                    r"Получател\s+.+\n\s*Адрес\s+(.+)", full_text
                )
                if addr_after_recipient:
                    record["address"] = addr_after_recipient.group(1).strip()[:1000]

            # --- Due date: "Срок за плащане на фактурата от DD.MM.YYYY до DD.MM.YYYY"
            # The second date (after "до") is the actual payment deadline.
            due_match = re.search(
                r"Срок за плащане[^\n]*?до\s+(\d{1,2}[./]\d{1,2}[./]\d{4})",
                full_text,
            )
            if due_match:
                record["due_date"] = _parse_date(due_match.group(1))
            else:
                due_match = re.search(r"№\s*\d{10,}\s*/\s*(\d{1,2}\.\d{1,2}\.\d{4})", full_text)
                if due_match:
                    record["due_date"] = _parse_date(due_match.group(1))

            # --- Total consumption kWh: "Общо" followed by number in consumption section ---
            cons_section = re.search(
                r"Консумирана електрическа енергия.*?Общо\s+([\d\s]+)",
                full_text,
                re.S,
            )
            if cons_section:
                raw_kwh = cons_section.group(1).replace(" ", "").strip()
                record["total_consumption_kwh"] = _parse_decimal(raw_kwh)

            if record["total_consumption_kwh"] is None:
                general_total = re.search(r"Общо\s+([\d\s]+)\n", full_text)
                if general_total:
                    raw_kwh = general_total.group(1).replace(" ", "").strip()
                    record["total_consumption_kwh"] = _parse_decimal(raw_kwh)

            # --- Total amount (EUR): prefer the EUR amount ---
            # Pattern 1: "СУМА ЗА ПЛАЩАНЕ ... XX.XX €"
            amount_match = re.search(
                r"СУМА ЗА ПЛАЩАНЕ.*?([\d\s.,]+)\s*€",
                full_text,
            )
            if amount_match:
                record["total_amount"] = _parse_decimal(amount_match.group(1))
            # Pattern 2: "Обща стойност на сделката XX.XX €"
            if record["total_amount"] is None:
                amount_match = re.search(
                    r"Обща стойност на сделката\s+([\d\s.,]+)\s*€",
                    full_text,
                )
                if amount_match:
                    record["total_amount"] = _parse_decimal(amount_match.group(1))
            # Pattern 3: "Обща стойност на сделката XX.XX" (without €)
            if record["total_amount"] is None:
                amount_match = re.search(
                    r"Обща стойност на сделката\s+([\d\s.,]+)",
                    full_text,
                )
                if amount_match:
                    record["total_amount"] = _parse_decimal(amount_match.group(1))
            # Pattern 4: "XX.XX €" or "XX,XX €" near end of amount sections
            if record["total_amount"] is None:
                amount_match = re.search(
                    r"([\d]+[.,]\d{2})\s*€",
                    full_text,
                )
                if amount_match:
                    record["total_amount"] = _parse_decimal(amount_match.group(1))

            logger.info(
                "electrohold_parser: regex results — name=%s addr=%s client=%s amount=%s kwh=%s due=%s ext_id=%s",
                record["client_name"], record["address"], record["client_number"],
                record["total_amount"], record["total_consumption_kwh"],
                record["due_date"], record["external_id"],
            )

            _refine_with_ollama(record, full_text)

            if record["external_id"] or record["client_number"] or record["total_amount"]:
                results.append(record)
    except Exception as e:
        logger.exception("electrohold_parser: error parsing PDF: %s", e)
    if not results:
        results.append(
            {
                "client_name": None,
                "address": None,
                "client_number": None,
                "total_amount": None,
                "total_consumption_kwh": None,
                "due_date": None,
                "external_id": None,
                "raw_metadata": {"error": "no data extracted"},
            }
        )
    return results

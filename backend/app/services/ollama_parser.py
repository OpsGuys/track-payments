"""
Use a local Ollama model to extract structured fields from invoice text.
Improves accuracy over regex alone, especially for varied layouts and languages.
"""
import json
import logging
import re
from typing import Any, Optional

from app.config import settings

logger = logging.getLogger(__name__)

# Max characters to send to the model (avoid token limits on small models)
OLLAMA_TEXT_LIMIT = 12_000

EXTRACTION_PROMPT = """Извличане на данни от българска фактура за електричество на Електрохолд.

ВАЖНО — правила за извличане:
- "client_name": Името на клиента (получателя). Намери реда "Получател" и вземи текста СЛЕД него. НЕ включвай думата "Име" или "Получател" в името.
- "address": Адресът на обекта. Намери реда "За обект" и вземи текста СЛЕД него.
- "client_number": Клиентският номер (12 цифри). Намери "КЛИЕНТСКИ НОМЕР" и вземи числото.
- "total_amount": Сумата за плащане в евро. Намери "СУМА ЗА ПЛАЩАНЕ" и вземи числото преди "€", или намери "Обща стойност на сделката" и вземи числото.
- "total_consumption_kwh": Общата консумация в kWh. Намери "Общо" в секцията "Консумирана електрическа енергия" и вземи числото (може да съдържа интервали, напр. "1 277" = 1277).
- "due_date": Срокът за плащане. Намери "Срок за плащане на фактурата" и вземи датата. Конвертирай в YYYY-MM-DD формат. НЕ използвай датата от заглавието на фактурата.
- "invoice_number": Номерът на фактурата (10 цифри след "№").

Върни САМО валиден JSON обект без друг текст:
{{
  "client_name": "string or null",
  "address": "string or null",
  "client_number": "string or null",
  "total_amount": number or null,
  "total_consumption_kwh": number or null,
  "due_date": "YYYY-MM-DD or null",
  "invoice_number": "string or null"
}}

Текст на фактурата:
---
{text}
---
JSON:"""


def _parse_ollama_json(response: str) -> Optional[dict[str, Any]]:
    """Extract JSON object from model response (may be wrapped in markdown)."""
    if not response or not response.strip():
        return None
    text = response.strip()
    # Remove markdown code block if present
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if m:
        text = m.group(1).strip()
    # Find first { ... } or whole string
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    end = -1
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    if end == -1:
        return None
    try:
        return json.loads(text[start:end])
    except json.JSONDecodeError as e:
        logger.warning("ollama_parser: failed to parse JSON from response: %s", e)
        return None


def extract_electricity_invoice_ollama(text: str) -> Optional[dict[str, Any]]:
    """
    Call local Ollama to extract electricity invoice fields from plain text.
    Returns a dict with keys: client_name, address, client_number, total_amount,
    total_consumption_kwh, due_date, invoice_number (or external_id).
    Returns None if Ollama is disabled, unavailable, or parsing fails.
    """
    if not settings.ollama_enabled or not settings.ollama_base_url or not text:
        return None
    text = text.strip()
    if len(text) > OLLAMA_TEXT_LIMIT:
        text = text[:OLLAMA_TEXT_LIMIT] + "\n...[truncated]"
    try:
        try:
            from ollama import Client
        except ImportError:
            logger.debug("ollama_parser: ollama package not installed")
            return None

        client = Client(host=settings.ollama_base_url)
        prompt = EXTRACTION_PROMPT.format(text=text)
        logger.info("ollama_parser: calling model=%s", settings.ollama_model)
        response = client.generate(
            model=settings.ollama_model,
            prompt=prompt,
            options={
                "temperature": 0.1,
                "top_k": 25,
                "top_p": 1,
                "repeat_penalty": 1.1,
                "num_predict": 2048,
            },
        )
        out = response.get("response") or ""
        parsed = _parse_ollama_json(out)
        if parsed:
            logger.info("ollama_parser: extracted keys=%s", list(parsed.keys()))
        return parsed
    except Exception as e:
        logger.warning("ollama_parser: Ollama call failed: %s", e, exc_info=True)
        return None


REGEX_PRIORITY_FIELDS = {"client_name", "address", "external_id"}


def _sanitize_decimal(val: Any) -> Optional[float]:
    """Convert a value from Ollama into a clean float, stripping units/currency."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val) if val != 0 else None
    s = str(val).strip()
    s = re.sub(r"[^\d.,\-]", "", s)
    s = s.replace(",", ".")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _sanitize_date(val: Any) -> Optional[str]:
    """Convert a value from Ollama into a clean YYYY-MM-DD string."""
    if val is None:
        return None
    s = str(val).strip()
    if s in ("YYYY-MM-DD", "null", "None", ""):
        return None
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        y, mo, d = m.groups()
        if 2000 <= int(y) <= 2099:
            return f"{y}-{mo.zfill(2)}-{d.zfill(2)}"
    m = re.search(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", s)
    if m:
        d, mo, y = m.groups()
        if 2000 <= int(y) <= 2099:
            return f"{y}-{mo.zfill(2)}-{d.zfill(2)}"
    return None


def merge_ollama_into_record(record: dict[str, Any], ollama_result: Optional[dict[str, Any]]) -> None:
    """
    Merge Ollama extraction result into the existing record (in place).
    For client_name, address, and external_id the regex result takes priority
    (Ollama only fills in when regex got nothing). For numeric fields and dates
    Ollama can override if it provides a value and the existing one is missing.
    """
    if not ollama_result:
        return
    mapping = [
        ("client_name", "client_name"),
        ("address", "address"),
        ("client_number", "client_number"),
        ("total_amount", "total_amount"),
        ("total_consumption_kwh", "total_consumption_kwh"),
        ("due_date", "due_date"),
        ("invoice_number", "external_id"),
    ]
    for src_key, dst_key in mapping:
        val = ollama_result.get(src_key)
        if val is None:
            continue
        if isinstance(val, str) and not val.strip():
            continue

        # Sanitize numeric fields
        if dst_key in ("total_amount", "total_consumption_kwh"):
            val = _sanitize_decimal(val)
            if val is None or val == 0:
                continue

        # Sanitize date
        if dst_key == "due_date":
            val = _sanitize_date(val)
            if val is None:
                continue

        existing = record.get(dst_key)
        has_existing = existing is not None and (not isinstance(existing, str) or existing.strip())

        if dst_key in REGEX_PRIORITY_FIELDS and has_existing:
            logger.debug("ollama_parser: keeping regex value for %s=%s (ollama=%s)", dst_key, existing, val)
            continue

        if dst_key == "external_id":
            val = str(val).strip() if val else None
            if not val:
                continue

        record[dst_key] = val
        logger.debug("ollama_parser: set %s=%s", dst_key, val)

    logger.debug("ollama_parser: merged into record")
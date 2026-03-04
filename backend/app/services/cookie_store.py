"""Simple persistent store for e-Leasing session cookies."""
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

COOKIE_FILE = os.environ.get("COOKIE_STORE_PATH", "/tmp/eleasing_cookies.json")


def _load() -> dict:
    try:
        data = Path(COOKIE_FILE).read_text()
        return json.loads(data)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save(data: dict) -> None:
    p = Path(COOKIE_FILE)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data))


def get_eleasing_cookies() -> Optional[dict]:
    """Return stored cookies or None if not set."""
    data = _load()
    aspxauth = data.get("aspxauth")
    session_id = data.get("session_id")
    if aspxauth:
        return {"aspxauth": aspxauth, "session_id": session_id or ""}
    return None


def set_eleasing_cookies(aspxauth: str, session_id: str) -> None:
    """Store e-Leasing auth cookies."""
    data = _load()
    data["aspxauth"] = aspxauth
    data["session_id"] = session_id
    data["updated_at"] = datetime.utcnow().isoformat()
    _save(data)
    logger.info("cookie_store: saved e-Leasing cookies (updated_at=%s)", data["updated_at"])


def clear_eleasing_cookies() -> None:
    """Remove stored cookies."""
    _save({})
    logger.info("cookie_store: cleared e-Leasing cookies")


def get_cookie_status() -> dict:
    """Return status info about stored cookies."""
    data = _load()
    has_cookies = bool(data.get("aspxauth"))
    return {
        "has_cookies": has_cookies,
        "updated_at": data.get("updated_at"),
    }

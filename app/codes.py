"""Activation codes: what Mo hands a customer after the transfer lands.

The list is a file on the host (a Render secret file), one code per line as CODE,PAGES.
A code is single use in the log below, which is best effort: the free plan has no disk,
so the log is lost on restart while the credit itself lives in the customer's signed cookie.
"""

import re
from datetime import datetime, timezone
from pathlib import Path

from . import config, store

SCHEMA = """
CREATE TABLE IF NOT EXISTS redemptions (
    code TEXT PRIMARY KEY,
    pages INTEGER NOT NULL,
    device TEXT,
    used_at TEXT NOT NULL
)
"""


def _normalise(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (code or "").upper())


def load() -> dict[str, int]:
    """code -> pages, from the secret file and from the CODES variable."""
    raw = ""
    path = Path(config.CODES_FILE)
    if config.CODES_FILE and path.is_file():
        raw += path.read_text(encoding="utf-8") + "\n"
    raw += config.CODES.replace(";", "\n")
    table: dict[str, int] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in re.split(r"[,;\t ]+", line) if part.strip()]
        code = _normalise(parts[0])
        if not code:
            continue
        pages = 10
        for part in parts[1:]:
            if part.isdigit():
                pages = int(part)
                break
        table[code] = pages
    return table


def init() -> None:
    with store.connect() as connection:
        connection.execute(SCHEMA)
        connection.commit()


def used(code: str) -> bool:
    try:
        with store.connect() as connection:
            row = connection.execute("SELECT 1 FROM redemptions WHERE code = ?", (_normalise(code),)).fetchone()
        return row is not None
    except Exception:  # noqa: BLE001 - the log is a convenience, never a wall
        return False


def mark(code: str, pages: int, device: str = "") -> None:
    try:
        with store.connect() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO redemptions (code, pages, device, used_at) VALUES (?, ?, ?, ?)",
                (_normalise(code), pages, device, datetime.now(timezone.utc).isoformat(timespec="seconds")),
            )
            connection.commit()
    except Exception:  # noqa: BLE001
        pass


def redeem(code: str, device: str = "") -> tuple[int | None, str]:
    """(pages, reason). pages is None when the code is not good."""
    key = _normalise(code)
    if len(key) < 6:
        return None, "الكود قصير. اكتبه زي ما وصلك بالظبط."
    table = load()
    if key not in table:
        return None, "الكود مش موجود. اتأكد منه أو كلّمنا على واتساب."
    if used(key):
        return None, "الكود ده اتستخدم قبل كده."
    pages = table[key]
    mark(key, pages, device)
    return pages, "تم"

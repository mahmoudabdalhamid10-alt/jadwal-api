"""How many invoices a device has left.

The state lives in a signed cookie, not in a database: the free plan has no disk, so a
file would be wiped on every restart and on every cold start. A cookie cannot be forged
because it is signed with COOKIE_SECRET.
"""

import base64
import hashlib
import hmac
import json
import secrets

from . import config

COOKIE = "jadwal"
VERSION = 1


def _secret() -> bytes:
    return config.COOKIE_SECRET.encode("utf-8")


def _sign(raw: bytes) -> str:
    return hmac.new(_secret(), raw, hashlib.sha256).hexdigest()[:32]


def encode(state: dict) -> str:
    raw = json.dumps(state, separators=(",", ":"), sort_keys=True).encode("utf-8")
    body = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"{body}.{_sign(raw)}"


def decode(value: str | None) -> dict | None:
    if not value or "." not in value:
        return None
    body, _, signature = value.rpartition(".")
    try:
        raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    except Exception:  # noqa: BLE001 - a broken cookie is just a new visitor
        return None
    if not hmac.compare_digest(_sign(raw), signature):
        return None
    try:
        state = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(state, dict) or state.get("v") != VERSION:
        return None
    return {
        "v": VERSION,
        "d": str(state.get("d") or secrets.token_hex(6)),
        "f": max(0, int(state.get("f") or 0)),
        "p": max(0, int(state.get("p") or 0)),
    }


def blank() -> dict:
    return {"v": VERSION, "d": secrets.token_hex(6), "f": 0, "p": 0}


def snapshot(state: dict) -> dict:
    return {
        "free_left": max(0, config.FREE_LIMIT - state["f"]),
        "free_total": config.FREE_LIMIT,
        "paid_left": state["p"],
        "device": state["d"],
    }


def can_use(state: dict) -> bool:
    return state["f"] < config.FREE_LIMIT or state["p"] > 0


def consume(state: dict) -> dict:
    """One invoice was read. Take it from the free ones first, then from the paid credit."""
    if state["f"] < config.FREE_LIMIT:
        state["f"] += 1
    elif state["p"] > 0:
        state["p"] -= 1
    return state


def grant(state: dict, pages: int) -> dict:
    state["p"] += max(0, int(pages))
    return state

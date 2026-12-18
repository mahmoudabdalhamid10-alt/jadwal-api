"""Every setting in one place, all of it from the environment."""

import os


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


# reading
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash").strip()
GEMINI_TIMEOUT = _int("GEMINI_TIMEOUT", 30)
# A wall-clock ceiling per step, because a socket timeout does not cover a call that answers
# nothing at all. Past this the reading moves on instead of keeping the person waiting.
GEMINI_DEADLINE = _int("GEMINI_DEADLINE", 20)
OCR_DEADLINE = _int("OCR_DEADLINE", 45)
# only changed when a test points the reader at a stub
GEMINI_BASE = os.getenv("GEMINI_BASE", "https://generativelanguage.googleapis.com/v1beta").rstrip("/")

# the offer
FREE_LIMIT = _int("FREE_LIMIT", 5)
PRICE_PER_PAGE = os.getenv("PRICE_PER_PAGE", "10")
BULK_PAGES = _int("BULK_PAGES", 100)
BULK_PRICE = os.getenv("BULK_PRICE", "800")

# how the money arrives, both manual
VODAFONE_NUMBER = os.getenv("VODAFONE_NUMBER", "01032479651")
INSTAPAY_NUMBER = os.getenv("INSTAPAY_NUMBER", VODAFONE_NUMBER)
WHATSAPP_NUMBER = os.getenv("WHATSAPP_NUMBER", "201032479651")

# state
COOKIE_SECRET = os.getenv("COOKIE_SECRET", "jadwal-dev-secret-change-me")
COOKIE_MAX_AGE = _int("COOKIE_MAX_AGE", 60 * 60 * 24 * 365)
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "1").lower() not in {"0", "false", "no"}

# activation codes: one per line as CODE,PAGES, plus a comma list in CODES
CODES_FILE = os.getenv("CODES_FILE", "/etc/secrets/codes.txt")
CODES = os.getenv("CODES", "")

# limits
MAX_UPLOAD_BYTES = _int("MAX_UPLOAD_BYTES", 12 * 1024 * 1024)
RATE_PER_IP_HOUR = _int("RATE_PER_IP_HOUR", 40)

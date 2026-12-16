"""Settings every test runs with, set before the app is imported anywhere."""

import os
from pathlib import Path

os.environ["COOKIE_SECRET"] = "test-secret"
os.environ["COOKIE_SECURE"] = "0"
os.environ["FREE_LIMIT"] = "5"
os.environ["CODES"] = "JDW-TEST-ABCD,5"
os.environ["RATE_PER_IP_HOUR"] = "1000"
os.environ["DB_PATH"] = "/tmp/jadwal-test.db"
os.environ.pop("GEMINI_API_KEY", None)

# a fresh file per run, so a code used by the last run is usable again here
Path(os.environ["DB_PATH"]).unlink(missing_ok=True)

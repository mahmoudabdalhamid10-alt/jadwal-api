"""Where the saved invoices live. One SQLite file, no ORM."""

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .models import Invoice, LineItem, SavedInvoice

# the host points DB_PATH at its disk, so the file outlives a restart
DB_PATH = Path(os.getenv("DB_PATH", "data/jadwal.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    vendor TEXT,
    invoice_number TEXT,
    date TEXT,
    currency TEXT,
    subtotal REAL,
    tax REAL,
    total REAL,
    line_items TEXT NOT NULL DEFAULT '[]',
    ocr_text TEXT
)
"""


def connect() -> sqlite3.Connection:
    """A connection per call: the endpoints run in a thread pool and never share one."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init() -> None:
    """Make the file and the table if they are not there yet. Runs on startup."""
    with connect() as connection:
        connection.executescript(SCHEMA)
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(invoices)")}
        if "invoice_number" not in columns:
            # a file written by the version before this one
            connection.execute("ALTER TABLE invoices ADD COLUMN invoice_number TEXT")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _saved(row: sqlite3.Row) -> SavedInvoice:
    invoice = SavedInvoice(
        id=row["id"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        vendor=row["vendor"],
        invoice_number=row["invoice_number"] if "invoice_number" in row.keys() else None,
        date=row["date"],
        currency=row["currency"],
        subtotal=row["subtotal"],
        tax=row["tax"],
        total=row["total"],
        line_items=[LineItem(**item) for item in json.loads(row["line_items"])],
        ocr_text=row["ocr_text"],
    )
    return invoice.mark_unread()


def save(invoice: Invoice) -> SavedInvoice:
    """Keep the reading as it came out of the parser and return it with its id."""
    stamp = _now()
    items = json.dumps([item.model_dump() for item in invoice.line_items])
    with connect() as connection:
        cursor = connection.execute(
            "INSERT INTO invoices"
            " (created_at, updated_at, vendor, invoice_number, date, currency, subtotal, tax, total, line_items, ocr_text)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                stamp,
                stamp,
                invoice.vendor,
                invoice.invoice_number,
                invoice.date,
                invoice.currency,
                invoice.subtotal,
                invoice.tax,
                invoice.total,
                items,
                invoice.ocr_text,
            ),
        )
        new_id = cursor.lastrowid
    return get(new_id)


def get(invoice_id: int) -> SavedInvoice | None:
    with connect() as connection:
        row = connection.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
    return _saved(row) if row else None


def list_all() -> list[SavedInvoice]:
    """Newest first."""
    with connect() as connection:
        rows = connection.execute("SELECT * FROM invoices ORDER BY id DESC").fetchall()
    return [_saved(row) for row in rows]


def update(invoice_id: int, changes: dict) -> SavedInvoice | None:
    """Write only the fields that were sent. The OCR text is never written here."""
    if not changes:
        return get(invoice_id)
    columns = ", ".join(f"{name} = ?" for name in changes)
    values = [
        json.dumps(changes["line_items"]) if name == "line_items" else value
        for name, value in changes.items()
    ]
    with connect() as connection:
        cursor = connection.execute(
            f"UPDATE invoices SET {columns}, updated_at = ? WHERE id = ?",
            (*values, _now(), invoice_id),
        )
        if cursor.rowcount == 0:
            return None
    return get(invoice_id)


def delete(invoice_id: int) -> bool:
    """True when a row was there to remove."""
    with connect() as connection:
        cursor = connection.execute("DELETE FROM invoices WHERE id = ?", (invoice_id,))
        return cursor.rowcount > 0

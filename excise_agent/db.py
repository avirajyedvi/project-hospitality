"""SQLite schema and connection helpers.

Quantities are stored as recorded (cases + loose bottles). The ledger converts
to a single bottle count using the product's bottles_per_case. Stock is derived
from receipts/sales — there is no mutable stock column to drift out of sync.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    brand TEXT NOT NULL,
    sku_label TEXT NOT NULL,
    bottles_per_case INTEGER NOT NULL,
    category TEXT NOT NULL DEFAULT 'IMFL',
    UNIQUE (brand, sku_label)
);

CREATE TABLE IF NOT EXISTS licenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    number TEXT NOT NULL,
    holder TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    valid_to TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS receipts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    txn_date TEXT NOT NULL,
    permit_no TEXT NOT NULL DEFAULT '',
    supplier_name TEXT NOT NULL DEFAULT '',
    product_id INTEGER NOT NULL REFERENCES products(id),
    cases INTEGER NOT NULL DEFAULT 0,
    bottles INTEGER NOT NULL DEFAULT 0,
    invoice_no TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    txn_date TEXT NOT NULL,
    transit_pass_no TEXT NOT NULL DEFAULT '',
    retailer_name TEXT NOT NULL DEFAULT '',
    retailer_license_no TEXT NOT NULL DEFAULT '',
    product_id INTEGER NOT NULL REFERENCES products(id),
    cases INTEGER NOT NULL DEFAULT 0,
    bottles INTEGER NOT NULL DEFAULT 0,
    invoice_no TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS physical_counts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    count_date TEXT NOT NULL,
    product_id INTEGER NOT NULL REFERENCES products(id),
    bottles INTEGER NOT NULL,
    note TEXT NOT NULL DEFAULT ''
);

-- Append-only audit trail. Never UPDATE or DELETE rows here.
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL DEFAULT (datetime('now')),
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id INTEGER,
    before TEXT,
    after TEXT
);
"""


def get_conn(db_path: Path | str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path or DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: Path | str | None = None) -> None:
    conn = get_conn(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def reset_db(db_path: Path | str | None = None) -> None:
    """Drop the file and recreate the schema (used by seed.py and tests)."""
    path = Path(db_path or DB_PATH)
    if path.exists():
        path.unlink()
    init_db(path)

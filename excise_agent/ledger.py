"""Deterministic stock ledger and audit trail — the source of truth.

NO LLM CODE HERE. Every quantity computation lives in this module so the
statutory registers are reproducible and auditable. The agents call these
functions; they never do the arithmetic themselves.

Convention: all internal stock math is in *bottles*. A receipt/sale recorded
as `cases` + loose `bottles` is converted using the product's bottles_per_case.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from typing import Any, Optional

from . import db
from .models import Product, Receipt, Sale, StockRow


class LedgerError(ValueError):
    """Raised when a posting would violate an invariant (e.g. negative stock)."""


# --- audit trail -----------------------------------------------------------
def write_audit(
    conn: sqlite3.Connection,
    actor: str,
    action: str,
    entity: str,
    entity_id: Optional[int],
    before: Any = None,
    after: Any = None,
) -> None:
    conn.execute(
        "INSERT INTO audit_log (actor, action, entity, entity_id, before, after) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            actor,
            action,
            entity,
            entity_id,
            json.dumps(before, default=str) if before is not None else None,
            json.dumps(after, default=str) if after is not None else None,
        ),
    )


# --- helpers ---------------------------------------------------------------
def to_bottles(cases: int, bottles: int, bottles_per_case: int) -> int:
    if cases < 0 or bottles < 0:
        raise LedgerError("cases and bottles must be non-negative")
    return cases * bottles_per_case + bottles


def get_product(conn: sqlite3.Connection, product_id: int) -> Product:
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if row is None:
        raise LedgerError(f"unknown product_id {product_id}")
    return Product(**dict(row))


def find_product(conn: sqlite3.Connection, brand: str, sku_label: str) -> Optional[Product]:
    """Case-insensitive, whitespace-normalised lookup by brand + sku."""
    norm = lambda s: " ".join(s.lower().split())
    for row in conn.execute("SELECT * FROM products"):
        p = Product(**dict(row))
        if norm(p.brand) == norm(brand) and norm(p.sku_label) == norm(sku_label):
            return p
    return None


def closing_bottles(conn: sqlite3.Connection, product_id: int, as_of: Optional[date] = None) -> int:
    """Book stock for a product up to and including `as_of` (default: all time)."""
    p = get_product(conn, product_id)
    clause = "AND txn_date <= ?" if as_of else ""
    args: tuple = (product_id, as_of.isoformat()) if as_of else (product_id,)

    received = _sum_bottles(conn, "receipts", clause, args, p.bottles_per_case)
    sold = _sum_bottles(conn, "sales", clause, args, p.bottles_per_case)
    return received - sold


def _sum_bottles(conn, table, clause, args, bpc) -> int:
    total = 0
    for r in conn.execute(
        f"SELECT cases, bottles FROM {table} WHERE product_id = ? {clause}", args
    ):
        total += to_bottles(r["cases"], r["bottles"], bpc)
    return total


# --- postings --------------------------------------------------------------
def post_receipt(conn: sqlite3.Connection, receipt: Receipt, actor: str = "system") -> int:
    p = get_product(conn, receipt.product_id)
    to_bottles(receipt.cases, receipt.bottles, p.bottles_per_case)  # validates non-negative
    cur = conn.execute(
        "INSERT INTO receipts (txn_date, permit_no, supplier_name, product_id, cases, "
        "bottles, invoice_no) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            receipt.txn_date.isoformat(),
            receipt.permit_no,
            receipt.supplier_name,
            receipt.product_id,
            receipt.cases,
            receipt.bottles,
            receipt.invoice_no,
        ),
    )
    rid = int(cur.lastrowid)
    write_audit(conn, actor, "post_receipt", "receipts", rid, after=receipt.model_dump())
    conn.commit()
    return rid


def post_sale(conn: sqlite3.Connection, sale: Sale, actor: str = "system") -> int:
    p = get_product(conn, sale.product_id)
    qty = to_bottles(sale.cases, sale.bottles, p.bottles_per_case)

    available = closing_bottles(conn, sale.product_id)
    if qty > available:
        raise LedgerError(
            f"sale of {qty} bottles exceeds available stock {available} "
            f"for {p.brand} {p.sku_label}"
        )

    cur = conn.execute(
        "INSERT INTO sales (txn_date, transit_pass_no, retailer_name, retailer_license_no, "
        "product_id, cases, bottles, invoice_no) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            sale.txn_date.isoformat(),
            sale.transit_pass_no,
            sale.retailer_name,
            sale.retailer_license_no,
            sale.product_id,
            sale.cases,
            sale.bottles,
            sale.invoice_no,
        ),
    )
    sid = int(cur.lastrowid)
    write_audit(conn, actor, "post_sale", "sales", sid, after=sale.model_dump())
    conn.commit()
    return sid


# --- stock account ---------------------------------------------------------
def brand_stock_account(
    conn: sqlite3.Connection, start: date, end: date
) -> list[StockRow]:
    """Brand-wise daily stock account over [start, end] inclusive."""
    rows: list[StockRow] = []
    for prow in conn.execute("SELECT * FROM products ORDER BY brand, sku_label"):
        p = Product(**dict(prow))
        bpc = p.bottles_per_case

        opening = closing_bottles(conn, p.id, as_of=_day_before(start))
        received = _period_bottles(conn, "receipts", p.id, start, end, bpc)
        sold = _period_bottles(conn, "sales", p.id, start, end, bpc)
        rows.append(
            StockRow(
                product_id=p.id,
                brand=p.brand,
                sku_label=p.sku_label,
                bottles_per_case=bpc,
                opening_bottles=opening,
                received_bottles=received,
                sold_bottles=sold,
                closing_bottles=opening + received - sold,
            )
        )
    return rows


def _period_bottles(conn, table, product_id, start, end, bpc) -> int:
    total = 0
    for r in conn.execute(
        f"SELECT cases, bottles FROM {table} WHERE product_id = ? "
        "AND txn_date >= ? AND txn_date <= ?",
        (product_id, start.isoformat(), end.isoformat()),
    ):
        total += to_bottles(r["cases"], r["bottles"], bpc)
    return total


def _day_before(d: date):
    from datetime import timedelta

    return d - timedelta(days=1)

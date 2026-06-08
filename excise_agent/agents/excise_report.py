"""Excise-format report generator.

Renders the statutory registers for a period from the EDITABLE templates in
config.py. All rows come from the deterministic ledger / DB; the LLM only
writes an optional plain-language cover note. Column sets are template-driven
so they can be matched to the exact Goa Excise formats without code changes.
"""

from __future__ import annotations

import sqlite3
from datetime import date

from .. import ledger
from ..config import (
    BRAND_STOCK_ACCOUNT_TEMPLATE,
    LICENSEE,
    RECEIPT_REGISTER_TEMPLATE,
    SALES_REGISTER_TEMPLATE,
)
from .base import narrate


def _receipt_rows(conn: sqlite3.Connection, start: date, end: date) -> list[dict]:
    sql = (
        "SELECT r.txn_date, r.permit_no, r.supplier_name, p.brand, p.sku_label, "
        "r.cases, r.bottles, r.invoice_no "
        "FROM receipts r JOIN products p ON p.id = r.product_id "
        "WHERE r.txn_date >= ? AND r.txn_date <= ? "
        "ORDER BY r.txn_date, p.brand"
    )
    rows = []
    for r in conn.execute(sql, (start.isoformat(), end.isoformat())):
        rows.append(
            {
                "date": r["txn_date"],
                "permit_no": r["permit_no"],
                "supplier_name": r["supplier_name"],
                "brand": r["brand"],
                "sku_label": r["sku_label"],
                "cases": r["cases"],
                "bottles": r["bottles"],
                "invoice_no": r["invoice_no"],
            }
        )
    return rows


def _sales_rows(conn: sqlite3.Connection, start: date, end: date) -> list[dict]:
    sql = (
        "SELECT s.txn_date, s.transit_pass_no, s.retailer_name, s.retailer_license_no, "
        "p.brand, p.sku_label, s.cases, s.bottles, s.invoice_no "
        "FROM sales s JOIN products p ON p.id = s.product_id "
        "WHERE s.txn_date >= ? AND s.txn_date <= ? "
        "ORDER BY s.txn_date, p.brand"
    )
    rows = []
    for r in conn.execute(sql, (start.isoformat(), end.isoformat())):
        rows.append(
            {
                "date": r["txn_date"],
                "transit_pass_no": r["transit_pass_no"],
                "retailer_name": r["retailer_name"],
                "retailer_license_no": r["retailer_license_no"],
                "brand": r["brand"],
                "sku_label": r["sku_label"],
                "cases": r["cases"],
                "bottles": r["bottles"],
                "invoice_no": r["invoice_no"],
            }
        )
    return rows


def _stock_rows(conn: sqlite3.Connection, start: date, end: date) -> list[dict]:
    return [r.model_dump() for r in ledger.brand_stock_account(conn, start, end)]


def _section(template: dict, rows: list[dict]) -> dict:
    return {
        "title": template["title"],
        "columns": [{"key": k, "label": lbl} for k, lbl in template["columns"]],
        "rows": rows,
    }


def generate_report(
    conn: sqlite3.Connection, start: date, end: date, *, cover_note: bool = False
) -> dict:
    """Build the full statutory report for [start, end] inclusive."""
    receipts = _section(RECEIPT_REGISTER_TEMPLATE, _receipt_rows(conn, start, end))
    sales = _section(SALES_REGISTER_TEMPLATE, _sales_rows(conn, start, end))
    stock = _section(BRAND_STOCK_ACCOUNT_TEMPLATE, _stock_rows(conn, start, end))

    report = {
        "licensee": LICENSEE,
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "sections": [receipts, sales, stock],
    }

    if cover_note:
        report["cover_note"] = narrate(
            system=(
                "You write a one-paragraph cover note for a liquor wholesaler's "
                "statutory excise return. State the period, total receipts and "
                "dispatches at a high level, and that the brand-wise stock account "
                "is enclosed. Formal, factual."
            ),
            user=(
                f"Licensee: {LICENSEE['name']} ({LICENSEE['license_no']}). "
                f"Period {start} to {end}. "
                f"{len(receipts['rows'])} receipt line(s), {len(sales['rows'])} sale line(s)."
            ),
            effort="medium",
            max_tokens=500,
        )
    return report

"""Deterministic ledger tests — no API calls."""

from __future__ import annotations

from datetime import date

import pytest

from excise_agent import db, ledger
from excise_agent.models import Receipt, Sale


@pytest.fixture()
def conn(tmp_path):
    path = tmp_path / "test.db"
    db.init_db(path)
    c = db.get_conn(path)
    c.execute(
        "INSERT INTO products (brand, sku_label, bottles_per_case, category) "
        "VALUES (?, ?, ?, ?)",
        ("Kings Lager", "650ml", 12, "Beer"),
    )
    c.commit()
    yield c
    c.close()


def _pid(conn):
    return conn.execute("SELECT id FROM products LIMIT 1").fetchone()["id"]


def test_to_bottles_converts_cases():
    assert ledger.to_bottles(2, 3, 12) == 27


def test_to_bottles_rejects_negative():
    with pytest.raises(ledger.LedgerError):
        ledger.to_bottles(-1, 0, 12)


def test_receipt_then_sale_closing_balance(conn):
    pid = _pid(conn)
    ledger.post_receipt(
        conn, Receipt(txn_date=date(2026, 6, 1), permit_no="P1", supplier_name="UB",
                      product_id=pid, cases=10)  # 120 bottles
    )
    ledger.post_sale(
        conn, Sale(txn_date=date(2026, 6, 2), transit_pass_no="T1", retailer_name="Shop A",
                   retailer_license_no="R-1", product_id=pid, cases=3, bottles=4)  # 40 bottles
    )
    assert ledger.closing_bottles(conn, pid) == 80


def test_sale_exceeding_stock_is_rejected(conn):
    pid = _pid(conn)
    ledger.post_receipt(
        conn, Receipt(txn_date=date(2026, 6, 1), permit_no="P1", supplier_name="UB",
                      product_id=pid, cases=1)  # 12 bottles
    )
    with pytest.raises(ledger.LedgerError):
        ledger.post_sale(
            conn, Sale(txn_date=date(2026, 6, 2), transit_pass_no="T1", retailer_name="Shop A",
                       retailer_license_no="R-1", product_id=pid, cases=2)  # 24 bottles
        )


def test_brand_stock_account_opening_received_sold_closing(conn):
    pid = _pid(conn)
    # Stock from before the reporting window contributes to opening.
    ledger.post_receipt(
        conn, Receipt(txn_date=date(2026, 5, 30), permit_no="P0", supplier_name="UB",
                      product_id=pid, cases=5)  # 60 bottles opening
    )
    ledger.post_receipt(
        conn, Receipt(txn_date=date(2026, 6, 1), permit_no="P1", supplier_name="UB",
                      product_id=pid, cases=10)  # 120 received in window
    )
    ledger.post_sale(
        conn, Sale(txn_date=date(2026, 6, 2), transit_pass_no="T1", retailer_name="Shop A",
                   retailer_license_no="R-1", product_id=pid, cases=4)  # 48 sold in window
    )
    rows = ledger.brand_stock_account(conn, date(2026, 6, 1), date(2026, 6, 30))
    assert len(rows) == 1
    r = rows[0]
    assert (r.opening_bottles, r.received_bottles, r.sold_bottles, r.closing_bottles) == (
        60, 120, 48, 132,
    )


def test_audit_log_records_postings(conn):
    pid = _pid(conn)
    ledger.post_receipt(
        conn, Receipt(txn_date=date(2026, 6, 1), permit_no="P1", supplier_name="UB",
                      product_id=pid, cases=1)
    )
    n = conn.execute(
        "SELECT COUNT(*) AS n FROM audit_log WHERE action = 'post_receipt'"
    ).fetchone()["n"]
    assert n == 1

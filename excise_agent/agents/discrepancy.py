"""Discrepancy flagger.

Runs deterministic statutory/stock checks, then (optionally) uses the LLM to
explain and prioritise the findings for the operator. The checks themselves are
code so they are reproducible and auditable; the LLM never decides whether a
discrepancy exists.
"""

from __future__ import annotations

import sqlite3
from datetime import date

from .. import ledger
from ..models import Discrepancy, Severity
from .base import narrate


def run_checks(conn: sqlite3.Connection) -> list[Discrepancy]:
    out: list[Discrepancy] = []
    out += _negative_or_oversold(conn)
    out += _missing_statutory_fields(conn)
    out += _book_vs_physical(conn)
    out += _expiring_licenses(conn)
    return out


def _negative_or_oversold(conn: sqlite3.Connection) -> list[Discrepancy]:
    found: list[Discrepancy] = []
    for prow in conn.execute("SELECT * FROM products"):
        bal = ledger.closing_bottles(conn, prow["id"])
        if bal < 0:
            found.append(
                Discrepancy(
                    severity=Severity.high,
                    kind="negative_stock",
                    message=f"Book stock is negative ({bal} btl) — sales exceed receipts.",
                    ref=f"{prow['brand']} {prow['sku_label']}",
                )
            )
    return found


def _missing_statutory_fields(conn: sqlite3.Connection) -> list[Discrepancy]:
    found: list[Discrepancy] = []
    for r in conn.execute("SELECT id, permit_no, txn_date FROM receipts WHERE TRIM(permit_no) = ''"):
        found.append(
            Discrepancy(
                severity=Severity.high,
                kind="missing_permit",
                message=f"Receipt dated {r['txn_date']} has no import/transport permit number.",
                ref=f"Receipt #{r['id']}",
            )
        )
    for s in conn.execute(
        "SELECT id, retailer_license_no, transit_pass_no, txn_date FROM sales"
    ):
        if not (s["retailer_license_no"] or "").strip():
            found.append(
                Discrepancy(
                    severity=Severity.high,
                    kind="missing_retailer_license",
                    message=f"Sale dated {s['txn_date']} has no retailer license number.",
                    ref=f"Sale #{s['id']}",
                )
            )
        if not (s["transit_pass_no"] or "").strip():
            found.append(
                Discrepancy(
                    severity=Severity.medium,
                    kind="missing_transit_pass",
                    message=f"Sale dated {s['txn_date']} has no transit pass number.",
                    ref=f"Sale #{s['id']}",
                )
            )
    return found


def _book_vs_physical(conn: sqlite3.Connection) -> list[Discrepancy]:
    """Compare the latest physical count per product against book stock."""
    found: list[Discrepancy] = []
    rows = conn.execute(
        "SELECT pc.product_id, pc.bottles, pc.count_date, p.brand, p.sku_label "
        "FROM physical_counts pc JOIN products p ON p.id = pc.product_id "
        "WHERE pc.count_date = (SELECT MAX(count_date) FROM physical_counts "
        "                       WHERE product_id = pc.product_id)"
    ).fetchall()
    for r in rows:
        book = ledger.closing_bottles(conn, r["product_id"], as_of=date.fromisoformat(r["count_date"]))
        diff = r["bottles"] - book
        if diff != 0:
            sev = Severity.high if abs(diff) >= r["bottles"] * 0.05 else Severity.medium
            sign = "short" if diff < 0 else "excess"
            found.append(
                Discrepancy(
                    severity=sev,
                    kind="book_physical_mismatch",
                    message=(
                        f"Physical count {r['bottles']} btl vs book {book} btl "
                        f"({abs(diff)} {sign}) as of {r['count_date']} — possible pilferage or "
                        f"unrecorded movement."
                    ),
                    ref=f"{r['brand']} {r['sku_label']}",
                )
            )
    return found


def _expiring_licenses(conn: sqlite3.Connection, within_days: int = 30) -> list[Discrepancy]:
    from datetime import timedelta

    today = date.today()
    horizon = today + timedelta(days=within_days)
    found: list[Discrepancy] = []
    for lic in conn.execute("SELECT * FROM licenses"):
        valid_to = date.fromisoformat(lic["valid_to"])
        if valid_to < today:
            found.append(
                Discrepancy(
                    severity=Severity.high,
                    kind="license_expired",
                    message=f"{lic['kind']} license {lic['number']} expired on {lic['valid_to']}.",
                    ref=lic["kind"],
                )
            )
        elif valid_to <= horizon:
            found.append(
                Discrepancy(
                    severity=Severity.medium,
                    kind="license_expiring",
                    message=f"{lic['kind']} license {lic['number']} expires on {lic['valid_to']}.",
                    ref=lic["kind"],
                )
            )
    return found


def explain(findings: list[Discrepancy]) -> str:
    """LLM-written operator briefing prioritising the findings."""
    if not findings:
        return "No discrepancies found. Registers reconcile and statutory fields are complete."
    listed = "\n".join(f"- [{d.severity.value}] {d.kind} ({d.ref}): {d.message}" for d in findings)
    return narrate(
        system=(
            "You are an excise-compliance advisor for a liquor wholesaler. Given a list "
            "of detected discrepancies, write a short prioritised briefing: lead with the "
            "items that risk fines or license action, group related ones, and suggest the "
            "next action for each. Do not invent findings beyond the list."
        ),
        user=f"Detected discrepancies:\n{listed}",
        effort="high",
        max_tokens=900,
    )

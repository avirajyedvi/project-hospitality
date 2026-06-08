"""Sales logger agent.

Validates a dispatch/sale against statutory and stock rules, then records it
through the deterministic ledger. Validation is deterministic; the LLM only
writes the human-readable confirmation.
"""

from __future__ import annotations

import sqlite3
from typing import Optional

from .. import ledger
from ..models import Sale
from .base import narrate

_CONFIRM_SYS = (
    "You are a compliance clerk for a liquor wholesaler. Given a recorded sale "
    "and any validation warnings, write a one or two sentence confirmation for "
    "the operator. Be factual and concise. Mention warnings plainly."
)


def validate_sale(conn: sqlite3.Connection, sale: Sale) -> list[str]:
    """Return a list of human-readable issues (empty == clean). Hard blocks raise."""
    issues: list[str] = []
    if not sale.retailer_license_no.strip():
        issues.append("retailer license number is missing (statutory requirement)")
    if not sale.transit_pass_no.strip():
        issues.append("transport/transit pass number is missing")

    p = ledger.get_product(conn, sale.product_id)
    qty = ledger.to_bottles(sale.cases, sale.bottles, p.bottles_per_case)
    available = ledger.closing_bottles(conn, sale.product_id)
    if qty > available:
        # surfaced as a hard error by post_sale, but report it here too
        issues.append(
            f"quantity {qty} btl exceeds available stock {available} btl "
            f"for {p.brand} {p.sku_label}"
        )
    return issues


def log_sale(
    conn: sqlite3.Connection, sale: Sale, *, actor: str = "sales_logger", with_summary: bool = True
) -> dict:
    """Validate and post a single sale. Raises LedgerError on hard failure."""
    warnings = validate_sale(conn, sale)
    blocking = [w for w in warnings if "exceeds available stock" in w]
    if blocking:
        # Let the ledger be the single enforcer of the stock invariant.
        raise ledger.LedgerError("; ".join(blocking))

    sale_id = ledger.post_sale(conn, sale, actor=actor)
    p = ledger.get_product(conn, sale.product_id)

    summary = ""
    if with_summary:
        summary = narrate(
            system=_CONFIRM_SYS,
            user=(
                f"Recorded sale #{sale_id}: {sale.cases} case(s) + {sale.bottles} loose "
                f"bottle(s) of {p.brand} {p.sku_label} to {sale.retailer_name} "
                f"(license {sale.retailer_license_no or 'MISSING'}), transit pass "
                f"{sale.transit_pass_no or 'MISSING'}.\n"
                f"Warnings: {warnings or 'none'}."
            ),
            effort="low",
            max_tokens=400,
        )

    return {"sale_id": sale_id, "warnings": warnings, "summary": summary}

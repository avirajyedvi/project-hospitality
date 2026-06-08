"""Stock-register agent.

Returns the brand-wise stock account for a period (computed deterministically
by the ledger) plus an optional plain-language summary of notable movements.
"""

from __future__ import annotations

import sqlite3
from datetime import date

from .. import ledger
from ..models import StockRow
from .base import narrate

_SUMMARY_SYS = (
    "You summarise a liquor wholesaler's brand-wise stock account for the "
    "operator. In 2-4 sentences, call out the biggest movers and anything at "
    "risk of stocking out (low closing balance relative to sales). Be concise; "
    "do not restate every line. All numbers are in bottles."
)


def stock_account(conn: sqlite3.Connection, start: date, end: date) -> list[StockRow]:
    return ledger.brand_stock_account(conn, start, end)


def summarise(rows: list[StockRow], start: date, end: date) -> str:
    lines = "\n".join(
        f"- {r.brand} {r.sku_label}: opening {r.opening_bottles}, received "
        f"{r.received_bottles}, sold {r.sold_bottles}, closing {r.closing_bottles}"
        for r in rows
    )
    return narrate(
        system=_SUMMARY_SYS,
        user=f"Period {start} to {end}:\n{lines}",
        effort="medium",
        max_tokens=600,
    )

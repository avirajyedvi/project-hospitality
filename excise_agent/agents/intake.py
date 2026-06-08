"""Intake / extraction agent.

Turns unstructured input — a supplier invoice, a retailer dispatch note, a
WhatsApp-style message, or pasted text — into structured records using the
SDK's structured-output (parse) path. Resolution of brand/SKU to a DB
product_id is deterministic and happens in resolve_* below, NOT in the LLM.
"""

from __future__ import annotations

import sqlite3
from typing import Optional

from ..models import (
    ExtractedReceipt,
    ExtractedSale,
    IntakeClassification,
    Receipt,
    Sale,
)
from .. import ledger
from .base import extract

_CLASSIFY_SYS = (
    "You classify a liquor-wholesaler document. A RECEIPT is stock coming IN "
    "(a purchase from a distillery/brewery/supplier, usually with an import or "
    "transport permit). A SALE is stock going OUT (a dispatch to a licensed "
    "retailer, usually with a transit pass and the retailer's license number). "
    "If you cannot tell, choose unknown."
)

_RECEIPT_SYS = (
    "Extract a liquor stock-inward (receipt) record from the text. Capture the "
    "transaction date, import/transport permit number, supplier/distillery name, "
    "supplier invoice number, and one line per product with brand, pack size "
    "(sku_label, e.g. '750ml'), and quantities as cases and loose bottles. "
    "Use 0 for any quantity not stated. Do not invent values."
)

_SALE_SYS = (
    "Extract a liquor stock-outward (sale/dispatch) record from the text. Capture "
    "the transaction date, transit/transport pass number, retailer (licensee) name, "
    "the retailer's license number, the sale invoice number, and one line per "
    "product with brand, pack size (sku_label), and quantities as cases and loose "
    "bottles. Use 0 for any quantity not stated. Do not invent values."
)


def classify(text: str) -> IntakeClassification:
    return extract(system=_CLASSIFY_SYS, user=text, schema=IntakeClassification)


def extract_receipt(text: str) -> ExtractedReceipt:
    return extract(system=_RECEIPT_SYS, user=text, schema=ExtractedReceipt)


def extract_sale(text: str) -> ExtractedSale:
    return extract(system=_SALE_SYS, user=text, schema=ExtractedSale)


# --- deterministic resolution to DB rows -----------------------------------
class ResolutionError(ValueError):
    """A brand/SKU on an extracted line does not match a known product."""


def resolve_receipts(conn: sqlite3.Connection, ex: ExtractedReceipt) -> list[Receipt]:
    out: list[Receipt] = []
    for line in ex.lines:
        p = ledger.find_product(conn, line.brand, line.sku_label)
        if p is None:
            raise ResolutionError(f"unknown product: {line.brand} {line.sku_label}")
        out.append(
            Receipt(
                txn_date=ex.txn_date,
                permit_no=ex.permit_no,
                supplier_name=ex.supplier_name,
                product_id=p.id,
                cases=line.cases,
                bottles=line.bottles,
                invoice_no=ex.invoice_no,
            )
        )
    return out


def resolve_sales(conn: sqlite3.Connection, ex: ExtractedSale) -> list[Sale]:
    out: list[Sale] = []
    for line in ex.lines:
        p = ledger.find_product(conn, line.brand, line.sku_label)
        if p is None:
            raise ResolutionError(f"unknown product: {line.brand} {line.sku_label}")
        out.append(
            Sale(
                txn_date=ex.txn_date,
                transit_pass_no=ex.transit_pass_no,
                retailer_name=ex.retailer_name,
                retailer_license_no=ex.retailer_license_no,
                product_id=p.id,
                cases=line.cases,
                bottles=line.bottles,
                invoice_no=ex.invoice_no,
            )
        )
    return out

"""Pydantic models — DB rows, agent extraction outputs, and report shapes.

These are plain Pydantic models. For structured-output extraction the Anthropic
SDK derives the JSON schema from the extraction models below; unsupported JSON
Schema constraints are stripped and validated client-side by the SDK.
"""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# --- Core entities ---------------------------------------------------------
class Product(BaseModel):
    id: Optional[int] = None
    brand: str
    sku_label: str = Field(description="Pack size / SKU, e.g. '750ml', '180ml'")
    bottles_per_case: int = Field(description="Bottles in one sealed case")
    category: str = Field(default="IMFL", description="IMFL / Beer / Wine / Country")


class License(BaseModel):
    id: Optional[int] = None
    kind: str = Field(description="e.g. Wholesale, FSSAI, Transport")
    number: str
    holder: str
    valid_from: date
    valid_to: date


class Receipt(BaseModel):
    """Stock inward — a purchase from a distillery/supplier."""

    id: Optional[int] = None
    txn_date: date
    permit_no: str = Field(description="Import / transport permit number")
    supplier_name: str
    product_id: int
    cases: int = 0
    bottles: int = Field(default=0, description="Loose bottles in addition to cases")
    invoice_no: str = ""


class Sale(BaseModel):
    """Stock outward — a dispatch/sale to a licensed retailer."""

    id: Optional[int] = None
    txn_date: date
    transit_pass_no: str = Field(description="Transport / transit pass number")
    retailer_name: str
    retailer_license_no: str
    product_id: int
    cases: int = 0
    bottles: int = Field(default=0, description="Loose bottles in addition to cases")
    invoice_no: str = ""


# --- Agent extraction outputs (LLM fills these; no DB ids) ------------------
class ExtractedLine(BaseModel):
    brand: str
    sku_label: str = Field(description="Pack size as written, e.g. '750 ml'")
    cases: int = 0
    bottles: int = 0


class ExtractedReceipt(BaseModel):
    txn_date: date
    permit_no: str = ""
    supplier_name: str = ""
    invoice_no: str = ""
    lines: list[ExtractedLine] = Field(default_factory=list)


class ExtractedSale(BaseModel):
    txn_date: date
    transit_pass_no: str = ""
    retailer_name: str = ""
    retailer_license_no: str = ""
    invoice_no: str = ""
    lines: list[ExtractedLine] = Field(default_factory=list)


class IntakeKind(str, Enum):
    receipt = "receipt"
    sale = "sale"
    unknown = "unknown"


class IntakeClassification(BaseModel):
    kind: IntakeKind
    reason: str = Field(description="Why this was classified as receipt/sale/unknown")


# --- Discrepancies ---------------------------------------------------------
class Severity(str, Enum):
    high = "high"
    medium = "medium"
    low = "low"


class Discrepancy(BaseModel):
    severity: Severity
    kind: str = Field(description="machine code, e.g. 'negative_stock', 'missing_permit'")
    message: str
    ref: str = Field(default="", description="related entity, e.g. 'Sale #12' or 'Brand X 750ml'")


# --- Reporting -------------------------------------------------------------
class StockRow(BaseModel):
    product_id: int
    brand: str
    sku_label: str
    bottles_per_case: int
    opening_bottles: int
    received_bottles: int
    sold_bottles: int
    closing_bottles: int

"""Configuration: model settings, paths, and editable excise register templates.

NOTE ON STATUTORY FORMATS
-------------------------
Goa Excise wholesaler register/report formats are state-specific. The column
sets below are reasonable defaults so the system is demoable end-to-end; they
are intended to be EDITED once the exact Goa formats are validated with the
user (see plan §"Open item to confirm during build"). Nothing downstream
hard-codes columns — reports are rendered from these templates.
"""

from __future__ import annotations

import os
from pathlib import Path

# --- Model -----------------------------------------------------------------
# Per the claude-api skill: default to Opus 4.8 with adaptive thinking.
MODEL = "claude-opus-4-8"

# Effort per agent role (output_config.effort). Extraction is cheap/structured;
# discrepancy + report reasoning benefit from more.
EFFORT_EXTRACTION = "low"
EFFORT_REASONING = "high"

# --- Paths -----------------------------------------------------------------
PACKAGE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("EXCISE_DB_PATH", PACKAGE_DIR.parent / "excise_agent.db"))

# --- Units -----------------------------------------------------------------
# Stock is tracked in two granularities everywhere: cases and loose bottles.
# A product's pack size (bottles per case) lives on the product row.

# --- Statutory register templates (EDITABLE) -------------------------------
# Each template is an ordered list of (column_key, display_label). column_key
# must resolve against the row dicts produced in excise_report.py.

RECEIPT_REGISTER_TEMPLATE = {
    "title": "Receipt Register (Stock Inward)",
    "columns": [
        ("date", "Date"),
        ("permit_no", "Import/Transport Permit No."),
        ("supplier_name", "Distillery / Supplier"),
        ("brand", "Brand"),
        ("sku_label", "Size / SKU"),
        ("cases", "Cases"),
        ("bottles", "Loose Bottles"),
        ("invoice_no", "Supplier Invoice No."),
    ],
}

SALES_REGISTER_TEMPLATE = {
    "title": "Dispatch / Sales Register (Stock Outward)",
    "columns": [
        ("date", "Date"),
        ("transit_pass_no", "Transport/Transit Pass No."),
        ("retailer_name", "Retailer (Licensee)"),
        ("retailer_license_no", "Retailer License No."),
        ("brand", "Brand"),
        ("sku_label", "Size / SKU"),
        ("cases", "Cases"),
        ("bottles", "Loose Bottles"),
        ("invoice_no", "Sale Invoice No."),
    ],
}

BRAND_STOCK_ACCOUNT_TEMPLATE = {
    "title": "Brand-wise Daily Stock Account",
    "columns": [
        ("brand", "Brand"),
        ("sku_label", "Size / SKU"),
        ("opening_bottles", "Opening (btl)"),
        ("received_bottles", "Received (btl)"),
        ("sold_bottles", "Sold (btl)"),
        ("closing_bottles", "Closing (btl)"),
    ],
}

# Org identity printed on report headers (edit to the real licensee).
LICENSEE = {
    "name": "Demo Wines & Spirits Distributors Pvt. Ltd.",
    "license_no": "GOA/WS/2024/0007",
    "address": "Tivim Industrial Estate, Bardez, Goa",
}

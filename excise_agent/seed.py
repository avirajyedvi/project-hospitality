"""Seed a sample wholesaler dataset so the system is demoable end-to-end.

Run:  python -m excise_agent.seed
"""

from __future__ import annotations

from datetime import date

from . import db, ledger
from .config import LICENSEE
from .models import Receipt, Sale

PRODUCTS = [
    # brand, sku_label, bottles_per_case, category
    ("Kingfisher Premium", "650ml", 12, "Beer"),
    ("Kingfisher Premium", "330ml", 24, "Beer"),
    ("McDowell's No.1", "750ml", 12, "IMFL"),
    ("McDowell's No.1", "180ml", 48, "IMFL"),
    ("Blenders Pride", "750ml", 12, "IMFL"),
    ("Sula Sauvignon Blanc", "750ml", 6, "Wine"),
]

LICENSES = [
    ("Wholesale", LICENSEE["license_no"], LICENSEE["name"], "2024-04-01", "2027-03-31"),
    ("FSSAI", "10024998000123", LICENSEE["name"], "2024-04-01", "2027-03-31"),
]


def run() -> None:
    db.reset_db()
    conn = db.get_conn()
    try:
        for brand, sku, bpc, cat in PRODUCTS:
            conn.execute(
                "INSERT INTO products (brand, sku_label, bottles_per_case, category) "
                "VALUES (?, ?, ?, ?)",
                (brand, sku, bpc, cat),
            )
        for kind, number, holder, vf, vt in LICENSES:
            conn.execute(
                "INSERT INTO licenses (kind, number, holder, valid_from, valid_to) "
                "VALUES (?, ?, ?, ?, ?)",
                (kind, number, holder, vf, vt),
            )
        conn.commit()

        pid = {
            (r["brand"], r["sku_label"]): r["id"]
            for r in conn.execute("SELECT id, brand, sku_label FROM products")
        }

        # Opening stock (receipts before the demo window)
        opening = [
            ("Kingfisher Premium", "650ml", 200, "IMP/2026/0455", "United Breweries"),
            ("McDowell's No.1", "750ml", 80, "IMP/2026/0456", "United Spirits"),
            ("Blenders Pride", "750ml", 50, "IMP/2026/0457", "Pernod Ricard"),
            ("Sula Sauvignon Blanc", "750ml", 30, "IMP/2026/0458", "Sula Vineyards"),
            ("McDowell's No.1", "180ml", 40, "IMP/2026/0459", "United Spirits"),
        ]
        for brand, sku, cases, permit, supplier in opening:
            ledger.post_receipt(
                conn,
                Receipt(txn_date=date(2026, 5, 28), permit_no=permit,
                        supplier_name=supplier, product_id=pid[(brand, sku)], cases=cases),
                actor="seed",
            )

        # A few sales inside the demo window
        sales = [
            ("Kingfisher Premium", "650ml", 30, 0, "Goa Wines, Calangute", "RET/GOA/1187"),
            ("McDowell's No.1", "750ml", 15, 6, "Beach Liquor Mart", "RET/GOA/0942"),
            ("Blenders Pride", "750ml", 10, 0, "Panjim Spirits", "RET/GOA/0571"),
        ]
        for i, (brand, sku, cases, bottles, retailer, lic) in enumerate(sales, start=1):
            ledger.post_sale(
                conn,
                Sale(txn_date=date(2026, 6, 2), transit_pass_no=f"TP/2026/{1000+i}",
                     retailer_name=retailer, retailer_license_no=lic,
                     product_id=pid[(brand, sku)], cases=cases, bottles=bottles,
                     invoice_no=f"SI-{2000+i}"),
                actor="seed",
            )

        print(f"Seeded {len(PRODUCTS)} products, {len(opening)} receipts, {len(sales)} sales.")
    finally:
        conn.close()


if __name__ == "__main__":
    run()

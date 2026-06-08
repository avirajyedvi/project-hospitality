"""FastAPI app: JSON API + a static dashboard for the excise register.

Deterministic endpoints (registers, stock, audit) work with no API key. The
LLM-backed endpoints (intake, discrepancy explanation, coordinator) return a
clear error if ANTHROPIC_API_KEY is unset or the call fails, so the dashboard
stays usable for the statutory views regardless.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .. import db, ledger
from ..agents import discrepancy, excise_report, intake, sales_logger, stock_register, coordinator

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Liquor Wholesaler Excise Register")


def _conn():
    db.init_db()
    return db.get_conn()


def _llm_guard(fn):
    """Wrap an LLM-backed handler, converting SDK/auth errors into a 200 with a note."""
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 - surface any LLM/SDK error to the UI
        return JSONResponse(
            {"error": f"{type(exc).__name__}: {exc}",
             "hint": "Set ANTHROPIC_API_KEY in .env to enable AI features."},
            status_code=200,
        )


# --- pages -----------------------------------------------------------------
@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


# --- deterministic endpoints ----------------------------------------------
@app.get("/api/products")
def products():
    conn = _conn()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM products ORDER BY brand, sku_label")]
    finally:
        conn.close()


@app.get("/api/report")
def report(start: str = "2026-06-01", end: str = "2026-06-30"):
    conn = _conn()
    try:
        return excise_report.generate_report(conn, date.fromisoformat(start), date.fromisoformat(end))
    finally:
        conn.close()


@app.get("/api/stock")
def stock(start: str = "2026-06-01", end: str = "2026-06-30"):
    conn = _conn()
    try:
        rows = stock_register.stock_account(conn, date.fromisoformat(start), date.fromisoformat(end))
        return [r.model_dump() for r in rows]
    finally:
        conn.close()


@app.get("/api/audit")
def audit(limit: int = 100):
    conn = _conn()
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,))]
    finally:
        conn.close()


# --- LLM-backed endpoints --------------------------------------------------
class IntakeBody(BaseModel):
    text: str


@app.post("/api/intake")
def intake_doc(body: IntakeBody):
    def run():
        conn = _conn()
        try:
            kind = intake.classify(body.text).kind.value
            if kind == "receipt":
                ex = intake.extract_receipt(body.text)
                receipts = intake.resolve_receipts(conn, ex)
                ids = [ledger.post_receipt(conn, r, actor="web") for r in receipts]
                return {"kind": kind, "ids": ids, "extracted": ex.model_dump(mode="json")}
            if kind == "sale":
                ex = intake.extract_sale(body.text)
                sales = intake.resolve_sales(conn, ex)
                results = [sales_logger.log_sale(conn, s, with_summary=False) for s in sales]
                return {"kind": kind, "ids": [r["sale_id"] for r in results],
                        "warnings": [w for r in results for w in r["warnings"]],
                        "extracted": ex.model_dump(mode="json")}
            return {"kind": "unknown", "message": "Could not classify as receipt or sale."}
        finally:
            conn.close()

    return _llm_guard(run)


@app.post("/api/discrepancies")
def discrepancies(explain: bool = True):
    def run():
        conn = _conn()
        try:
            findings = discrepancy.run_checks(conn)
            payload = {"findings": [f.model_dump(mode="json") for f in findings]}
            if explain:
                payload["briefing"] = discrepancy.explain(findings)
            return payload
        finally:
            conn.close()

    # run_checks is deterministic; only explain() needs the LLM.
    conn = _conn()
    try:
        findings = discrepancy.run_checks(conn)
    finally:
        conn.close()
    base = {"findings": [f.model_dump(mode="json") for f in findings]}
    if not explain:
        return base
    briefing = _llm_guard(lambda: {"briefing": discrepancy.explain(findings)})
    if isinstance(briefing, JSONResponse):
        return JSONResponse({**base, "briefing_error": "AI briefing unavailable (set ANTHROPIC_API_KEY)."})
    return {**base, **briefing}


class CoordinatorBody(BaseModel):
    text: str


@app.post("/api/coordinator")
def coordinator_chat(body: CoordinatorBody):
    return _llm_guard(lambda: {"reply": coordinator.handle(body.text)})


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

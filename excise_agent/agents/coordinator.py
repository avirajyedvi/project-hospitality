"""Coordinator agent.

A tool-using agent (SDK tool runner) that takes a free-text operator request
— "log this invoice", "show June stock", "any compliance problems?" — and
routes it to the right specialist. Every tool opens its own DB connection and
delegates to the deterministic ledger / specialist agents, so the coordinator
orchestrates but never computes balances itself.
"""

from __future__ import annotations

from datetime import date

from ..config import MODEL
from .. import db, ledger
from . import discrepancy, excise_report, intake, sales_logger, stock_register

_SYSTEM = (
    "You are the operations assistant for a liquor wholesaler/distributor in Goa. "
    "You help maintain statutory excise registers. Use the provided tools to record "
    "documents, read the stock account, generate excise reports, and check for "
    "compliance discrepancies. Dates are ISO (YYYY-MM-DD). Be concise and factual; "
    "when you record a document, report back the IDs and any warnings."
)


def _tools():
    from anthropic import beta_tool

    @beta_tool
    def record_document(text: str) -> str:
        """Classify a pasted liquor document as a receipt or sale, extract its lines,
        and record it in the statutory register.

        Args:
            text: The raw document text (supplier invoice, dispatch note, or message).
        """
        conn = db.get_conn()
        try:
            kind = intake.classify(text).kind.value
            if kind == "receipt":
                ex = intake.extract_receipt(text)
                receipts = intake.resolve_receipts(conn, ex)
                ids = [ledger.post_receipt(conn, r, actor="coordinator") for r in receipts]
                return f"Recorded receipt: {len(ids)} line(s), ids {ids}, permit {ex.permit_no!r}."
            if kind == "sale":
                ex = intake.extract_sale(text)
                sales = intake.resolve_sales(conn, ex)
                results = [sales_logger.log_sale(conn, s, with_summary=False) for s in sales]
                ids = [r["sale_id"] for r in results]
                warns = [w for r in results for w in r["warnings"]]
                return f"Recorded sale: {len(ids)} line(s), ids {ids}. Warnings: {warns or 'none'}."
            return "Could not classify the document as a receipt or sale."
        finally:
            conn.close()

    @beta_tool
    def stock_account(start: str, end: str) -> str:
        """Return the brand-wise stock account (opening/received/sold/closing, in bottles)
        for the given inclusive date range.

        Args:
            start: Start date, ISO YYYY-MM-DD.
            end: End date, ISO YYYY-MM-DD.
        """
        conn = db.get_conn()
        try:
            rows = stock_register.stock_account(conn, date.fromisoformat(start), date.fromisoformat(end))
            return "\n".join(
                f"{r.brand} {r.sku_label}: opening {r.opening_bottles}, received "
                f"{r.received_bottles}, sold {r.sold_bottles}, closing {r.closing_bottles}"
                for r in rows
            ) or "No products."
        finally:
            conn.close()

    @beta_tool
    def excise_report_summary(start: str, end: str) -> str:
        """Generate the statutory excise report for the period and return a summary
        of how many receipt and sale lines it covers.

        Args:
            start: Start date, ISO YYYY-MM-DD.
            end: End date, ISO YYYY-MM-DD.
        """
        conn = db.get_conn()
        try:
            rep = excise_report.generate_report(
                conn, date.fromisoformat(start), date.fromisoformat(end)
            )
            secs = {s["title"]: len(s["rows"]) for s in rep["sections"]}
            return f"Report {start}..{end}: " + ", ".join(f"{k} = {v} rows" for k, v in secs.items())
        finally:
            conn.close()

    @beta_tool
    def check_discrepancies() -> str:
        """Run the deterministic compliance/stock discrepancy checks and return the findings."""
        conn = db.get_conn()
        try:
            findings = discrepancy.run_checks(conn)
            if not findings:
                return "No discrepancies found."
            return "\n".join(f"[{d.severity.value}] {d.kind} ({d.ref}): {d.message}" for d in findings)
        finally:
            conn.close()

    return [record_document, stock_account, excise_report_summary, check_discrepancies]


def handle(text: str, *, max_tokens: int = 4000) -> str:
    """Run the coordinator on a free-text request and return its final reply."""
    from .base import get_client

    client = get_client()
    runner = client.beta.messages.tool_runner(
        model=MODEL,
        max_tokens=max_tokens,
        thinking={"type": "adaptive"},
        output_config={"effort": "medium"},
        system=_SYSTEM,
        tools=_tools(),
        messages=[{"role": "user", "content": text}],
    )
    final = ""
    for message in runner:
        text_blocks = [b.text for b in message.content if getattr(b, "type", None) == "text"]
        if text_blocks:
            final = "".join(text_blocks).strip()
    return final

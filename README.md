# Liquor Wholesaler — Excise & Statutory Register (POC 2)

A multi-agent system for a **liquor wholesaler/distributor** to maintain its
statutory excise registers and reporting. This is the first slice of **POC 2**
from `goa_multiagent_plan.html` — the "moat": acute legal pain, near-zero
existing software, sticky once adopted.

## What it does

- **Receipt & dispatch registers** + a **brand-wise daily stock account**, rendered
  from editable statutory templates.
- **Intake agent** turns a pasted invoice / dispatch note / message into structured
  receipt or sale records.
- **Sales logger** validates a dispatch (retailer license, transit pass, stock
  availability) and records it.
- **Discrepancy flagger** runs deterministic checks (negative stock, missing
  permits/licenses, book-vs-physical mismatch, expiring licenses) and an AI
  briefing prioritises them.
- **Excise report generator** assembles the period return from templates.
- **Coordinator** — a tool-using assistant that takes plain-language requests and
  routes them to the right agent.

## Design principle

The **deterministic ledger** (`excise_agent/ledger.py`) is the single source of
truth for all stock math and the **append-only audit trail**. The LLM agents
(Claude Opus 4.8) only extract, validate, explain, and generate reports — they
never compute balances. This keeps a compliance system trustworthy and auditable.

> Statutory formats in `excise_agent/config.py` are Goa-specific placeholders to
> be validated against the real Goa Excise wholesaler formats before production.

## Run

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # add ANTHROPIC_API_KEY for the AI features

python -m excise_agent.seed     # load sample distributor data
pytest                          # deterministic ledger tests (no API calls)

uvicorn excise_agent.web.app:app --reload
# open http://127.0.0.1:8000
```

The register / stock / audit views work without an API key. The AI features
(intake, discrepancy briefing, assistant) need `ANTHROPIC_API_KEY`.

## Layout

```
excise_agent/
  ledger.py        deterministic stock math + audit trail (no LLM)
  db.py models.py  SQLite schema + Pydantic types
  config.py        model + EDITABLE statutory register templates
  seed.py          sample wholesaler dataset
  agents/          intake · sales_logger · stock_register · excise_report · discrepancy · coordinator
  web/             FastAPI app + dashboard
tests/             ledger unit tests
```

"""Multi-agent layer. Each agent is a focused unit with a clear responsibility.

Design rule: agents extract, validate, explain, and report. They never compute
stock balances — that is the deterministic ledger's job (see excise_agent.ledger).
"""

"""Shared Anthropic client and helpers for the agent layer.

Centralises model choice (Opus 4.8 + adaptive thinking) so individual agents
stay small. Two helpers:
  - extract():  structured output via client.messages.parse (Pydantic schema)
  - narrate():  short plain-text generation for human-readable summaries

The client is created lazily so importing the agents (and the deterministic
code that lives beside them) never requires ANTHROPIC_API_KEY — only actually
calling an LLM does.
"""

from __future__ import annotations

import functools
from typing import Type, TypeVar

from pydantic import BaseModel

from ..config import EFFORT_REASONING, MODEL

try:  # optional at import time; required only when an agent calls the API
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover - dotenv is convenience only
    pass

T = TypeVar("T", bound=BaseModel)


@functools.lru_cache(maxsize=1)
def get_client():
    import anthropic

    return anthropic.Anthropic()


def extract(
    *,
    system: str,
    user: str,
    schema: Type[T],
    max_tokens: int = 4000,
) -> T:
    """Structured extraction. Returns a validated instance of `schema`.

    Extraction is a well-scoped task; thinking is disabled to keep it fast and
    cheap. Use narrate()/reasoning agents when judgement is needed.
    """
    client = get_client()
    resp = client.messages.parse(
        model=MODEL,
        max_tokens=max_tokens,
        thinking={"type": "disabled"},
        system=system,
        messages=[{"role": "user", "content": user}],
        output_format=schema,
    )
    if resp.parsed_output is None:
        raise RuntimeError(f"extraction failed to parse into {schema.__name__}")
    return resp.parsed_output


def narrate(
    *,
    system: str,
    user: str,
    effort: str = EFFORT_REASONING,
    max_tokens: int = 2000,
) -> str:
    """Short plain-text generation for human-readable summaries/explanations."""
    client = get_client()
    resp = client.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        thinking={"type": "adaptive"},
        output_config={"effort": effort},
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return "".join(b.text for b in resp.content if b.type == "text").strip()

"""USD per million tokens, Anthropic first-party API list prices.

Copied from Anthropic's published model table as of November 2026. Prices
change, so check the current pricing page before quoting a cost, or pass
your own table to `cost()`. Cache writes are billed at 1.25x input and
cache reads at 0.1x input (5-minute cache).
"""
from __future__ import annotations

PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-fable-5-2": (8.00, 40.00),
}


def cost(usage, model: str, prices: dict = PRICES) -> float | None:
    if model not in prices:
        return None
    inp, out = prices[model]
    total = (
        usage.input_tokens * inp
        + usage.cache_creation_input_tokens * inp * 1.25
        + usage.cache_read_input_tokens * inp * 0.10
        + usage.output_tokens * out
    )
    return round(total / 1_000_000, 6)

"""
Token-cost estimates per 1 000 tokens (input, output) in USD.
Values are approximate and updated manually — not authoritative for billing.
"""
from __future__ import annotations

# model_id -> (input_per_1k, output_per_1k)
PRICE_TABLE: dict[str, tuple[float, float]] = {
    # OpenAI
    "gpt-4o": (0.005, 0.015),
    "gpt-4o-mini": (0.00015, 0.0006),
    "gpt-4-turbo": (0.01, 0.03),
    "gpt-3.5-turbo": (0.0005, 0.0015),
    # Gemini (via OpenRouter/Google)
    "gemini-1.5-flash": (0.000075, 0.0003),
    "gemini-1.5-pro": (0.00125, 0.005),
    # Groq
    "llama3-8b-8192": (0.00005, 0.00008),
    "llama3-70b-8192": (0.00059, 0.00079),
    "mixtral-8x7b-32768": (0.00024, 0.00024),
    # OpenRouter (sample)
    "mistralai/mistral-7b-instruct": (0.00007, 0.00007),
}

DEFAULT_PRICE = (0.001, 0.002)


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Return estimated USD cost for a single LLM call."""
    inp, out = PRICE_TABLE.get(model, DEFAULT_PRICE)
    return (input_tokens / 1000) * inp + (output_tokens / 1000) * out

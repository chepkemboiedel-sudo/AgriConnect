"""Model-spend estimation.

The app runs locally by default and makes no real API calls, so to report
"model spend" we project measured token usage onto a provider's published
per-token prices. Figures are therefore *estimates* unless a real provider is
wired in. Rates below are OpenAI's published gpt-4o-mini prices (USD per 1M
tokens) as of late 2025; change them if you use a different model.
"""
from __future__ import annotations

MODEL_NAME = "gpt-4o-mini"
INPUT_USD_PER_1M = 0.15
OUTPUT_USD_PER_1M = 0.60
# Embedding price (text-embedding-3-small) - used only if retrieval moves to
# real embeddings; the local TF-IDF index costs nothing.
EMBED_USD_PER_1M = 0.02

ESTIMATED = True  # True while running without a real paid provider


def estimate_tokens(text: str) -> int:
    """Rough token count (~4 characters per token)."""
    if not text:
        return 0
    return max(1, round(len(text) / 4))


def cost_usd(tokens_in: int, tokens_out: int) -> float:
    return (tokens_in / 1_000_000) * INPUT_USD_PER_1M + \
           (tokens_out / 1_000_000) * OUTPUT_USD_PER_1M

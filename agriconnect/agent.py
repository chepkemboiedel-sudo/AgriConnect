"""The AgriConnect agent.

For each customer turn the agent:
  1. Checks for an explicit request for a human  -> hand off.
  2. Routes product/stock/price questions to the catalog tool.
  3. Otherwise retrieves approved-document evidence and answers from it,
     abstaining (and handing off) when the evidence is too weak.

It runs within a fixed step budget and logs, on every assistant message, the
tool used, the sources, token/char counts, and whether it abstained.
"""
from __future__ import annotations
import re

from . import config, cost, db, llm, retrieval

# The three configurations compared in the evaluation:
#   model_only : no retrieval, no tools (raw model)
#   retrieval  : document retrieval + grounding + abstention/handoff
#   full       : retrieval + product tool + handoff (the live agent)
MODES = ("model_only", "retrieval", "full")

# ---- intent cues ---------------------------------------------------------
_HUMAN_CUES = ("human", "talk to staff", "speak to staff", "staff member",
               "member of staff", "talk to a staff", "speak to a staff",
               "real person", "a person", "customer service rep",
               "speak to someone", "talk to someone", "representative",
               "agent please", "can i talk to", "connect me", "real agent",
               "live agent")
_PRODUCT_CUES = ("price", "cost", "how much", "stock", "in stock", "available",
                 "availability", "do you have", "how many", "bags", "litres",
                 "liters", "kg", "quantity", "buy", "order", "sell")
# Strong cues mean the customer is clearly asking about a catalog item's price
# or availability; if we then find no match, we say so rather than fall back to
# documents (which could be a policy question phrased with "do you have").
_STRONG_PRODUCT_CUES = ("price", "cost", "how much", "stock", "in stock",
                        "available", "availability", "how many", "buy", "sell",
                        "order")
_PRODUCT_WORDS = {"price", "cost", "stock", "available", "availability", "buy",
                  "order", "how", "much", "many", "do", "you", "have", "the", "of",
                  "is", "are", "in", "a", "an", "and", "to", "i", "want", "need",
                  "can", "get", "me", "for", "what", "whats", "bags", "bag",
                  "litres", "liters", "kg", "please", "sell", "there", "any",
                  "your", "we", "it", "that", "this", "with", "about"}

# Words too generic to identify a specific product on their own.
_GENERIC_PRODUCT_WORDS = {"seed", "seeds", "fertilizer", "fertiliser", "fertilizers",
                          "pesticide", "pesticides", "tool", "tools", "irrigation",
                          "product", "products", "item", "items", "chemical", "chemicals"}


def _is_human_request(text: str) -> bool:
    t = text.lower()
    return any(cue in t for cue in _HUMAN_CUES)


def _is_product_query(text: str) -> bool:
    t = text.lower()
    return any(cue in t for cue in _PRODUCT_CUES)


def _product_terms(text: str) -> list[str]:
    """Extract likely product keywords (drop the question/filler words)."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words if w not in _PRODUCT_WORDS and len(w) > 2]


def _rank_products(tenant_id: str, terms: list[str]) -> list[dict]:
    """Rank catalog products by how well they match the *specific* query terms.

    Specific terms are matched against the product name (weighted) and category;
    generic words like "seed" or "fertilizer" alone cannot identify a product,
    so a query with no specific match returns nothing and the agent falls back
    to document retrieval instead of guessing.
    """
    specific = [t for t in terms if t not in _GENERIC_PRODUCT_WORDS]
    # Normalise to stemmed whole-word tokens so we match "DAP" but not the
    # "per" hidden inside "copper".
    specific_tokens = set(retrieval.tokenize(" ".join(specific)))
    if not specific_tokens:
        return []
    scored: list[tuple[int, dict]] = []
    for p in db.all_products(tenant_id):
        name_tokens = set(retrieval.tokenize(p["name"]))
        cat_tokens = set(retrieval.tokenize(p["category"]))
        score = 0
        for t in specific_tokens:
            if t in name_tokens:
                score += 2
            elif t in cat_tokens:
                score += 1
        if score > 0:
            scored.append((score, p))
    scored.sort(key=lambda x: (-x[0], -x[1]["stock"]))
    return [p for _, p in scored]


def _result(text, *, tool=None, sources=None, abstained=False, handoff=False,
            reason=None, provider="local", tokens_in=0, tokens_out=0) -> dict:
    return {
        "text": text, "tool": tool, "sources": sources or [],
        "abstained": abstained, "handoff": handoff, "reason": reason,
        "provider": provider, "tokens_in": tokens_in, "tokens_out": tokens_out,
    }


def _product_answer(matches: list[dict]) -> str:
    lines = []
    for p in matches[:3]:
        status = f"{p['stock']} {p['unit']} in stock" if p["stock"] > 0 else "out of stock"
        lines.append(f"- {p['name']} ({p['sku']}): ${p['price']:.2f} per {p['unit']}, {status}")
    return "Here's what I found in our catalog:\n" + "\n".join(lines)


def _retrieval_answer(tenant_id: str, user_text: str) -> dict:
    """Shared retrieval + grounding + abstention path (used by retrieval & full)."""
    sources = retrieval.search(tenant_id, user_text)
    top_score = sources[0]["score"] if sources else 0.0
    q_terms = set(retrieval.tokenize(user_text))
    evidence_terms: set[str] = set()
    for s in sources:
        evidence_terms |= set(retrieval.tokenize(s["text"]))
    overlap = len(q_terms & evidence_terms)
    weak = (not sources
            or top_score < config.ABSTAIN_THRESHOLD
            or overlap == 0
            or (overlap < 2 and top_score < config.STRONG_SINGLE_TERM_SCORE))
    if weak:
        return _result(
            "I don't have approved information to answer that confidently, so I'm "
            "handing you to a staff member with your question and what I checked.",
            tool="doc_retrieval", sources=sources, abstained=True, handoff=True,
            reason="insufficient_evidence")

    res = llm.grounded_answer(user_text, sources)
    if res["insufficient"]:
        return _result(
            "I couldn't find a supported answer in our documents, so I'm bringing "
            "in a staff member who can help.",
            tool="doc_retrieval", sources=sources, abstained=True, handoff=True,
            reason="model_abstained")

    # Model is actually invoked here: it receives the question + retrieved
    # context and produces the answer, so this is where tokens are spent.
    context = " ".join(s["text"] for s in sources)
    return _result(res["text"], tool="doc_retrieval", sources=sources,
                   provider=res["provider"],
                   tokens_in=cost.estimate_tokens(user_text + " " + context),
                   tokens_out=cost.estimate_tokens(res["text"]))


def respond(tenant_id: str, user_text: str, mode: str = "full") -> dict:
    """Decide a reply for one turn, in one of the three MODES. No DB writes.

    Returns a result dict with text, tool, sources, abstained, handoff, reason,
    provider, and estimated tokens_in / tokens_out (0 when no model call is made,
    e.g. a catalog lookup or an abstention).
    """
    # model-only: no retrieval, no tools, no handoff. The raw model answers (or,
    # locally, has nothing to ground on and abstains).
    if mode == "model_only":
        res = llm.grounded_answer(user_text, [])
        return _result(res["text"], tool=None, abstained=res["insufficient"],
                       provider=res["provider"],
                       tokens_in=cost.estimate_tokens(user_text),
                       tokens_out=cost.estimate_tokens(res["text"]))

    # retrieval & full: explicit request for a human -> hand off.
    if _is_human_request(user_text):
        return _result(
            "Of course - I'm connecting you with a staff member. I've shared our "
            "full conversation so they have the context.",
            tool=None, abstained=True, handoff=True, reason="customer_requested_human")

    # full only: product / catalog question -> product-lookup tool (no model call).
    if mode == "full" and _is_product_query(user_text):
        matches = _rank_products(tenant_id, _product_terms(user_text))
        if matches:
            src = [{"title": "Product catalog", "source": f"catalog:{m['sku']}",
                    "score": 1.0} for m in matches[:3]]
            return _result(_product_answer(matches), tool="product_lookup", sources=src)
        if any(cue in user_text.lower() for cue in _STRONG_PRODUCT_CUES):
            return _result(
                "I couldn't find that item in this supplier's catalog. I'm "
                "connecting you with a staff member who can check for you.",
                tool="product_lookup", abstained=True, handoff=True,
                reason="product_not_found")
        # otherwise fall through to document retrieval (may be a policy question)

    return _retrieval_answer(tenant_id, user_text)


def run_agent(tenant_id: str, conversation_id: int, user_text: str) -> dict:
    """Process one live customer message (mode=full) and persist the reply."""
    db.add_message(tenant_id, conversation_id, "customer", user_text)
    r = respond(tenant_id, user_text, mode="full")

    meta = {
        "tool": r["tool"], "sources": r["sources"], "abstained": r["abstained"],
        "provider": r["provider"],
        "tokens_in": r["tokens_in"], "tokens_out": r["tokens_out"],
        "cost_usd": round(cost.cost_usd(r["tokens_in"], r["tokens_out"]), 6),
        "chars_in": len(user_text), "chars_out": len(r["text"]),
    }
    if r["handoff"]:
        meta["handoff"] = True
        meta["reason"] = r["reason"]
        db.set_conversation_status(tenant_id, conversation_id, "waiting_staff")
        db.create_handoff(tenant_id, conversation_id, r["reason"])

    return db.add_message(tenant_id, conversation_id, "assistant", r["text"], meta)

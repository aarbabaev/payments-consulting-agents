"""Retrieve applicable consulting playbooks from a local synthetic corpus."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


MARKET_ALIASES = {
    "united arab emirates": "UAE",
    "ae": "UAE",
    "saudi arabia": "KSA",
    "saudi": "KSA",
    "sa": "KSA",
}
STOP_WORDS = {"and", "are", "for", "from", "how", "our", "the", "this", "what", "with"}
TOKEN_ALIASES = {
    "acceptance": "approval",
    "authorisation": "authorization",
    "authorizations": "authorization",
    "approvals": "approval",
    "declined": "decline",
    "declines": "decline",
    "e-commerce": "ecommerce",
}


def _terms(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.casefold())
    return {TOKEN_ALIASES.get(token, token) for token in tokens if token not in STOP_WORDS}


def retrieve(
    question: str, market: str, directory: str | Path
) -> dict[str, Any]:
    """Return evidence, cited actions, and gaps for an explicit client market."""
    market = market.strip()
    question = question.strip()
    if not market or not question:
        raise ValueError("Both a consulting question and a client market are required.")
    market = MARKET_ALIASES.get(market.casefold(), market.upper())
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError(f"Playbook directory does not exist: {directory}")

    query_terms = _terms(question)
    ranked = []
    for path in sorted(directory.glob("*.json")):
        source = json.loads(path.read_text(encoding="utf-8"))
        if source["market"] not in {market, "GLOBAL"}:
            continue
        matches = query_terms & _terms(" ".join(source["topics"]))
        if matches:
            ranked.append((source, matches))
    ranked.sort(
        key=lambda item: (
            item[0]["market"] != market,
            -len(item[1]),
            item[0]["id"],
        )
    )

    sources = []
    actions = []
    for source, matches in ranked[:3]:
        sources.append(
            {
                "id": source["id"],
                "title": source["title"],
                "market": source["market"],
                "synthetic": source["synthetic"],
                "excerpt": source["excerpt"],
                "matched_terms": sorted(matches),
            }
        )
        actions.extend(
            {"action": action, "source_id": source["id"]}
            for action in source["actions"]
        )

    market_evidence = any(source["market"] == market for source in sources)
    gaps = []
    if not market_evidence:
        gaps.append(f"No applicable {market} playbook matched this question.")
    if not sources:
        gaps.append("Provide a relevant playbook or clarify the payment workflow.")
    return {
        "market": market,
        "status": "market_evidence" if market_evidence else "global_only" if sources else "no_evidence",
        "sources": sources,
        "actions": actions,
        "gaps": gaps,
    }

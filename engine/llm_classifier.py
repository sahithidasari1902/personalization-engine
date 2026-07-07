"""LLM judgment layer.

Why an LLM at all, given the rules layer already produces scores?
Because the interesting cases are the *overlapping* ones -- a lapsed
loyal customer who's also coupon-hunting, or a comparer who's about to
tip into cart-abandoner. Hard-coded score thresholds handle the modal
case fine but make brittle, unexplainable calls at the margins. The
LLM is given the deterministic evidence (never raw events, and never
asked to invent evidence) and asked to: pick the best-fit primary
state, note a plausible secondary state if the session is genuinely
mixed, calibrate a confidence score, and choose the single most
relevant nudge from the allowed action menu. This keeps the model's
job narrow (judgment over pre-computed evidence) rather than open-ended
(freeform reasoning over a raw clickstream), which is both cheaper and
more auditable.

If no API key is configured, `classify` falls back to a deterministic
argmax over rule scores so the rest of the pipeline still works end to
end (useful for tests / CI / offline demos).
"""

from __future__ import annotations

import json
import os
import urllib.request
import urllib.error
from typing import Any

from .features import Features
from .rules import STATE_DEFINITIONS, ScoreResult

MODEL = "claude-sonnet-4-6"
API_URL = "https://api.anthropic.com/v1/messages"

SYSTEM_PROMPT = """You are a senior lifecycle/CRO marketer's assistant. You are given, \
for one shopping session: extracted behavioral features, and rule-engine scores + \
evidence for five candidate shopper states. Your job is ONLY to interpret this \
pre-computed evidence -- do not invent facts not present in the input.

Return strictly valid JSON, no markdown fences, matching this shape:
{
  "state": "<one of browser|comparer|discount_seeker|cart_abandoner|loyal_customer>",
  "confidence": <float 0-1>,
  "secondary_state": "<one of the five, or null if the session is not meaningfully mixed>",
  "evidence_summary": ["<short evidence bullet>", ...],
  "recommended_action": "<one concrete, specific nudge for this exact session>",
  "rationale": "<1-2 sentence explanation of why this state won over the next-closest one>"
}

Rules:
- confidence should reflect how clearly the top state's score separates from the \
runner-up, and how much direct evidence supports it -- not just raw score magnitude.
- evidence_summary must only restate/combine facts given to you, in your own words.
- recommended_action must be concrete and specific to this session's evidence (e.g. \
name the product category, cart value, or step reached where relevant), not generic \
copy.
"""


def _build_user_prompt(features: Features, scored: ScoreResult) -> str:
    payload = {
        "features": features.to_dict(),
        "rule_scores": scored.scores,
        "rule_evidence": scored.evidence,
        "state_catalog": {k: v["description"] for k, v in STATE_DEFINITIONS.items()},
    }
    return json.dumps(payload, indent=2)


def _fallback_classification(features: Features, scored: ScoreResult) -> dict[str, Any]:
    ranked = sorted(scored.scores.items(), key=lambda kv: kv[1], reverse=True)
    top_state, top_score = ranked[0]
    runner_state, runner_score = ranked[1] if len(ranked) > 1 else (None, 0)
    margin = (top_score - runner_score) / 100
    confidence = round(min(0.95, max(0.35, 0.5 + margin)), 2)
    return {
        "state": top_state,
        "confidence": confidence,
        "secondary_state": runner_state if runner_score >= top_score * 0.6 and runner_score > 0 else None,
        "evidence_summary": scored.evidence[top_state] or ["insufficient distinguishing signal"],
        "recommended_action": STATE_DEFINITIONS[top_state]["default_action"],
        "rationale": f"Rule engine top score ({top_score}) vs runner-up ({runner_score}); "
                     f"LLM call unavailable, used deterministic argmax fallback.",
        "source": "rules_fallback",
    }


def classify(features: Features, scored: ScoreResult, api_key: str | None = None) -> dict[str, Any]:
    api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return _fallback_classification(features, scored)

    body = {
        "model": MODEL,
        "max_tokens": 500,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": _build_user_prompt(features, scored)}],
    }
    req = urllib.request.Request(
        API_URL,
        data=json.dumps(body).encode(),
        headers={
            "content-type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read())
        text = "".join(block["text"] for block in data["content"] if block["type"] == "text")
        result = json.loads(text.strip().strip("`").removeprefix("json").strip())
        result["source"] = "llm"
        return result
    except (urllib.error.URLError, KeyError, json.JSONDecodeError, ValueError) as e:
        fallback = _fallback_classification(features, scored)
        fallback["llm_error"] = str(e)
        return fallback

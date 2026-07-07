from __future__ import annotations

from typing import Any

from .events import Session
from .features import extract_features
from .rules import score_states
from .llm_classifier import classify


def classify_session(session: Session, api_key: str | None = None) -> dict[str, Any]:
    """Run the full pipeline on one session and return a report dict."""
    features = extract_features(session)
    scored = score_states(features)
    result = classify(features, scored, api_key=api_key)
    return {
        "session_id": session.session_id,
        "features": features.to_dict(),
        "rule_scores": scored.scores,
        "rule_evidence": scored.evidence,
        "classification": result,
    }

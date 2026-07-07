"""Ecommerce Personalization Rules Engine.

Classifies shopper sessions into behavioral states (browser, comparer,
discount_seeker, cart_abandoner, loyal_customer) using a hybrid of
deterministic feature/rule scoring and an LLM judgment layer for
tie-breaking, evidence narration, and nudge selection.
"""

from .events import Session, generate_mock_session
from .features import extract_features
from .rules import score_states, STATE_DEFINITIONS
from .pipeline import classify_session

__all__ = [
    "Session",
    "generate_mock_session",
    "extract_features",
    "score_states",
    "STATE_DEFINITIONS",
    "classify_session",
]

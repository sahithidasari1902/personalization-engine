"""Deterministic, explainable scoring layer.

Each state gets a 0-100 score from hand-written heuristics, each
heuristic contributing points *and* a human-readable evidence string.
This layer is intentionally conservative and legible -- it's the part
a PM can audit line-by-line without trusting a model. The LLM layer
(see llm_classifier.py) consumes these scores + evidence to resolve
ties, write the final narrative, and pick the nudge.
"""

from __future__ import annotations

from typing import NamedTuple

from .features import Features

STATE_DEFINITIONS = {
    "browser": {
        "label": "Browser",
        "description": "Early-funnel, low-commitment exploration across a wide product set.",
        "default_action": "Surface bestsellers / editorial content and a low-friction email capture; avoid discounting.",
    },
    "comparer": {
        "label": "Comparer",
        "description": "Narrowed to a small set of similar products, evaluating specs/reviews, often revisiting.",
        "default_action": "Show a comparison table, trust signals (reviews, warranty, size guide), and live chat/quiz to break the tie.",
    },
    "discount_seeker": {
        "label": "Discount Seeker",
        "description": "Arrived via coupon channel and/or is actively hunting for a working promo code.",
        "default_action": "Surface a real, time-boxed offer (e.g. first-order code or free shipping threshold) to convert without over-discounting.",
    },
    "cart_abandoner": {
        "label": "Cart Abandoner",
        "description": "Added to cart, entered checkout, then stalled or showed exit intent before purchasing.",
        "default_action": "Trigger exit-intent offer + abandoned-cart email/SMS sequence; address likely friction (shipping cost, payment options).",
    },
    "loyal_customer": {
        "label": "Loyal Customer",
        "description": "Returning customer with purchase history, low-friction repeat-buy behavior.",
        "default_action": "Fast-track checkout, offer loyalty perks/early access, avoid generic acquisition discounts that erode margin.",
    },
}


class ScoreResult(NamedTuple):
    scores: dict[str, int]
    evidence: dict[str, list[str]]


def score_states(f: Features) -> ScoreResult:
    scores = {k: 0 for k in STATE_DEFINITIONS}
    evidence: dict[str, list[str]] = {k: [] for k in STATE_DEFINITIONS}

    def add(state: str, points: int, why: str):
        scores[state] += points
        evidence[state].append(why)

    # --- loyal_customer ---
    if f.is_returning_customer and f.lifetime_orders >= 3:
        add("loyal_customer", 35, f"{f.lifetime_orders} past orders, ${f.lifetime_value:.0f} lifetime value")
    if f.is_returning_customer and f.days_since_last_order is not None and f.days_since_last_order <= 60:
        add("loyal_customer", 20, f"last order only {f.days_since_last_order} days ago")
    if f.purchased:
        add("loyal_customer", 25, "completed a purchase this session")
    if f.checkout_started and f.avg_product_dwell_seconds < 20 and f.product_views <= 2:
        add("loyal_customer", 10, "fast, low-deliberation path to checkout (knows what they want)")

    # --- cart_abandoner ---
    if f.cart_adds > 0 and not f.purchased:
        add("cart_abandoner", 30, f"added to cart (${f.cart_value:.0f}) without completing purchase")
    if f.checkout_started and not f.purchased:
        add("cart_abandoner", 25, f"started checkout, furthest step reached: {f.checkout_furthest_step}")
    if f.exit_intent_fired:
        add("cart_abandoner", 25, "exit-intent signal fired mid-checkout")
    if f.is_returning_customer and f.days_since_last_order and f.days_since_last_order > 180 and f.cart_adds > 0:
        add("cart_abandoner", 10, f"lapsed customer ({f.days_since_last_order}d) re-engaging then stalling")

    # --- discount_seeker ---
    if f.came_from_coupon_site:
        add("discount_seeker", 30, f"arrived via coupon/affiliate channel ({f.referrer})")
    if f.coupon_attempts >= 2:
        add("discount_seeker", 30, f"tried {f.coupon_attempts} different coupon codes")
    elif f.coupon_attempts == 1:
        add("discount_seeker", 15, "attempted one coupon code")
    if f.coupon_attempts > 0 and f.coupon_successes == 0:
        add("discount_seeker", 15, "all coupon attempts failed but kept trying")

    # --- comparer ---
    if f.unique_products_viewed >= 3 and f.repeat_product_views >= 2:
        add("comparer", 30, f"revisited {f.repeat_product_views} products across {f.unique_products_viewed} unique SKUs")
    if f.avg_product_dwell_seconds >= 40:
        add("comparer", 20, f"avg {f.avg_product_dwell_seconds:.0f}s dwell per product (high deliberation)")
    if f.viewed_reviews_or_specs:
        add("comparer", 20, "scrolled to reviews/specs sections")
    if f.cart_adds == 0 and f.unique_products_viewed >= 3:
        add("comparer", 10, "evaluating multiple SKUs without committing to cart")

    # --- browser ---
    if f.unique_products_viewed >= 2 and f.avg_product_dwell_seconds < 30 and f.cart_adds == 0:
        add("browser", 30, f"light dwell ({f.avg_product_dwell_seconds:.0f}s avg) across {f.unique_products_viewed} products, no cart activity")
    if not f.is_returning_customer and f.coupon_attempts == 0 and f.cart_adds == 0:
        add("browser", 20, "new visitor, no purchase-intent signals yet")
    if f.page_views >= 2 and f.product_views <= 3:
        add("browser", 10, "broad, shallow navigation pattern")

    return ScoreResult(scores=scores, evidence=evidence)

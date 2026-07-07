"""Turn a raw event stream into a compact, named feature vector.

This is the "evidence" layer: every number here is directly traceable
back to specific events, so downstream rules/LLM reasoning can cite
concrete facts instead of vibes.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

from .events import Session

COUPON_REFERRERS = ("coupon", "honey", "rakuten", "retailmenot", "affiliate")


@dataclass
class Features:
    session_id: str
    is_returning_customer: bool
    lifetime_orders: int
    lifetime_value: float
    days_since_last_order: int | None
    referrer: str

    page_views: int
    product_views: int
    unique_products_viewed: int
    repeat_product_views: int          # same product viewed 2+ times
    avg_product_dwell_seconds: float
    max_product_dwell_seconds: float
    viewed_reviews_or_specs: bool

    cart_adds: int
    cart_removes: int
    cart_value: float
    checkout_started: bool
    checkout_furthest_step: str | None
    exit_intent_fired: bool
    purchased: bool
    order_value: float

    coupon_attempts: int
    coupon_successes: int
    came_from_coupon_site: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_STEP_ORDER = ["checkout_start", "shipping_info", "payment_info", "review"]


def extract_features(session: Session) -> Features:
    ev = session.events
    page_views = sum(1 for e in ev if e["type"] == "page_view")
    product_views_events = [e for e in ev if e["type"] == "product_view"]
    product_ids = [e["product_id"] for e in product_views_events]
    unique_products = set(product_ids)
    repeat_views = len(product_ids) - len(unique_products)

    dwell_times = [e.get("dwell_seconds", 0) for e in product_views_events]
    avg_dwell = sum(dwell_times) / len(dwell_times) if dwell_times else 0.0
    max_dwell = max(dwell_times) if dwell_times else 0.0
    viewed_detail = any(e.get("scrolled_to_reviews") or e.get("scrolled_to_specs") for e in product_views_events)

    cart_adds = [e for e in ev if e["type"] == "add_to_cart"]
    cart_removes = [e for e in ev if e["type"] == "remove_from_cart"]
    cart_value = sum(e.get("price", 0) for e in cart_adds) - sum(e.get("price", 0) for e in cart_removes)

    checkout_started = any(e["type"] == "checkout_start" for e in ev)
    steps = [e.get("step") for e in ev if e["type"] == "checkout_step"]
    furthest_step = None
    if checkout_started:
        furthest_step = "checkout_start"
    for s in steps:
        if s in _STEP_ORDER and (furthest_step is None or _STEP_ORDER.index(s) > _STEP_ORDER.index(furthest_step)):
            furthest_step = s

    exit_intent = any(e["type"] == "exit_intent" for e in ev)
    purchase_events = [e for e in ev if e["type"] == "purchase"]
    purchased = bool(purchase_events)
    order_value = purchase_events[0].get("order_value", 0.0) if purchase_events else 0.0

    coupon_attempts_events = [e for e in ev if e["type"] == "apply_coupon_attempt"]
    coupon_attempts = len(coupon_attempts_events)
    coupon_successes = sum(1 for e in coupon_attempts_events if e.get("success"))

    referrer_lower = (session.referrer or "").lower()
    first_pv_hint = next((e.get("referrer_hint", "") for e in ev if e["type"] == "page_view"), "")
    came_from_coupon = any(k in referrer_lower or k in first_pv_hint for k in COUPON_REFERRERS)

    return Features(
        session_id=session.session_id,
        is_returning_customer=session.is_returning_customer,
        lifetime_orders=session.lifetime_orders,
        lifetime_value=session.lifetime_value,
        days_since_last_order=session.days_since_last_order,
        referrer=session.referrer,
        page_views=page_views,
        product_views=len(product_views_events),
        unique_products_viewed=len(unique_products),
        repeat_product_views=repeat_views,
        avg_product_dwell_seconds=round(avg_dwell, 1),
        max_product_dwell_seconds=max_dwell,
        viewed_reviews_or_specs=viewed_detail,
        cart_adds=len(cart_adds),
        cart_removes=len(cart_removes),
        cart_value=round(cart_value, 2),
        checkout_started=checkout_started,
        checkout_furthest_step=furthest_step,
        exit_intent_fired=exit_intent,
        purchased=purchased,
        order_value=order_value,
        coupon_attempts=coupon_attempts,
        coupon_successes=coupon_successes,
        came_from_coupon_site=came_from_coupon,
    )

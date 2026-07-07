"""Event schema + mock event-stream generation.

An event stream is a plain list of dicts (as it would arrive from a
clickstream / CDP export). We deliberately keep the schema close to what
Segment / GA4 / Shopify's `analytics.js` would actually emit, so the
feature extractor is doing real parsing work rather than reading
pre-labeled fields.

Event `type` values used:
  page_view, product_view, add_to_cart, remove_from_cart,
  apply_coupon_attempt, coupon_field_focus, checkout_start,
  checkout_step, exit_intent, purchase, search
"""

from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any


@dataclass
class Session:
    session_id: str
    customer_id: str
    is_returning_customer: bool
    lifetime_orders: int
    lifetime_value: float
    days_since_last_order: int | None
    referrer: str
    events: list[dict[str, Any]] = field(default_factory=list)


def _ts(base: datetime, minutes_offset: float) -> str:
    return (base + timedelta(minutes=minutes_offset)).isoformat()


# ---------------------------------------------------------------------------
# Archetype generators. Each produces a plausible, slightly noisy event
# stream for one of the five target personas, so the classifier has to
# actually read signal rather than match a label.
# ---------------------------------------------------------------------------

def _gen_browser(base: datetime) -> list[dict]:
    products = random.sample(range(100, 140), 4)
    events = [{"type": "page_view", "path": "/", "ts": _ts(base, 0)}]
    t = 1.0
    for i, p in enumerate(products):
        events.append({"type": "page_view", "path": f"/collections/all", "ts": _ts(base, t)})
        t += random.uniform(0.5, 1.5)
        events.append({"type": "product_view", "product_id": p, "dwell_seconds": random.randint(8, 25), "ts": _ts(base, t)})
        t += random.uniform(1, 2)
    return events


def _gen_comparer(base: datetime) -> list[dict]:
    # Repeated visits to a narrow set of similar products, long dwell,
    # revisits, spec/review scrolling.
    products = random.sample(range(200, 210), 3)
    events = [{"type": "page_view", "path": "/collections/running-shoes", "ts": _ts(base, 0)}]
    t = 1.0
    sequence = products + [products[0], products[1], products[2], products[0]]
    for p in sequence:
        events.append({
            "type": "product_view", "product_id": p,
            "dwell_seconds": random.randint(45, 120),
            "scrolled_to_reviews": True,
            "scrolled_to_specs": True,
            "ts": _ts(base, t),
        })
        t += random.uniform(2, 4)
    events.append({"type": "search", "query": "vs", "ts": _ts(base, t)})
    return events


def _gen_discount_seeker(base: datetime) -> list[dict]:
    events = [{"type": "page_view", "path": "/collections/sale", "referrer_hint": "coupon_site", "ts": _ts(base, 0)}]
    t = 1.0
    p = random.randint(300, 320)
    events.append({"type": "product_view", "product_id": p, "dwell_seconds": 30, "ts": _ts(base, t)})
    t += 2
    events.append({"type": "add_to_cart", "product_id": p, "price": 68.0, "ts": _ts(base, t)})
    t += 1
    for _ in range(3):
        events.append({"type": "coupon_field_focus", "ts": _ts(base, t)})
        t += 0.3
        events.append({"type": "apply_coupon_attempt", "code": random.choice(["SAVE10", "WELCOME15", "FIRST20", "XYZ99"]), "success": False, "ts": _ts(base, t)})
        t += 1
    events.append({"type": "checkout_start", "ts": _ts(base, t)})
    return events


def _gen_cart_abandoner(base: datetime) -> list[dict]:
    events = [{"type": "page_view", "path": "/products/trail-jacket", "ts": _ts(base, 0)}]
    t = 1.0
    p = random.randint(400, 410)
    events.append({"type": "product_view", "product_id": p, "dwell_seconds": 60, "ts": _ts(base, t)})
    t += 1.5
    events.append({"type": "add_to_cart", "product_id": p, "price": 129.0, "ts": _ts(base, t)})
    t += 1
    events.append({"type": "checkout_start", "ts": _ts(base, t)})
    t += 1
    events.append({"type": "checkout_step", "step": "shipping_info", "ts": _ts(base, t)})
    t += 2
    events.append({"type": "exit_intent", "step": "shipping_info", "ts": _ts(base, t)})
    return events


def _gen_loyal_customer(base: datetime) -> list[dict]:
    events = [{"type": "page_view", "path": "/account", "ts": _ts(base, 0)}]
    t = 1.0
    p = random.randint(500, 510)
    events.append({"type": "product_view", "product_id": p, "dwell_seconds": 15, "ts": _ts(base, t)})
    t += 1
    events.append({"type": "add_to_cart", "product_id": p, "price": 45.0, "ts": _ts(base, t)})
    t += 0.5
    events.append({"type": "checkout_start", "ts": _ts(base, t)})
    t += 1
    events.append({"type": "purchase", "order_value": 45.0, "ts": _ts(base, t)})
    return events


_GENERATORS = {
    "browser": (_gen_browser, dict(is_returning_customer=False, lifetime_orders=0, lifetime_value=0.0, days_since_last_order=None, referrer="google / organic")),
    "comparer": (_gen_comparer, dict(is_returning_customer=False, lifetime_orders=0, lifetime_value=0.0, days_since_last_order=None, referrer="google / organic")),
    "discount_seeker": (_gen_discount_seeker, dict(is_returning_customer=False, lifetime_orders=0, lifetime_value=0.0, days_since_last_order=None, referrer="honey.com / affiliate")),
    "cart_abandoner": (_gen_cart_abandoner, dict(is_returning_customer=True, lifetime_orders=1, lifetime_value=89.0, days_since_last_order=210, referrer="email / newsletter")),
    "loyal_customer": (_gen_loyal_customer, dict(is_returning_customer=True, lifetime_orders=7, lifetime_value=612.0, days_since_last_order=18, referrer="direct")),
}


def generate_mock_session(archetype: str | None = None, seed: int | None = None) -> Session:
    """Generate one plausible mock session.

    archetype: one of the keys in _GENERATORS, or None for a random pick.
    This is for demos/tests only -- it intentionally injects noise so the
    generated stream isn't a trivially-labeled giveaway.
    """
    if seed is not None:
        random.seed(seed)
    archetype = archetype or random.choice(list(_GENERATORS.keys()))
    gen_fn, profile = _GENERATORS[archetype]
    base = datetime(2026, 7, 1, 14, 0, 0)
    events = gen_fn(base)
    return Session(
        session_id=str(uuid.uuid4())[:8],
        customer_id=str(uuid.uuid4())[:8],
        events=events,
        **profile,
    )

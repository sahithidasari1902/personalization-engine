import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from engine.events import generate_mock_session
from engine.features import extract_features
from engine.rules import score_states


def test_cart_abandoner_features():
    s = generate_mock_session("cart_abandoner", seed=1)
    f = extract_features(s)
    assert f.cart_adds >= 1
    assert f.checkout_started is True
    assert f.purchased is False
    assert f.exit_intent_fired is True


def test_discount_seeker_features():
    s = generate_mock_session("discount_seeker", seed=2)
    f = extract_features(s)
    assert f.coupon_attempts >= 2
    assert f.coupon_successes == 0
    assert f.came_from_coupon_site is True


def test_loyal_customer_features():
    s = generate_mock_session("loyal_customer", seed=3)
    f = extract_features(s)
    assert f.is_returning_customer is True
    assert f.purchased is True
    assert f.lifetime_orders >= 3


def test_rule_scores_pick_right_state_for_each_archetype():
    for archetype in ["browser", "comparer", "discount_seeker", "cart_abandoner", "loyal_customer"]:
        s = generate_mock_session(archetype, seed=hash(archetype) % 1000)
        f = extract_features(s)
        scored = score_states(f)
        top = max(scored.scores, key=scored.scores.get)
        assert top == archetype, f"expected {archetype}, rules picked {top} ({scored.scores})"

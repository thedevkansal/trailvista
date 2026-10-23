"""Tests for discount codes: POST /coupons/validate, pricing, and coupons through
create-order, verify and the webhook."""
from datetime import date, datetime, timezone

import pytest

import coupons
import payments
from tests.conftest import (
    CHEAP_TREK,
    EXPENSIVE_TREK,
    ORDER_ID,
    PAYMENT_ID,
    TREK_PRICES,
    make_order,
    sign,
)
from tests.test_payments_webhook import event, payment_entity, post_webhook

PRICE_PAISE = int(TREK_PRICES[CHEAP_TREK] * 100)  # 899900


def coupon(code="WINTER10", discount_type="percent", discount_value=10, **extra):
    return {
        "id": f"coupon-{code}",
        "code": code,
        "discount_type": discount_type,
        "discount_value": discount_value,
        "expires_at": None,
        "max_uses": None,
        "times_used": 0,
        "trek_id": None,
        "active": True,
        **extra,
    }


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(payments, "_today_ist", lambda: date(2026, 10, 19))


def validate(harness, code="WINTER10", trek_id=CHEAP_TREK):
    return harness.client.post("/coupons/validate", json={"code": code, "trek_id": trek_id})


# ---------- pricing ----------


@pytest.mark.parametrize(
    "discount_type,value,expected",
    [
        ("percent", 10, 89990),
        ("percent", 12.5, 112488),  # 112487.5 rounds half up
        ("flat", 500, 50000),
        ("flat", 499.99, 49999),
        ("flat", 100000, PRICE_PAISE - 100),  # never below ₹1
        ("percent", 100, PRICE_PAISE - 100),
    ],
)
def test_discount_paise(discount_type, value, expected):
    assert coupons.discount_paise(coupon(discount_type=discount_type, discount_value=value), PRICE_PAISE) == expected


def test_rupees_keeps_whole_amounts_as_ints():
    assert coupons.rupees(899900) == 8999
    assert isinstance(coupons.rupees(899900), int)
    assert coupons.rupees(809910) == 8099.1


# ---------- validate endpoint ----------


def test_valid_percent_code(harness):
    harness.configure(coupons=[coupon()])

    resp = validate(harness)

    assert resp.status_code == 200
    assert resp.json() == {
        "valid": True,
        "code": "WINTER10",
        "original_amount": 8999,
        "discount_amount": 899.9,
        "final_amount": 8099.1,
        "currency": "INR",
    }


def test_code_is_case_and_space_insensitive(harness):
    harness.configure(coupons=[coupon(code="FLAT500", discount_type="flat", discount_value=500)])

    resp = validate(harness, code="  flat500 ")

    assert resp.status_code == 200
    assert resp.json()["final_amount"] == 8499


@pytest.mark.parametrize(
    "stored,detail",
    [
        (None, "This code isn't valid."),
        (coupon(active=False), "This code isn't valid."),
        (coupon(expires_at="2020-01-01T00:00:00+00:00"), "This code has expired."),
        (coupon(max_uses=5, times_used=5), "This code has been fully used."),
        (coupon(trek_id=EXPENSIVE_TREK), "This code isn't valid for this trek."),
    ],
    ids=["unknown", "inactive", "expired", "used-up", "other-trek"],
)
def test_unusable_codes_rejected(harness, stored, detail):
    harness.configure(coupons=[stored] if stored else [])

    resp = validate(harness)

    assert resp.status_code == 400
    assert resp.json()["detail"] == detail


def test_code_for_this_trek_and_future_expiry_accepted(harness):
    harness.configure(coupons=[coupon(trek_id=CHEAP_TREK, expires_at="2099-01-01T00:00:00Z", max_uses=5, times_used=4)])

    assert validate(harness).status_code == 200


def test_expiry_is_compared_in_utc():
    stored = coupon(expires_at="2026-10-19T12:00:00+05:30")  # 06:30 UTC
    before = datetime(2026, 10, 19, 6, 29, tzinfo=timezone.utc)
    after = datetime(2026, 10, 19, 6, 31, tzinfo=timezone.utc)

    assert coupons.check_usable(stored, CHEAP_TREK, now=before)
    with pytest.raises(coupons.CouponError):
        coupons.check_usable(stored, CHEAP_TREK, now=after)


def test_invalid_trek_rejected(harness):
    harness.configure(coupons=[coupon()])

    assert validate(harness, trek_id="not-a-trek").status_code == 400


def test_validate_requires_sign_in(harness):
    del harness.client.app.dependency_overrides[payments.get_current_user]

    resp = validate(harness)

    assert resp.status_code == 401


def test_validate_is_rate_limited_per_user(harness):
    harness.configure(coupons=[])

    statuses = [validate(harness, code=f"GUESS{i}").status_code for i in range(coupons.CHECK_LIMIT + 1)]

    assert statuses[:-1] == [400] * coupons.CHECK_LIMIT
    assert statuses[-1] == 429


# ---------- create-order ----------


def create_order(harness, **extra):
    return harness.client.post(
        "/payments/create-order",
        json={"trek_id": CHEAP_TREK, "departure_date": "2027-02-15", **extra},
    )


def test_create_order_applies_discount_on_server(harness):
    harness.configure(coupons=[coupon()])

    # Any amount the client sends is ignored.
    resp = create_order(harness, coupon_code="winter10", amount=1)

    assert resp.status_code == 200
    created = harness.razorpay.created_orders[0]
    assert created["amount"] == PRICE_PAISE - 89990
    assert created["notes"]["coupon_code"] == "WINTER10"
    assert created["notes"]["discount_paise"] == "89990"
    data = resp.json()
    assert (data["amount"], data["original_amount"], data["discount_amount"]) == (809910, 899900, 89990)
    assert data["coupon_code"] == "WINTER10"


def test_create_order_without_code_is_full_price(harness):
    resp = create_order(harness, coupon_code="  ")

    assert resp.status_code == 200
    assert harness.razorpay.created_orders[0]["amount"] == PRICE_PAISE
    assert "coupon_code" not in harness.razorpay.created_orders[0]["notes"]
    assert resp.json()["discount_amount"] == 0


def test_create_order_with_bad_code_creates_no_order(harness):
    harness.configure(coupons=[coupon(expires_at="2020-01-01T00:00:00Z")])

    resp = create_order(harness, coupon_code="WINTER10")

    assert resp.status_code == 400
    assert resp.json()["detail"] == "This code has expired."
    assert harness.razorpay.created_orders == []


def test_creating_an_order_does_not_use_the_code(harness):
    supabase = harness.configure(coupons=[coupon(max_uses=1)])

    create_order(harness, coupon_code="WINTER10")

    assert supabase.tables["coupons"][0]["times_used"] == 0


# ---------- verify and webhook ----------


def discounted_order(**notes):
    return make_order(
        amount=PRICE_PAISE - 89990,
        coupon_code="WINTER10",
        discount_paise="89990",
        departure_date="2027-02-15",
        **notes,
    )


def verify(harness, **extra):
    return harness.client.post(
        "/payments/verify",
        json={
            "razorpay_order_id": ORDER_ID,
            "razorpay_payment_id": PAYMENT_ID,
            "razorpay_signature": sign(),
            "trek_id": CHEAP_TREK,
            **extra,
        },
    )


def test_verify_accepts_discounted_order_and_records_coupon(harness):
    supabase = harness.configure(discounted_order(), coupons=[coupon(max_uses=1)])

    resp = verify(harness, amount=8099.1)

    assert resp.status_code == 200
    row = supabase.inserted[0]
    assert row["amount"] == 8099.1
    assert row["coupon_code"] == "WINTER10"
    assert row["discount_amount"] == 899.9
    assert supabase.tables["coupons"][0]["times_used"] == 1


def test_verify_counts_the_use_once(harness):
    supabase = harness.configure(discounted_order(), coupons=[coupon()])

    verify(harness)
    verify(harness)

    assert supabase.tables["coupons"][0]["times_used"] == 1


def test_verify_honours_code_used_up_after_order_was_created(harness):
    # Someone else used the last redemption between order and payment.
    supabase = harness.configure(discounted_order(), coupons=[coupon(max_uses=1, times_used=1)])

    resp = verify(harness)

    assert resp.status_code == 200
    assert supabase.inserted[0]["coupon_code"] == "WINTER10"


def test_verify_rejects_full_price_echo_for_discounted_order(harness):
    supabase = harness.configure(discounted_order(), coupons=[coupon()])

    resp = verify(harness, amount=TREK_PRICES[CHEAP_TREK])

    assert resp.status_code == 400
    assert supabase.inserted == []


@pytest.mark.parametrize(
    "order",
    [
        # Discount on the order without a code to account for it.
        make_order(amount=PRICE_PAISE - 89990, discount_paise="89990"),
        # Amount charged doesn't match the recorded discount.
        make_order(amount=100, coupon_code="WINTER10", discount_paise="89990"),
        # Discount that would take the price under ₹1.
        make_order(amount=0, coupon_code="WINTER10", discount_paise=str(PRICE_PAISE)),
        # Garbage discount.
        make_order(amount=PRICE_PAISE, coupon_code="WINTER10", discount_paise="lots"),
    ],
    ids=["no-code", "wrong-amount", "below-minimum", "garbage"],
)
def test_verify_rejects_orders_not_priced_by_create_order(harness, order):
    supabase = harness.configure(order, coupons=[coupon()])

    resp = verify(harness)

    assert resp.status_code == 400
    assert supabase.inserted == []


def test_full_price_order_records_no_coupon(harness):
    supabase = harness.configure(make_order(departure_date="2027-02-15"))

    verify(harness)

    assert supabase.inserted[0]["coupon_code"] is None
    assert supabase.inserted[0]["discount_amount"] == 0


def test_webhook_books_discounted_order(harness):
    supabase = harness.configure(discounted_order(), coupons=[coupon()])

    resp = post_webhook(harness, event(payment=payment_entity(amount=PRICE_PAISE - 89990)))

    assert resp.status_code == 200
    assert resp.json()["created"] is True
    assert supabase.inserted[0]["amount"] == 8099.1
    assert supabase.inserted[0]["coupon_code"] == "WINTER10"
    assert supabase.tables["coupons"][0]["times_used"] == 1


def test_webhook_rejects_payment_short_of_discounted_amount(harness):
    supabase = harness.configure(discounted_order(), coupons=[coupon()])

    resp = post_webhook(harness, event(payment=payment_entity(amount=PRICE_PAISE - 90000)))

    assert resp.json()["status"] == "rejected"
    assert supabase.inserted == []


def test_create_order_shares_the_code_guessing_limit(harness):
    harness.configure(coupons=[])

    statuses = [create_order(harness, coupon_code=f"GUESS{i}").status_code for i in range(coupons.CHECK_LIMIT + 1)]

    assert statuses[:-1] == [400] * coupons.CHECK_LIMIT
    assert statuses[-1] == 429
    assert harness.razorpay.created_orders == []

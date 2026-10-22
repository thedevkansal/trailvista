"""Tests for POST /payments/create-order."""
from datetime import date

import pytest

import payments
from tests.conftest import CHEAP_TREK, TREK_PRICES, USER_ID, make_departure

DEPARTURE = "2027-02-15"


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(payments, "_today_ist", lambda: date(2026, 10, 19))


def order_body(**extra):
    return {"trek_id": CHEAP_TREK, "departure_date": DEPARTURE, **extra}


def test_invalid_trek_rejected(harness):
    resp = harness.client.post("/payments/create-order", json=order_body(trek_id="not-a-trek"))

    assert resp.status_code == 400
    assert harness.razorpay.created_orders == []


def test_amount_comes_from_server_price_and_currency_forced_to_inr(harness):
    resp = harness.client.post("/payments/create-order", json=order_body(currency="USD"))

    assert resp.status_code == 200
    created = harness.razorpay.created_orders[0]
    assert created["currency"] == "INR"
    assert created["amount"] == int(TREK_PRICES[CHEAP_TREK] * 100)
    assert resp.json()["currency"] == "INR"
    assert resp.json()["amount"] == created["amount"]


def test_notes_bind_trek_and_user(harness):
    harness.client.post("/payments/create-order", json=order_body())

    assert harness.razorpay.created_orders[0]["notes"] == {
        "trek_id": CHEAP_TREK,
        "user_id": USER_ID,
        "departure_date": DEPARTURE,
    }


def test_departure_date_stored_in_notes(harness):
    resp = harness.client.post(
        "/payments/create-order", json={"trek_id": CHEAP_TREK, "departure_date": "2027-02-15"}
    )

    assert resp.status_code == 200
    assert harness.razorpay.created_orders[0]["notes"] == {
        "trek_id": CHEAP_TREK,
        "user_id": USER_ID,
        "departure_date": "2027-02-15",
    }


def test_past_departure_date_rejected(harness):
    resp = harness.client.post(
        "/payments/create-order", json={"trek_id": CHEAP_TREK, "departure_date": "2026-02-15"}
    )

    assert resp.status_code == 400
    assert resp.json()["detail"] == "This departure date has already passed."
    assert harness.razorpay.created_orders == []


def test_yesterday_rejected_today_allowed(harness):
    yesterday = harness.client.post(
        "/payments/create-order", json={"trek_id": CHEAP_TREK, "departure_date": "2026-10-18"}
    )
    today = harness.client.post(
        "/payments/create-order", json={"trek_id": CHEAP_TREK, "departure_date": "2026-10-19"}
    )

    assert yesterday.status_code == 400
    assert today.status_code == 200


def test_today_ist_uses_india_time(monkeypatch):
    # 20:00 UTC on 18 Oct is already 19 Oct in India.
    real = payments.datetime

    class FakeDatetime(real):
        @classmethod
        def now(cls, tz=None):
            return real(2026, 10, 18, 20, 0, tzinfo=payments.timezone.utc).astimezone(tz)

    monkeypatch.setattr(payments, "datetime", FakeDatetime)
    assert payments._today_ist() == date(2026, 10, 19)


@pytest.mark.parametrize("departure_date", [None, "", "   "])
def test_departure_date_required(harness, departure_date):
    resp = harness.client.post("/payments/create-order", json=order_body(departure_date=departure_date))

    assert resp.status_code == 400
    assert resp.json()["detail"] == "Choose a departure date."
    assert harness.razorpay.created_orders == []


def test_garbage_departure_date_rejected(harness):
    resp = harness.client.post("/payments/create-order", json=order_body(departure_date="next tuesday"))

    assert resp.status_code == 400
    assert resp.json()["detail"] == "Invalid departure date."


def test_unlisted_departure_rejected(harness):
    resp = harness.client.post("/payments/create-order", json=order_body(departure_date="2027-12-31"))

    assert resp.status_code == 400
    assert resp.json()["detail"] == "This departure isn't open for booking."
    assert harness.razorpay.created_orders == []


def test_departure_of_another_trek_rejected(harness):
    harness.configure(departures=[make_departure(DEPARTURE, trek_id="brahmatal-trek")])

    resp = harness.client.post("/payments/create-order", json=order_body())

    assert resp.status_code == 400
    assert harness.razorpay.created_orders == []


def test_sold_out_departure_rejected(harness):
    harness.configure(departures=[make_departure(DEPARTURE, capacity=12, seats_booked=12)])

    resp = harness.client.post("/payments/create-order", json=order_body())

    assert resp.status_code == 409
    assert resp.json()["detail"] == "This departure is sold out."
    assert harness.razorpay.created_orders == []


def test_last_seat_can_be_ordered_without_taking_it(harness):
    supabase = harness.configure(departures=[make_departure(DEPARTURE, capacity=12, seats_booked=11)])

    resp = harness.client.post("/payments/create-order", json=order_body())

    assert resp.status_code == 200
    # Creating an order never holds a seat; only a verified payment does.
    assert supabase.departure(DEPARTURE)["seats_booked"] == 11


def test_seat_lookup_failure_returns_502(harness, monkeypatch):
    from tests.conftest import FakeResponse

    monkeypatch.setattr(payments.requests, "get", lambda *a, **kw: FakeResponse(500, {"message": "down"}))

    resp = harness.client.post("/payments/create-order", json=order_body())

    assert resp.status_code == 502
    assert harness.razorpay.created_orders == []


def test_seats_left_never_negative():
    assert payments.seats_left({"capacity": 10, "seats_booked": 3}) == 7
    assert payments.seats_left({"capacity": 5, "seats_booked": 9}) == 0

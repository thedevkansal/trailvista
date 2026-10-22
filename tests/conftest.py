"""Shared fixtures for backend tests: mocked Razorpay client and Supabase PostgREST.

Run: pip install -r backend/requirements.txt -r backend/requirements-dev.txt && pytest tests/
"""
import hashlib
import hmac
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import admin  # noqa: E402
import coupons  # noqa: E402
import payments  # noqa: E402
from trek_prices import TREK_PRICES  # noqa: E402

KEY_SECRET = "test_razorpay_secret"
WEBHOOK_SECRET = "test_webhook_secret"
USER_ID = "11111111-1111-1111-1111-111111111111"
OTHER_USER_ID = "22222222-2222-2222-2222-222222222222"
USER_EMAIL = "owner@example.com"
CHEAP_TREK = "kedarkantha-trek"
EXPENSIVE_TREK = "stok-kangri-expedition"
ORDER_ID = "order_test123"
PAYMENT_ID = "pay_test123"


def sign(order_id: str = ORDER_ID, payment_id: str = PAYMENT_ID) -> str:
    return hmac.new(
        KEY_SECRET.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256
    ).hexdigest()


def make_order(trek_id=CHEAP_TREK, user_id=USER_ID, amount=None, currency="INR", **notes):
    return {
        "id": ORDER_ID,
        "amount": int(TREK_PRICES[trek_id] * 100) if amount is None else amount,
        "currency": currency,
        "notes": {"trek_id": trek_id, "user_id": user_id, **notes},
    }


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.text = str(payload)

    def json(self):
        return self._payload


class FakeRazorpay:
    def __init__(self, order=None):
        self.created_orders = []
        self.fetched_orders = []
        self._order = order
        parent = self

        class Orders:
            def create(self, data):
                parent.created_orders.append(data)
                return {"id": ORDER_ID, **data}

            def fetch(self, order_id):
                parent.fetched_orders.append(order_id)
                assert order_id == ORDER_ID
                return parent._order

        class Payments:
            def fetch(self, payment_id):
                return {"email": "razorpay-fallback@example.com", "notes": {}}

        self.order = Orders()
        self.payment = Payments()


# Departures the fake seat inventory knows about for CHEAP_TREK (20 seats each).
DEPARTURE_DATES = ("2026-02-15", "2026-03-01", "2026-10-19", "2027-02-15")


def make_departure(departure_date, trek_id=CHEAP_TREK, capacity=20, seats_booked=0):
    return {
        "id": f"dep-{trek_id}-{departure_date}",
        "trek_id": trek_id,
        "departure_date": departure_date,
        "capacity": capacity,
        "seats_booked": seats_booked,
    }


def _matches(row, key, condition):
    op, _, value = condition.partition(".")
    actual = row.get(key)
    if op == "eq":
        return actual is not None and str(actual) == value
    if op == "gte":
        return actual is not None and str(actual) >= value
    if op == "lte":
        return actual is not None and str(actual) <= value
    if op == "in":
        return str(actual) in value.strip("()").split(",")
    if op == "is":
        return actual is None if value == "null" else str(actual).lower() == value
    raise AssertionError(f"unsupported filter {key}={condition}")


class FakeSupabase:
    """Stands in for requests.get/post/patch/delete against Supabase PostgREST.

    Keeps rows per table, understands the filters the backend uses, and runs
    record_paid_booking with the same rules as the SQL function: idempotent on
    razorpay_payment_id and taking a seat only while one is left."""

    UNIQUE = {
        "bookings": ("razorpay_payment_id",),
        "departures": ("trek_id", "departure_date"),
        "coupons": ("code",),
    }

    def __init__(self, existing=None, departures=None, coupons=None, profiles=None):
        if departures is None:
            departures = [make_departure(d) for d in DEPARTURE_DATES]
        self.tables = {
            "bookings": [existing] if existing else [],
            "departures": [dict(d) for d in departures],
            "coupons": [dict(c) for c in coupons or []],
            "profiles": [dict(p) for p in profiles or []],
        }
        self.inserted = []
        self.requests = []
        self.accounts = {USER_ID: {"id": USER_ID, "email": USER_EMAIL, "user_metadata": {"full_name": "Owner"}}}

    @property
    def rows(self):
        return self.tables["bookings"]

    def departure(self, departure_date, trek_id=CHEAP_TREK):
        return next(
            d for d in self.tables["departures"]
            if d["trek_id"] == trek_id and d["departure_date"] == departure_date
        )

    def _table(self, url):
        assert "/rest/v1/" in url, url
        name = url.split("/rest/v1/", 1)[1]
        assert name in self.tables or name.startswith("rpc/"), name
        return name

    @staticmethod
    def _hit(row, params):
        conditions = []
        for key, value in (params or {}).items():
            if key in ("select", "limit", "offset", "order"):
                continue
            if key == "and":  # and=(col.op.value,col.op.value)
                conditions += [c.split(".", 1) for c in value.strip("()").split(",")]
            else:
                conditions.append((key, value))
        return all(_matches(row, k, v) for k, v in conditions)

    def _select(self, table, params):
        params = dict(params or {})
        rows = [r for r in self.tables[table] if self._hit(r, params)]
        if "order" in params:
            column, _, direction = params["order"].partition(".")
            rows.sort(key=lambda r: str(r.get(column) or ""), reverse=direction == "desc")
        rows = rows[int(params.get("offset", 0)):]
        if "limit" in params:
            rows = rows[: int(params["limit"])]
        return [dict(r) for r in rows]

    def get(self, url, params=None, headers=None, timeout=None):
        self.requests.append(("GET", url, params))
        if "/auth/v1/admin/users/" in url:
            account = self.accounts.get(url.rsplit("/", 1)[-1])
            return FakeResponse(200, account) if account else FakeResponse(404, {"msg": "User not found"})
        return FakeResponse(200, self._select(self._table(url), params))

    def _conflicts(self, table, row, ignore=None):
        keys = self.UNIQUE.get(table, ())
        return bool(keys) and any(
            r is not ignore and all(r.get(k) == row.get(k) for k in keys) for r in self.tables[table]
        )

    def post(self, url, headers=None, json=None, timeout=None, params=None):
        self.requests.append(("POST", url, json))
        table = self._table(url)
        if table == "rpc/record_paid_booking":
            return self._record_paid_booking(json)
        if self._conflicts(table, json):
            return FakeResponse(409, {"code": "23505", "message": "duplicate key"})
        row = {"id": f"{table}-{len(self.tables[table]) + 1}", "created_at": "2026-10-19T00:00:00Z", **json}
        self.tables[table].append(row)
        return FakeResponse(201, [dict(row)])

    def patch(self, url, params=None, headers=None, json=None, timeout=None):
        self.requests.append(("PATCH", url, json))
        table = self._table(url)
        updated = []
        for row in self.tables[table]:
            if not self._hit(row, params):
                continue
            candidate = {**row, **json}
            if table == "departures" and candidate["seats_booked"] > candidate["capacity"]:
                return FakeResponse(400, {"code": "23514", "message": "violates check constraint"})
            if self._conflicts(table, candidate, ignore=row):
                return FakeResponse(409, {"code": "23505", "message": "duplicate key"})
            row.update(json)
            updated.append(dict(row))
        return FakeResponse(200, updated)

    def delete(self, url, params=None, headers=None, timeout=None):
        self.requests.append(("DELETE", url, params))
        table = self._table(url)
        removed = [r for r in self.tables[table] if self._hit(r, params)]
        self.tables[table] = [r for r in self.tables[table] if not self._hit(r, params)]
        return FakeResponse(200, removed)

    def _record_paid_booking(self, args):
        existing = next((r for r in self.rows if r["razorpay_payment_id"] == args["p_payment_id"]), None)
        if existing:
            return FakeResponse(200, {"booking": dict(existing), "created": False})

        status = "confirmed"
        if args.get("p_departure_date"):
            departure = next(
                (
                    d for d in self.tables["departures"]
                    if d["trek_id"] == args["p_trek_id"] and d["departure_date"] == args["p_departure_date"]
                ),
                None,
            )
            if departure and departure["seats_booked"] < departure["capacity"]:
                departure["seats_booked"] += 1
            else:
                status = "overbooked"

        booking = {
            "user_id": args["p_user_id"],
            "trek_id": args["p_trek_id"],
            "amount": args["p_amount"],
            "currency": args["p_currency"],
            "razorpay_order_id": args["p_order_id"],
            "razorpay_payment_id": args["p_payment_id"],
            "departure_date": args.get("p_departure_date"),
            "payment_status": "paid",
            "booking_status": status,
        }
        for key in ("p_coupon_code", "p_discount_amount"):
            if key in args:
                booking[key[2:]] = args[key]
        if booking.get("coupon_code"):
            coupon = next(c for c in self.tables["coupons"] if c["code"] == booking["coupon_code"])
            coupon["times_used"] = coupon.get("times_used", 0) + 1
        row = {"id": f"booking-{len(self.rows) + 1}", "created_at": "2026-10-19T00:00:00Z", **booking}
        self.rows.append(row)
        self.inserted.append(booking)
        return FakeResponse(200, {"booking": dict(row), "created": True})


class Harness:
    def __init__(self, monkeypatch):
        self._monkeypatch = monkeypatch
        self.sent_emails = []
        coupons._check_hits.clear()
        self.razorpay = FakeRazorpay()
        self.supabase = FakeSupabase()

        monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_key")
        monkeypatch.setenv("RAZORPAY_KEY_SECRET", KEY_SECRET)
        monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", WEBHOOK_SECRET)
        monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service_role_test")
        monkeypatch.setattr(
            payments,
            "send_booking_confirmation_email",
            lambda to, details: self.sent_emails.append((to, details)) or True,
        )
        monkeypatch.setattr(payments, "get_razorpay_client", lambda: self.razorpay)
        monkeypatch.setattr(payments.requests, "get", lambda *a, **kw: self.supabase.get(*a, **kw))
        monkeypatch.setattr(payments.requests, "post", lambda *a, **kw: self.supabase.post(*a, **kw))
        monkeypatch.setattr(payments.requests, "patch", lambda *a, **kw: self.supabase.patch(*a, **kw))
        monkeypatch.setattr(payments.requests, "delete", lambda *a, **kw: self.supabase.delete(*a, **kw))

        app = FastAPI()
        app.include_router(payments.payments_router)
        app.include_router(coupons.coupons_router)
        app.include_router(admin.admin_router)
        app.dependency_overrides[payments.get_current_user] = lambda: {
            "id": USER_ID,
            "email": USER_EMAIL,
            "user_metadata": {"full_name": "Owner"},
        }
        self.client = TestClient(app)

    def configure(self, order=None, existing=None, **tables):
        self.razorpay._order = order
        self.supabase = FakeSupabase(existing=existing, **tables)
        return self.supabase

    @property
    def email_recipients(self):
        return [to for to, _ in self.sent_emails]


@pytest.fixture
def harness(monkeypatch):
    return Harness(monkeypatch)

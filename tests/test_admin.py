"""Tests for /admin: role check, bookings list, departures and coupons."""
from datetime import date, datetime

import pytest

import admin
import payments
from tests.conftest import CHEAP_TREK, EXPENSIVE_TREK, OTHER_USER_ID, USER_ID, FakeResponse, make_departure

ADMIN_PROFILE = {"id": USER_ID, "full_name": "Owner", "phone": "+91 98765 43210", "role": "admin"}
DEP_ID = "5f0c7c1e-0000-4000-8000-000000000001"
COUPON_ID = "5f0c7c1e-0000-4000-8000-0000000000c1"


def booking(n, **extra):
    return {
        "id": f"booking-{n}",
        "user_id": USER_ID,
        "trek_id": CHEAP_TREK,
        "amount": 8999,
        "currency": "INR",
        "razorpay_payment_id": f"pay_{n}",
        "payment_status": "paid",
        "booking_status": "confirmed",
        "departure_date": "2027-02-15",
        "coupon_code": None,
        "created_at": f"2026-10-{10 + n:02d}T00:00:00Z",
        **extra,
    }


def stored_coupon(**extra):
    return {
        "id": COUPON_ID,
        "code": "WINTER10",
        "discount_type": "percent",
        "discount_value": 10,
        "expires_at": None,
        "max_uses": None,
        "times_used": 0,
        "trek_id": None,
        "active": True,
        "created_at": "2026-10-01T00:00:00Z",
        **extra,
    }


@pytest.fixture
def admin_harness(harness):
    harness.configure(
        departures=[{**make_departure("2027-02-15", seats_booked=6), "id": DEP_ID}],
        coupons=[stored_coupon()],
        profiles=[ADMIN_PROFILE],
    )
    return harness


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    real = admin.datetime

    class FakeDatetime(real):
        @classmethod
        def now(cls, tz=None):
            return real(2026, 10, 19, 12, 0, tzinfo=admin.IST).astimezone(tz)

    monkeypatch.setattr(admin, "datetime", FakeDatetime)


# ---------------------------------------------------------------- access


ADMIN_ROUTES = [
    ("get", "/admin/bookings", None),
    ("get", "/admin/departures", None),
    ("post", "/admin/departures", {"trek_id": CHEAP_TREK, "departure_date": "2027-04-01", "capacity": 10}),
    ("patch", f"/admin/departures/{DEP_ID}", {"capacity": 30}),
    ("get", "/admin/coupons", None),
    ("post", "/admin/coupons", {"code": "NEW", "discount_type": "flat", "discount_value": 100}),
    ("patch", f"/admin/coupons/{COUPON_ID}", {"active": False}),
    ("delete", f"/admin/coupons/{COUPON_ID}", None),
]


def call(harness, method, path, body=None):
    kwargs = {"json": body} if body is not None else {}
    return getattr(harness.client, method)(path, **kwargs)


@pytest.mark.parametrize("method,path,body", ADMIN_ROUTES)
@pytest.mark.parametrize(
    "profiles",
    [[], [{**ADMIN_PROFILE, "role": "user"}], [{**ADMIN_PROFILE, "id": OTHER_USER_ID}]],
    ids=["no-profile", "user-role", "someone-elses-admin-profile"],
)
def test_non_admins_get_403_and_change_nothing(harness, method, path, body, profiles):
    supabase = harness.configure(
        departures=[{**make_departure("2027-02-15"), "id": DEP_ID}], coupons=[stored_coupon()], profiles=profiles
    )

    resp = call(harness, method, path, body)

    assert resp.status_code == 403
    assert all(m == "GET" and url.endswith("/profiles") for m, url, _ in supabase.requests)
    assert supabase.tables["coupons"] == [stored_coupon()]


@pytest.mark.parametrize("method,path,body", ADMIN_ROUTES)
def test_signed_out_gets_401(harness, method, path, body):
    del harness.client.app.dependency_overrides[payments.get_current_user]

    assert call(harness, method, path, body).status_code == 401


def test_role_is_read_with_service_role_for_the_session_user(admin_harness):
    seen = []
    real_get = payments.requests.get

    def spy(url, params=None, headers=None, timeout=None):
        if url.endswith("/profiles"):
            seen.append((params, headers))
        return real_get(url, params=params, headers=headers, timeout=timeout)

    payments.requests.get = spy
    try:
        admin_harness.client.get("/admin/coupons")
    finally:
        payments.requests.get = real_get

    params, headers = seen[0]
    assert params["id"] == f"eq.{USER_ID}"
    assert headers["Authorization"] == "Bearer service_role_test"


def test_role_lookup_failure_is_502_not_access(admin_harness, monkeypatch):
    monkeypatch.setattr(payments.requests, "get", lambda *a, **kw: FakeResponse(500, {"message": "down"}))

    assert admin_harness.client.get("/admin/coupons").status_code == 502


# -------------------------------------------------------------- bookings


def test_bookings_list_newest_first_with_customer(admin_harness):
    admin_harness.supabase.tables["bookings"] = [booking(1), booking(2, user_id=OTHER_USER_ID)]

    resp = admin_harness.client.get("/admin/bookings")

    assert resp.status_code == 200
    rows = resp.json()["bookings"]
    assert [b["id"] for b in rows] == ["booking-2", "booking-1"]
    assert rows[1]["customer"] == {"full_name": "Owner", "phone": "+91 98765 43210"}
    assert rows[0]["customer"] == {"full_name": None, "phone": None}


def test_bookings_filters(admin_harness):
    admin_harness.supabase.tables["bookings"] = [
        booking(1),
        booking(2, trek_id=EXPENSIVE_TREK),
        booking(3, booking_status="overbooked"),
        booking(4, coupon_code="WINTER10"),
        booking(5, departure_date="2027-06-01"),
    ]

    def ids(**params):
        resp = admin_harness.client.get("/admin/bookings", params=params)
        assert resp.status_code == 200, resp.text
        return sorted(b["id"] for b in resp.json()["bookings"])

    assert ids(trek_id=EXPENSIVE_TREK) == ["booking-2"]
    assert ids(booking_status="overbooked") == ["booking-3"]
    assert ids(coupon_code="winter10") == ["booking-4"]
    assert ids(departure_from="2027-03-01") == ["booking-5"]
    assert ids(departure_to="2027-03-01") == ["booking-1", "booking-2", "booking-3", "booking-4"]
    assert ids(departure_from="2027-05-01", departure_to="2027-07-01") == ["booking-5"]
    assert ids(limit=2) == ["booking-4", "booking-5"]


@pytest.mark.parametrize(
    "params",
    [{"trek_id": "nope"}, {"booking_status": "lost"}, {"departure_from": "soon"}, {"coupon_code": "a,b"}, {"limit": 0}],
)
def test_bookings_bad_filters_rejected(admin_harness, params):
    assert admin_harness.client.get("/admin/bookings", params=params).status_code in (400, 422)


# ------------------------------------------------------------ departures


def test_departures_list_upcoming_with_seats_left(admin_harness):
    admin_harness.supabase.tables["departures"].append(make_departure("2026-01-10"))

    resp = admin_harness.client.get("/admin/departures")

    assert resp.status_code == 200
    [dep] = resp.json()["departures"]
    assert dep["departure_date"] == "2027-02-15"
    assert dep["seats_left"] == 14

    past = admin_harness.client.get("/admin/departures", params={"include_past": True}).json()["departures"]
    assert [d["departure_date"] for d in past] == ["2026-01-10", "2027-02-15"]


def test_add_departure(admin_harness):
    resp = admin_harness.client.post(
        "/admin/departures", json={"trek_id": EXPENSIVE_TREK, "departure_date": "2027-09-01", "capacity": 12}
    )

    assert resp.status_code == 201
    assert resp.json()["seats_left"] == 12
    assert admin_harness.supabase.departure("2027-09-01", trek_id=EXPENSIVE_TREK)["capacity"] == 12


def test_add_duplicate_departure_is_409(admin_harness):
    resp = admin_harness.client.post(
        "/admin/departures", json={"trek_id": CHEAP_TREK, "departure_date": "2027-02-15", "capacity": 12}
    )

    assert resp.status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"trek_id": "nope", "departure_date": "2027-09-01", "capacity": 12},
        {"trek_id": CHEAP_TREK, "departure_date": "someday", "capacity": 12},
        {"trek_id": CHEAP_TREK, "departure_date": "2027-09-01", "capacity": -1},
        {"trek_id": CHEAP_TREK, "departure_date": "2027-09-01", "capacity": 5000},
    ],
)
def test_add_departure_validation(admin_harness, body):
    assert admin_harness.client.post("/admin/departures", json=body).status_code == 422


def test_edit_capacity(admin_harness):
    resp = admin_harness.client.patch(f"/admin/departures/{DEP_ID}", json={"capacity": 8})

    assert resp.status_code == 200
    assert resp.json()["capacity"] == 8
    assert resp.json()["seats_left"] == 2
    assert admin_harness.supabase.departure("2027-02-15")["capacity"] == 8


def test_capacity_below_seats_booked_rejected(admin_harness):
    resp = admin_harness.client.patch(f"/admin/departures/{DEP_ID}", json={"capacity": 5})

    assert resp.status_code == 400
    assert "6 seats already booked" in resp.json()["detail"]
    assert admin_harness.supabase.departure("2027-02-15")["capacity"] == 20


def test_capacity_race_with_a_booking_is_409(admin_harness, monkeypatch):
    # Check passes, then a booking takes a seat before the update lands.
    real_get = payments.requests.get

    def get_then_book(url, **kw):
        resp = real_get(url, **kw)
        if url.endswith("/departures"):
            admin_harness.supabase.departure("2027-02-15")["seats_booked"] = 7
        return resp

    monkeypatch.setattr(payments.requests, "get", get_then_book)

    resp = admin_harness.client.patch(f"/admin/departures/{DEP_ID}", json={"capacity": 6})

    assert resp.status_code == 409


def test_edit_unknown_departure_404(admin_harness):
    resp = admin_harness.client.patch(
        "/admin/departures/00000000-0000-4000-8000-000000000000", json={"capacity": 8}
    )

    assert resp.status_code == 404


def test_departure_id_must_be_uuid(admin_harness):
    assert admin_harness.client.patch("/admin/departures/1;drop", json={"capacity": 8}).status_code == 422


# --------------------------------------------------------------- coupons


def test_list_coupons(admin_harness):
    resp = admin_harness.client.get("/admin/coupons")

    assert resp.status_code == 200
    assert [c["code"] for c in resp.json()["coupons"]] == ["WINTER10"]


def test_create_coupon_normalizes_code_and_expiry(admin_harness):
    resp = admin_harness.client.post(
        "/admin/coupons",
        json={
            "code": " monsoon-25 ",
            "discount_type": "flat",
            "discount_value": 2500,
            "expires_at": "2027-06-30",
            "max_uses": 50,
            "trek_id": CHEAP_TREK,
        },
    )

    assert resp.status_code == 201, resp.text
    row = admin_harness.supabase.tables["coupons"][-1]
    assert row["code"] == "MONSOON-25"
    # A date means through the end of that day in India.
    assert datetime.fromisoformat(row["expires_at"]) == datetime(2027, 6, 30, 23, 59, 59, tzinfo=admin.IST)
    assert (row["max_uses"], row["trek_id"], row["active"]) == (50, CHEAP_TREK, True)


def test_create_duplicate_coupon_409(admin_harness):
    resp = admin_harness.client.post(
        "/admin/coupons", json={"code": "winter10", "discount_type": "percent", "discount_value": 5}
    )

    assert resp.status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"code": "X", "discount_type": "flat", "discount_value": 100},
        {"code": "HAS SPACE", "discount_type": "flat", "discount_value": 100},
        {"code": "BIG", "discount_type": "percent", "discount_value": 101},
        {"code": "ZERO", "discount_type": "flat", "discount_value": 0},
        {"code": "FREE", "discount_type": "free", "discount_value": 10},
        {"code": "TREK", "discount_type": "flat", "discount_value": 10, "trek_id": "nope"},
        {"code": "WHEN", "discount_type": "flat", "discount_value": 10, "expires_at": "tomorrow"},
        {"code": "MANY", "discount_type": "flat", "discount_value": 10, "max_uses": 0},
    ],
)
def test_create_coupon_validation(admin_harness, body):
    assert admin_harness.client.post("/admin/coupons", json=body).status_code == 422
    assert len(admin_harness.supabase.tables["coupons"]) == 1


def test_update_coupon_only_sent_fields(admin_harness):
    resp = admin_harness.client.patch(f"/admin/coupons/{COUPON_ID}", json={"active": False, "max_uses": 3})

    assert resp.status_code == 200
    row = admin_harness.supabase.tables["coupons"][0]
    assert (row["active"], row["max_uses"], row["discount_value"], row["code"]) == (False, 3, 10, "WINTER10")


def test_update_coupon_can_clear_limits(admin_harness):
    admin_harness.supabase.tables["coupons"][0].update(max_uses=5, expires_at="2027-01-01T00:00:00Z", trek_id=CHEAP_TREK)

    resp = admin_harness.client.patch(
        f"/admin/coupons/{COUPON_ID}", json={"max_uses": None, "expires_at": None, "trek_id": None}
    )

    assert resp.status_code == 200
    row = admin_harness.supabase.tables["coupons"][0]
    assert (row["max_uses"], row["expires_at"], row["trek_id"]) == (None, None, None)


def test_update_coupon_cannot_make_percent_over_100(admin_harness):
    resp = admin_harness.client.patch(f"/admin/coupons/{COUPON_ID}", json={"discount_value": 150})

    assert resp.status_code == 400
    assert admin_harness.supabase.tables["coupons"][0]["discount_value"] == 10


def test_switching_to_flat_allows_bigger_values(admin_harness):
    resp = admin_harness.client.patch(
        f"/admin/coupons/{COUPON_ID}", json={"discount_type": "flat", "discount_value": 1500}
    )

    assert resp.status_code == 200


@pytest.mark.parametrize("body", [{}, {"active": None}, {"discount_type": None}])
def test_update_coupon_rejects_empty_changes(admin_harness, body):
    assert admin_harness.client.patch(f"/admin/coupons/{COUPON_ID}", json=body).status_code == 400


def test_update_unknown_coupon_404(admin_harness):
    resp = admin_harness.client.patch("/admin/coupons/00000000-0000-4000-8000-000000000000", json={"active": False})

    assert resp.status_code == 404


def test_delete_coupon(admin_harness):
    resp = admin_harness.client.delete(f"/admin/coupons/{COUPON_ID}")

    assert resp.status_code == 204
    assert admin_harness.supabase.tables["coupons"] == []
    assert admin_harness.client.delete(f"/admin/coupons/{COUPON_ID}").status_code == 404


def test_expiry_timestamp_keeps_explicit_offsets():
    assert admin._expiry_timestamp("2027-01-01T10:00:00Z") == "2027-01-01T10:00:00+00:00"
    assert admin._expiry_timestamp("2027-01-01T10:00:00") == "2027-01-01T10:00:00+05:30"
    assert admin._expiry_timestamp("") is None
    assert date.fromisoformat(admin._expiry_timestamp("2027-01-01")[:10]) == date(2027, 1, 1)

"""Admin dashboard API: bookings, departure capacity and discount codes.

Every route needs a valid Supabase session whose profiles.role is 'admin'.
The role is read with the service role key on the server, so nothing the
browser sends can grant it."""
import logging
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal, Optional
from uuid import UUID

import requests
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator, model_validator

from supabase_rest import db_headers, get_current_user, log_error, rest_url
from trek_prices import TREK_PRICES

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))
COUPON_CODE_RE = re.compile(r"^[A-Z0-9_-]{3,32}$")
BOOKING_STATUSES = ("confirmed", "overbooked", "pending", "cancelled", "refunded")
PAYMENT_STATUSES = ("paid", "pending", "failed", "refunded")
MAX_CAPACITY = 500


def _supabase(method: str, table: str, *, params=None, json=None, operation: str) -> requests.Response:
    """Call PostgREST with the service role. Network errors and server errors
    become 502; client errors are returned for the caller to map."""
    kwargs: dict[str, Any] = {"params": params, "headers": db_headers(), "timeout": 15}
    if json is not None:
        kwargs["json"] = json
    try:
        response = getattr(requests, method)(rest_url(table), **kwargs)
    except requests.RequestException as exc:
        logger.error("admin %s network error: %s", operation, exc)
        raise HTTPException(status_code=502, detail="Database is unavailable.") from exc
    if response.status_code >= 500 or response.status_code in (401, 403, 404):
        log_error(f"admin {operation}", response)
        raise HTTPException(status_code=502, detail="Database is unavailable.")
    return response


def _rows(response: requests.Response, operation: str) -> list[dict[str, Any]]:
    if response.status_code >= 400:
        log_error(f"admin {operation}", response)
        raise HTTPException(status_code=502, detail="Database is unavailable.")
    rows = response.json()
    return rows if isinstance(rows, list) else []


def require_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    response = _supabase(
        "get",
        "profiles",
        params={"id": f"eq.{user['id']}", "select": "role", "limit": "1"},
        operation="role_lookup",
    )
    rows = _rows(response, "role_lookup")
    if not rows or rows[0].get("role") != "admin":
        logger.warning("admin: denied user_id=%s", user["id"])
        raise HTTPException(status_code=403, detail="Admin access required.")
    return user


admin_router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def _iso_date(value: Optional[str], name: str) -> Optional[str]:
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid {name}.") from exc


# ---------------------------------------------------------------- bookings


@admin_router.get("/bookings")
def list_bookings(
    trek_id: Optional[str] = None,
    booking_status: Optional[Literal[BOOKING_STATUSES]] = None,
    payment_status: Optional[Literal[PAYMENT_STATUSES]] = None,
    coupon_code: Optional[str] = Query(None, max_length=32),
    departure_from: Optional[str] = None,
    departure_to: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    if trek_id and trek_id not in TREK_PRICES:
        raise HTTPException(status_code=400, detail="Invalid trek.")
    params: dict[str, Any] = {
        "select": "*",
        "order": "created_at.desc",
        "limit": str(limit),
        "offset": str(offset),
    }
    if trek_id:
        params["trek_id"] = f"eq.{trek_id}"
    if booking_status:
        params["booking_status"] = f"eq.{booking_status}"
    if payment_status:
        params["payment_status"] = f"eq.{payment_status}"
    if coupon_code and coupon_code.strip():
        code = coupon_code.strip().upper()
        if not COUPON_CODE_RE.match(code):
            raise HTTPException(status_code=400, detail="Invalid coupon code.")
        params["coupon_code"] = f"eq.{code}"
    start, end = _iso_date(departure_from, "departure_from"), _iso_date(departure_to, "departure_to")
    # Two filters on one column need PostgREST's and=(...) form.
    if start and end:
        params["and"] = f"(departure_date.gte.{start},departure_date.lte.{end})"
    elif start:
        params["departure_date"] = f"gte.{start}"
    elif end:
        params["departure_date"] = f"lte.{end}"

    bookings = _rows(_supabase("get", "bookings", params=params, operation="bookings_list"), "bookings_list")

    # Names and phones for the people who booked (bookings only hold user_id).
    user_ids = sorted({b["user_id"] for b in bookings if b.get("user_id")})
    customers: dict[str, dict[str, Any]] = {}
    if user_ids:
        profiles = _rows(
            _supabase(
                "get",
                "profiles",
                params={"id": f"in.({','.join(user_ids)})", "select": "id,full_name,phone"},
                operation="profiles_lookup",
            ),
            "profiles_lookup",
        )
        customers = {p["id"]: {"full_name": p.get("full_name"), "phone": p.get("phone")} for p in profiles}
    for booking in bookings:
        booking["customer"] = customers.get(booking.get("user_id"), {"full_name": None, "phone": None})
    return {"bookings": bookings, "limit": limit, "offset": offset}


# -------------------------------------------------------------- departures


def _with_seats_left(departure: dict[str, Any]) -> dict[str, Any]:
    capacity, booked = int(departure.get("capacity") or 0), int(departure.get("seats_booked") or 0)
    return {**departure, "seats_left": max(capacity - booked, 0)}


@admin_router.get("/departures")
def list_departures(trek_id: Optional[str] = None, include_past: bool = False):
    if trek_id and trek_id not in TREK_PRICES:
        raise HTTPException(status_code=400, detail="Invalid trek.")
    params: dict[str, Any] = {"select": "*", "order": "departure_date.asc"}
    if trek_id:
        params["trek_id"] = f"eq.{trek_id}"
    if not include_past:
        params["departure_date"] = f"gte.{datetime.now(IST).date().isoformat()}"
    rows = _rows(_supabase("get", "departures", params=params, operation="departures_list"), "departures_list")
    return {"departures": [_with_seats_left(d) for d in rows]}


class DepartureCreate(BaseModel):
    trek_id: str
    departure_date: date
    capacity: int = Field(..., ge=0, le=MAX_CAPACITY)

    @field_validator("trek_id")
    @classmethod
    def known_trek(cls, value: str) -> str:
        if value not in TREK_PRICES:
            raise ValueError("Unknown trek.")
        return value


class DepartureUpdate(BaseModel):
    capacity: int = Field(..., ge=0, le=MAX_CAPACITY)


@admin_router.post("/departures", status_code=201)
def create_departure(body: DepartureCreate):
    response = _supabase(
        "post",
        "departures",
        json={"trek_id": body.trek_id, "departure_date": body.departure_date.isoformat(), "capacity": body.capacity},
        operation="departure_create",
    )
    if response.status_code == 409:
        raise HTTPException(status_code=409, detail="That trek already has a departure on this date.")
    rows = _rows(response, "departure_create")
    logger.info("admin: departure created trek_id=%s date=%s", body.trek_id, body.departure_date)
    return _with_seats_left(rows[0])


@admin_router.patch("/departures/{departure_id}")
def update_departure(departure_id: UUID, body: DepartureUpdate):
    params = {"id": f"eq.{departure_id}"}
    current = _rows(
        _supabase("get", "departures", params={**params, "select": "*", "limit": "1"}, operation="departure_get"),
        "departure_get",
    )
    if not current:
        raise HTTPException(status_code=404, detail="Departure not found.")
    booked = int(current[0].get("seats_booked") or 0)
    if body.capacity < booked:
        raise HTTPException(
            status_code=400, detail=f"Capacity can't be below the {booked} seats already booked."
        )

    response = _supabase(
        "patch",
        "departures",
        params=params,
        json={"capacity": body.capacity, "updated_at": datetime.now(timezone.utc).isoformat()},
        operation="departure_update",
    )
    if response.status_code == 400:
        # A booking took a seat between our check and the update (seats_booked <= capacity).
        raise HTTPException(status_code=409, detail="Seats changed while saving. Reload and try again.")
    rows = _rows(response, "departure_update")
    if not rows:
        raise HTTPException(status_code=404, detail="Departure not found.")
    logger.info("admin: departure %s capacity=%s", departure_id, body.capacity)
    return _with_seats_left(rows[0])


# ----------------------------------------------------------------- coupons


def _expiry_timestamp(value: Optional[str]) -> Optional[str]:
    """A plain date means the code works through the end of that day in India."""
    if value is None or value == "":
        return None
    try:
        if len(value) == 10:
            day = date.fromisoformat(value)
            return datetime(day.year, day.month, day.day, 23, 59, 59, tzinfo=IST).isoformat()
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Use a date (YYYY-MM-DD) or an ISO timestamp.") from exc
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=IST)).isoformat()


class CouponFields(BaseModel):
    discount_type: Optional[Literal["percent", "flat"]] = None
    discount_value: Optional[float] = Field(None, gt=0, le=1_000_000)
    expires_at: Optional[str] = None
    max_uses: Optional[int] = Field(None, gt=0)
    trek_id: Optional[str] = None
    active: Optional[bool] = None

    @field_validator("expires_at")
    @classmethod
    def normalize_expiry(cls, value: Optional[str]) -> Optional[str]:
        return _expiry_timestamp(value)

    @field_validator("trek_id")
    @classmethod
    def known_trek(cls, value: Optional[str]) -> Optional[str]:
        if value in (None, ""):
            return None
        if value not in TREK_PRICES:
            raise ValueError("Unknown trek.")
        return value


class CouponCreate(CouponFields):
    code: str
    discount_type: Literal["percent", "flat"]
    discount_value: float = Field(..., gt=0, le=1_000_000)
    active: bool = True

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        code = value.strip().upper()
        if not COUPON_CODE_RE.match(code):
            raise ValueError("Codes are 3-32 letters, digits, - or _.")
        return code

    @model_validator(mode="after")
    def percent_at_most_100(self) -> "CouponCreate":
        if self.discount_type == "percent" and self.discount_value > 100:
            raise ValueError("A percent discount can't be over 100.")
        return self


class CouponUpdate(CouponFields):
    pass


def _coupon_conflict_or_rows(response: requests.Response, operation: str) -> list[dict[str, Any]]:
    if response.status_code == 409:
        raise HTTPException(status_code=409, detail="A code with that name already exists.")
    if response.status_code == 400:
        log_error(f"admin {operation}", response)
        raise HTTPException(status_code=400, detail="Those coupon settings aren't valid.")
    return _rows(response, operation)


@admin_router.get("/coupons")
def list_coupons():
    rows = _rows(
        _supabase("get", "coupons", params={"select": "*", "order": "created_at.desc"}, operation="coupons_list"),
        "coupons_list",
    )
    return {"coupons": rows}


@admin_router.post("/coupons", status_code=201)
def create_coupon(body: CouponCreate):
    rows = _coupon_conflict_or_rows(
        _supabase("post", "coupons", json=body.model_dump(), operation="coupon_create"), "coupon_create"
    )
    logger.info("admin: coupon created code=%s", body.code)
    return rows[0]


@admin_router.patch("/coupons/{coupon_id}")
def update_coupon(coupon_id: UUID, body: CouponUpdate):
    # Only the fields sent; an explicit null clears expires_at, max_uses or trek_id.
    changes = {key: getattr(body, key) for key in body.model_fields_set}
    if not changes:
        raise HTTPException(status_code=400, detail="Nothing to update.")
    for key in ("discount_type", "discount_value", "active"):
        if key in changes and changes[key] is None:
            raise HTTPException(status_code=400, detail=f"{key} can't be empty.")

    params = {"id": f"eq.{coupon_id}"}
    if "discount_type" in changes or "discount_value" in changes:
        current = _rows(
            _supabase("get", "coupons", params={**params, "select": "*", "limit": "1"}, operation="coupon_get"),
            "coupon_get",
        )
        if not current:
            raise HTTPException(status_code=404, detail="Coupon not found.")
        merged = {**current[0], **changes}
        if merged["discount_type"] == "percent" and float(merged["discount_value"]) > 100:
            raise HTTPException(status_code=400, detail="A percent discount can't be over 100.")

    changes["updated_at"] = datetime.now(timezone.utc).isoformat()
    rows = _coupon_conflict_or_rows(
        _supabase("patch", "coupons", params=params, json=changes, operation="coupon_update"), "coupon_update"
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Coupon not found.")
    logger.info("admin: coupon %s updated fields=%s", coupon_id, ",".join(sorted(changes)))
    return rows[0]


@admin_router.delete("/coupons/{coupon_id}", status_code=204)
def delete_coupon(coupon_id: UUID):
    # Bookings keep the code as text, so deleting a used code keeps their history.
    rows = _rows(
        _supabase("delete", "coupons", params={"id": f"eq.{coupon_id}"}, operation="coupon_delete"),
        "coupon_delete",
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Coupon not found.")
    logger.info("admin: coupon %s deleted", coupon_id)
    return Response(status_code=204)

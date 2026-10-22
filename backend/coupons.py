"""Discount codes: lookup, validity rules and server-side pricing.

The discount is always worked out here from the trek_prices.py price, never
from anything the browser sends."""
import logging
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Optional

import requests
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from supabase_rest import db_headers, get_current_user_id, log_error, rest_url
from trek_prices import TREK_PRICES

logger = logging.getLogger(__name__)

coupons_router = APIRouter(prefix="/coupons", tags=["coupons"])

# Razorpay won't create an order below ₹1, so a discount never takes the price under it.
MIN_ORDER_PAISE = 100

# Per-user cap on code checks, so codes can't be guessed by brute force.
CHECK_LIMIT = 10
CHECK_WINDOW_SECONDS = 10 * 60

_check_lock = threading.Lock()
_check_hits: dict[str, deque] = defaultdict(deque)


class CouponError(HTTPException):
    def __init__(self, detail: str) -> None:
        super().__init__(status_code=400, detail=detail)


@dataclass(frozen=True)
class Quote:
    code: str
    original_paise: int
    discount_paise: int

    @property
    def final_paise(self) -> int:
        return self.original_paise - self.discount_paise


def normalize_code(code: str) -> str:
    return (code or "").strip().upper()


def fetch_coupon(code: str) -> Optional[dict[str, Any]]:
    try:
        response = requests.get(
            rest_url("coupons"),
            params={"code": f"eq.{code}", "select": "*", "limit": "1"},
            headers=db_headers(),
            timeout=15,
        )
    except requests.RequestException as exc:
        logger.error("coupon_lookup network error: %s", exc)
        raise HTTPException(status_code=502, detail="Unable to check this code right now.") from exc

    if response.status_code >= 400:
        log_error("coupon_lookup", response)
        raise HTTPException(status_code=502, detail="Unable to check this code right now.")

    rows = response.json()
    return rows[0] if isinstance(rows, list) and rows else None


def _parse_timestamp(value: Any) -> Optional[datetime]:
    if not value:
        return None
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def check_usable(coupon: Optional[dict[str, Any]], trek_id: str, now: Optional[datetime] = None) -> dict[str, Any]:
    """Raise CouponError with a message the customer can act on, or return the coupon."""
    if not coupon or not coupon.get("active", True):
        raise CouponError("This code isn't valid.")
    expires_at = _parse_timestamp(coupon.get("expires_at"))
    if expires_at and expires_at <= (now or datetime.now(timezone.utc)):
        raise CouponError("This code has expired.")
    max_uses = coupon.get("max_uses")
    if max_uses is not None and int(coupon.get("times_used") or 0) >= int(max_uses):
        raise CouponError("This code has been fully used.")
    if coupon.get("trek_id") and coupon["trek_id"] != trek_id:
        raise CouponError("This code isn't valid for this trek.")
    return coupon


def discount_paise(coupon: dict[str, Any], original_paise: int) -> int:
    value = Decimal(str(coupon["discount_value"]))
    if coupon["discount_type"] == "percent":
        raw = Decimal(original_paise) * value / Decimal(100)
    elif coupon["discount_type"] == "flat":
        raw = value * 100
    else:
        raise CouponError("This code isn't valid.")
    discount = int(raw.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return max(0, min(discount, original_paise - MIN_ORDER_PAISE))


def quote(code: str, trek_id: str, now: Optional[datetime] = None) -> Quote:
    """Price a trek with a code. Raises CouponError if the code can't be used."""
    code = normalize_code(code)
    if not code:
        raise CouponError("Enter a code.")
    if trek_id not in TREK_PRICES:
        raise HTTPException(status_code=400, detail="Invalid trek.")
    coupon = check_usable(fetch_coupon(code), trek_id, now)
    original = int(TREK_PRICES[trek_id] * 100)
    return Quote(code=coupon["code"], original_paise=original, discount_paise=discount_paise(coupon, original))


def rupees(paise: int) -> float | int:
    """Paise to rupees for JSON and numeric columns, keeping whole rupees as ints."""
    return paise // 100 if paise % 100 == 0 else paise / 100


def _check_rate_limit(user_id: str) -> None:
    now = time.monotonic()
    with _check_lock:
        hits = _check_hits[user_id]
        while hits and now - hits[0] > CHECK_WINDOW_SECONDS:
            hits.popleft()
        if len(hits) >= CHECK_LIMIT:
            raise HTTPException(status_code=429, detail="Too many codes tried. Please wait a few minutes.")
        hits.append(now)


class ValidateCouponRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=64)
    trek_id: str = Field(..., min_length=1)


@coupons_router.post("/validate")
def validate_coupon(body: ValidateCouponRequest, user_id: str = Depends(get_current_user_id)):
    _check_rate_limit(user_id)
    result = quote(body.code, body.trek_id)
    logger.info("coupon_validated code=%s trek_id=%s user_id=%s", result.code, body.trek_id, user_id)
    return {
        "valid": True,
        "code": result.code,
        "original_amount": rupees(result.original_paise),
        "discount_amount": rupees(result.discount_paise),
        "final_amount": rupees(result.final_paise),
        "currency": "INR",
    }

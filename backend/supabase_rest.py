"""Supabase access shared by the payment, coupon and admin routers.

Table access goes through PostgREST with the service role key, which never
leaves the server. User sessions are checked against the Supabase Auth API."""
import logging
import os
from typing import Any, Optional

import requests
from fastapi import Depends, Header, HTTPException

logger = logging.getLogger(__name__)


def service_role_key() -> str:
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not key:
        logger.error("SUPABASE_SERVICE_ROLE_KEY is missing")
        raise HTTPException(status_code=500, detail="Supabase service role is not configured.")
    return key


def db_headers() -> dict[str, str]:
    """PostgREST headers for server-only tables — service role only."""
    key = service_role_key()
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Prefer": "return=representation",
    }


def rest_url(path: str) -> str:
    base = os.environ.get("SUPABASE_URL", "").rstrip("/")
    return f"{base}/rest/v1/{path}"


def log_error(operation: str, response: requests.Response) -> None:
    logger.error(
        "Supabase %s failed: status=%s body=%s",
        operation,
        response.status_code,
        response.text[:500],
    )


def verify_jwt(token: str) -> dict[str, Any]:
    """Validate user JWT via Auth API (anon or service key as apikey only)."""
    supabase_url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    api_key = os.environ.get("SUPABASE_ANON_KEY") or service_role_key()

    try:
        response = requests.get(
            f"{supabase_url}/auth/v1/user",
            headers={
                "Authorization": f"Bearer {token}",
                "apikey": api_key,
            },
            timeout=10,
        )
    except requests.RequestException as exc:
        logger.error("Auth: Supabase user lookup failed: %s", exc)
        raise HTTPException(status_code=502, detail="Unable to verify session.") from exc

    if response.status_code != 200:
        logger.warning(
            "Auth: invalid token (status=%s, body=%s)",
            response.status_code,
            response.text[:200],
        )
        raise HTTPException(status_code=401, detail="Invalid or expired session.")

    user = response.json()
    if not user or not user.get("id"):
        raise HTTPException(status_code=401, detail="Invalid or expired session.")
    return user


def get_current_user(authorization: Optional[str] = Header(None)) -> dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        logger.warning("Auth: missing or invalid Authorization header")
        raise HTTPException(status_code=401, detail="Authentication required.")

    token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required.")

    return verify_jwt(token)


def get_current_user_id(user: dict[str, Any] = Depends(get_current_user)) -> str:
    return user["id"]

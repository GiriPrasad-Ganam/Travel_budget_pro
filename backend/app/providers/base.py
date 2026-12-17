"""Shared provider response helpers, env loading, caching, and retry logic."""

import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx
from dotenv import load_dotenv

_BACKEND_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=_BACKEND_ENV_PATH, override=False)

logger = logging.getLogger(__name__)

_PROVIDER_CACHE: Dict[str, Tuple[float, Any]] = {}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def cache_get(key: str) -> Any:
    entry = _PROVIDER_CACHE.get(key)
    if not entry:
        return None
    expires_at, val = entry
    if time.time() > expires_at:
        _PROVIDER_CACHE.pop(key, None)
        return None
    return val


def cache_set(key: str, value: Any, ttl_seconds: int = 300) -> None:
    _PROVIDER_CACHE[key] = (time.time() + ttl_seconds, value)


def make_provider_response(
    *,
    provider: str,
    category: str,
    status: str,
    results: Optional[List[dict]] = None,
    currency: str = "INR",
    booking_url: Optional[str] = None,
    message: str = "",
    last_updated: Optional[str] = None,
) -> dict:
    """Return a normalized provider response structure."""
    return {
        "provider": provider,
        "category": category,
        "status": status,  # LIVE | TEST | ESTIMATE | LINK_ONLY | UNAVAILABLE
        "results": results or [],
        "currency": currency,
        "last_updated": last_updated or now_iso(),
        "booking_url": booking_url,
        "message": message,
    }


def request_with_retry(
    fn: Callable[[], httpx.Response],
    provider_name: str,
    retries: int = 1,
) -> httpx.Response:
    """Execute an HTTP call with 1 retry on transient timeout/5xx/429 errors."""
    last_exc: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            resp = fn()
            if resp.status_code in {429, 500, 502, 503, 504} and attempt < retries:
                logger.warning("%s returned HTTP %s; retrying...", provider_name, resp.status_code)
                time.sleep(0.5)
                continue
            return resp
        except (httpx.TimeoutException, httpx.RequestError) as exc:
            last_exc = exc
            if attempt < retries:
                logger.warning("%s request error (%s); retrying...", provider_name, type(exc).__name__)
                time.sleep(0.5)
                continue
            raise
    if last_exc:
        raise last_exc
    raise RuntimeError(f"{provider_name} request failed.")

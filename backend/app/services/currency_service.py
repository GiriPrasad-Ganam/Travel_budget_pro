"""Currency exchange conversion service with in-memory TTL caching."""

import time
from typing import Dict, Optional, Tuple

import httpx

EXCHANGE_API_URL = "https://open.er-api.com/v6/latest/{base}"
_FX_CACHE: Dict[str, Tuple[float, Dict[str, float]]] = {}
FX_TTL_SECONDS = 21600  # 6 hours


def get_exchange_rate(from_currency: str, to_currency: str = "INR") -> Optional[float]:
    """Fetch live exchange rate from open.er-api.com with caching.

    Returns None if the exchange rate service is unavailable.
    """
    src = (from_currency or "").upper().strip()
    dst = (to_currency or "INR").upper().strip()
    if not src or not dst:
        return None
    if src == dst:
        return 1.0

    now = time.time()
    cached = _FX_CACHE.get(src)
    if cached and now < cached[0]:
        return cached[1].get(dst)

    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(EXCHANGE_API_URL.format(base=src))
            resp.raise_for_status()
            data = resp.json()
            rates = data.get("rates") or {}
            if rates:
                _FX_CACHE[src] = (now + FX_TTL_SECONDS, rates)
                return rates.get(dst)
    except Exception:
        return None

    return None


def convert_price(
    amount: Optional[float],
    from_currency: str,
    to_currency: str = "INR",
) -> dict:
    """Convert amount to target currency while preserving original amount and currency."""
    src = (from_currency or "INR").upper().strip()
    dst = (to_currency or "INR").upper().strip()

    if amount is None:
        return {
            "originalAmount": None,
            "originalCurrency": src,
            "convertedAmount": None,
            "convertedCurrency": dst,
            "exchangeRate": None,
            "exchangeRateSource": None,
        }

    orig = round(float(amount), 2)
    if src == dst:
        return {
            "originalAmount": orig,
            "originalCurrency": src,
            "convertedAmount": orig,
            "convertedCurrency": dst,
            "exchangeRate": 1.0,
            "exchangeRateSource": "Same currency",
        }

    rate = get_exchange_rate(src, dst)
    if rate is None:
        return {
            "originalAmount": orig,
            "originalCurrency": src,
            "convertedAmount": None,
            "convertedCurrency": dst,
            "exchangeRate": None,
            "exchangeRateSource": "Unavailable",
        }

    return {
        "originalAmount": orig,
        "originalCurrency": src,
        "convertedAmount": round(orig * float(rate), 2),
        "convertedCurrency": dst,
        "exchangeRate": round(float(rate), 6),
        "exchangeRateSource": "open.er-api.com",
    }

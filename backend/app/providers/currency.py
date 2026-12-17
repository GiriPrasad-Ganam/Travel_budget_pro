"""Currency conversion provider using Frankfurter API (https://api.frankfurter.dev/)."""

import os
import httpx

from app.providers.base import cache_get, cache_set, logger, make_provider_response, request_with_retry


def convert_currency(
    amount: float,
    base_currency: str = "EUR",
    target_currency: str = "INR",
) -> dict:
    """Convert amount using Frankfurter ECB reference rates."""
    src = (base_currency or "EUR").upper().strip()
    dst = (target_currency or "INR").upper().strip()
    base_url = os.getenv("EXCHANGE_RATE_BASE_URL", "https://api.frankfurter.dev").rstrip("/")

    if amount is None or amount < 0:
        return make_provider_response(
            provider="Frankfurter API",
            category="currency",
            status="UNAVAILABLE",
            currency=dst,
            message="Amount must be zero or positive.",
        )

    if src == dst:
        return make_provider_response(
            provider="Frankfurter API",
            category="currency",
            status="LIVE",
            currency=dst,
            results=[
                {
                    "base_currency": src,
                    "target_currency": dst,
                    "original_amount": round(float(amount), 2),
                    "converted_amount": round(float(amount), 2),
                    "exchange_rate": 1.0,
                    "rate_date": "Same currency",
                    "disclaimer": "Reference rate only; not a guaranteed bank or card rate.",
                }
            ],
            message="Same currency; no conversion needed.",
        )

    cache_key = f"frankfurter:{src}:{dst}"
    cached = cache_get(cache_key)
    if cached:
        rate = cached["rate"]
        rate_date = cached["date"]
    else:
        url = f"{base_url}/v1/latest"
        try:
            with httpx.Client(timeout=8.0) as client:
                resp = request_with_retry(
                    lambda: client.get(url, params={"base": src, "symbols": dst}),
                    "Frankfurter API",
                )
                if resp.status_code == 404:
                    resp = request_with_retry(
                        lambda: client.get(f"{base_url}/latest", params={"from": src, "to": dst}),
                        "Frankfurter API",
                    )
                if resp.status_code == 429:
                    return make_provider_response(
                        provider="Frankfurter API",
                        category="currency",
                        status="UNAVAILABLE",
                        currency=dst,
                        message="Currency conversion rate limit exceeded. Please try again shortly.",
                    )
                resp.raise_for_status()
                data = resp.json()
                rates = data.get("rates") or {}
                if dst not in rates:
                    return make_provider_response(
                        provider="Frankfurter API",
                        category="currency",
                        status="UNAVAILABLE",
                        currency=dst,
                        message=f"Currency pair {src} -> {dst} is not supported by Frankfurter API.",
                    )
                rate = float(rates[dst])
                rate_date = str(data.get("date", ""))
                cache_set(cache_key, {"rate": rate, "date": rate_date}, ttl_seconds=3600)
        except Exception as exc:
            logger.warning("Frankfurter currency conversion failed: %s", type(exc).__name__)
            return make_provider_response(
                provider="Frankfurter API",
                category="currency",
                status="UNAVAILABLE",
                currency=dst,
                message="Currency conversion service (Frankfurter API) is temporarily unavailable.",
            )

    converted = round(float(amount) * rate, 2)
    return make_provider_response(
        provider="Frankfurter API",
        category="currency",
        status="LIVE",
        currency=dst,
        last_updated=rate_date,
        results=[
            {
                "base_currency": src,
                "target_currency": dst,
                "original_amount": round(float(amount), 2),
                "converted_amount": converted,
                "exchange_rate": round(rate, 6),
                "rate_date": rate_date,
                "disclaimer": "ECB reference rate via Frankfurter API; not a guaranteed bank or card rate.",
            }
        ],
        message=f"1 {src} = {round(rate, 4)} {dst} (ECB reference date: {rate_date}).",
    )

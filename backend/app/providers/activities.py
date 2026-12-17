"""Activities provider using Viator Partner API (with graceful partner/credential fallback)."""

import os
from typing import List
from urllib.parse import quote_plus

import httpx

from app.providers.base import logger, make_provider_response, request_with_retry
from app.utils.calculations import round_money

SAMPLE_ACTIVITIES = [
    {
        "id": "viator_est_1",
        "name": "City Heritage & Cultural Walk",
        "description": "Guided cultural highlights tour (Sample Estimate).",
        "duration": "3 hours (Est.)",
        "estimatedCost": 500,
        "category": "Cultural",
    },
    {
        "id": "viator_est_2",
        "name": "Local Sightseeing & Viewpoint Tour",
        "description": "Half-day landmark sightseeing (Sample Estimate).",
        "duration": "4 hours (Est.)",
        "estimatedCost": 950,
        "category": "Sightseeing",
    },
    {
        "id": "viator_est_3",
        "name": "Outdoor Adventure & Excursion",
        "description": "Outdoor adventure experience (Sample Estimate).",
        "duration": "5 hours (Est.)",
        "estimatedCost": 1600,
        "category": "Adventure",
    },
]


def search_activities(
    destination: str,
    travelers: int = 1,
    currency: str = "INR",
    max_results: int = 6,
) -> dict:
    """Search tours & activities via Viator Partner API or return sample estimates."""
    api_key = os.getenv("VIATOR_API_KEY", "").strip()
    base_url = os.getenv("VIATOR_BASE_URL", "https://api.sandbox.viator.com/partner").rstrip("/")
    ext_url = f"https://www.viator.com/searchResults/all?text={quote_plus(destination)}"

    if api_key and not api_key.startswith("your-"):
        try:
            headers = {
                "exp-api-key": api_key,
                "Accept": "application/json;version=2.0",
                "Accept-Language": "en-US",
                "Content-Type": "application/json",
            }
            payload = {
                "filtering": {"destination": destination},
                "pagination": {"start": 1, "count": max_results},
                "currency": currency,
            }
            with httpx.Client(timeout=12.0) as client:
                resp = request_with_retry(
                    lambda: client.post(f"{base_url}/products/search", json=payload, headers=headers),
                    "Viator Partner API",
                )
                if resp.status_code in {401, 403}:
                    raise RuntimeError("Viator partner approval or API key invalid (HTTP 401/403).")
                if resp.status_code == 429:
                    raise RuntimeError("Viator rate limit exceeded (HTTP 429).")
                resp.raise_for_status()
                data = resp.json()

            products = data.get("products") or []
            status_label = "TEST" if "sandbox" in base_url else "LIVE"
            results: List[dict] = []
            for p in products[:max_results]:
                pricing = (p.get("pricing") or {}).get("summary") or {}
                from_price = pricing.get("fromPrice")
                imgs = p.get("images") or []
                img_url = None
                if imgs and imgs[0].get("variants"):
                    img_url = imgs[0]["variants"][0].get("url")
                results.append(
                    {
                        "id": f"viator_{p.get('productCode')}",
                        "name": p.get("title", "Activity"),
                        "description": (p.get("description") or "")[:180],
                        "location": destination,
                        "duration": str((p.get("duration") or {}).get("fixedDurationInMinutes", "")) + " min" if p.get("duration") else "",
                        "price": round_money(float(from_price) * travelers) if from_price is not None else None,
                        "currency": p.get("pricing", {}).get("currency") or currency,
                        "image": img_url,
                        "provider": "Viator",
                        "status": status_label,
                        "booking_url": p.get("productUrl") or ext_url,
                    }
                )

            return make_provider_response(
                provider="Viator Partner API",
                category="activities",
                status=status_label,
                results=results,
                currency=currency,
                booking_url=ext_url,
                message=f"Returned {len(results)} activity offer(s) from Viator ({status_label}).",
            )
        except Exception as exc:
            logger.warning("Viator API unavailable (%s); falling back to sample estimates.", exc)
            msg = f"Viator Partner API unavailable ({exc}). Showing clearly labelled sample estimates."
    else:
        msg = "Viator API key / partner approval not configured. Showing clearly labelled sample estimates."

    est_results = [
        {
            "id": a["id"],
            "name": f"{a['name']} — {destination}",
            "description": a["description"],
            "location": destination,
            "duration": a["duration"],
            "price": round_money(a["estimatedCost"] * travelers),
            "currency": currency,
            "image": None,
            "provider": "Sample Estimate",
            "status": "ESTIMATE",
            "booking_url": ext_url,
        }
        for a in SAMPLE_ACTIVITIES[:max_results]
    ]
    return make_provider_response(
        provider="Viator (Fallback Estimate)",
        category="activities",
        status="ESTIMATE",
        results=est_results,
        currency=currency,
        booking_url=ext_url,
        message=msg,
    )

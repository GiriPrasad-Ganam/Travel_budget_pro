"""Hotels provider using Hotelbeds APItude (with clearly labelled sample fallback)."""

import hashlib
import os
import time
from typing import List
from urllib.parse import quote_plus

import httpx

from app.providers.base import logger, make_provider_response, now_iso, request_with_retry
from app.services import places_service
from app.utils.calculations import round_money
from app.utils.validators import compute_trip_days

SAMPLE_HOTELS = [
    {
        "id": "hb_est_budget_1",
        "name": "Palm Grove Hostel & Stay",
        "tier": "budget",
        "estimatedPricePerNight": 1400,
        "location": "Central City",
        "description": "Budget-friendly shared & private rooms (Sample Estimate).",
        "image": "https://images.unsplash.com/photo-1566073771259-6a8506099945?w=600&q=80",
    },
    {
        "id": "hb_est_std_1",
        "name": "Azure Horizon Comfort Inn",
        "tier": "standard",
        "estimatedPricePerNight": 2200,
        "location": "Main Boulevard",
        "description": "Standard 3-star stay with breakfast estimate (Sample Estimate).",
        "image": "https://images.unsplash.com/photo-1551882547-ff40c63fe5fa?w=600&q=80",
    },
    {
        "id": "hb_est_std_2",
        "name": "Coastal Breeze Residency",
        "tier": "standard",
        "estimatedPricePerNight": 2800,
        "location": "Waterfront District",
        "description": "Mid-range residency near major transit (Sample Estimate).",
        "image": "https://images.unsplash.com/photo-1582719508461-905c673771fd?w=600&q=80",
    },
    {
        "id": "hb_est_prem_1",
        "name": "Grand Meridian Resort & Spa",
        "tier": "premium",
        "estimatedPricePerNight": 5500,
        "location": "Resort Enclave",
        "description": "Premium resort & spa category (Sample Estimate).",
        "image": "https://images.unsplash.com/photo-1542314831-068cd1dbfeeb?w=600&q=80",
    },
]


def _hotelbeds_signature(api_key: str, secret: str) -> str:
    ts = str(int(time.time()))
    raw = f"{api_key}{secret}{ts}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def search_hotels(
    destination: str,
    check_in: str,
    check_out: str,
    travelers: int = 2,
    rooms: int = 1,
    hotel_tier: str = "standard",
    currency: str = "INR",
    max_results: int = 6,
) -> dict:
    """Search hotels via Hotelbeds APItude or return clearly labelled sample estimates."""
    api_key = os.getenv("HOTELBEDS_HOTEL_API_KEY", "").strip()
    api_secret = os.getenv("HOTELBEDS_HOTEL_API_SECRET", "").strip()
    base_url = os.getenv("HOTELBEDS_BASE_URL", "https://api.test.hotelbeds.com").rstrip("/")
    ext_search_url = f"https://www.google.com/travel/hotels?q={quote_plus(destination)}"

    total_days, _ = compute_trip_days(check_in, check_out)
    nights = max(1, total_days - 1)

    if api_key and api_secret and not api_key.startswith("your-"):
        try:
            geo = places_service.geocode_destination(destination)
            sig = _hotelbeds_signature(api_key, api_secret)
            headers = {
                "Api-key": api_key,
                "X-Signature": sig,
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
            payload = {
                "stay": {"checkIn": check_in, "checkOut": check_out},
                "occupancies": [{"rooms": rooms, "adults": travelers, "children": 0}],
                "geolocation": {
                    "latitude": geo["lat"],
                    "longitude": geo["lon"],
                    "radius": 20,
                    "unit": "km",
                },
            }
            with httpx.Client(timeout=15.0) as client:
                resp = request_with_retry(
                    lambda: client.post(f"{base_url}/hotel-api/1.0/hotels", json=payload, headers=headers),
                    "Hotelbeds APItude",
                )
                if resp.status_code in {401, 403}:
                    raise RuntimeError("Hotelbeds authentication failed. Verify HOTELBEDS_HOTEL_API_KEY and HOTELBEDS_HOTEL_API_SECRET.")
                if resp.status_code == 429:
                    raise RuntimeError("Hotelbeds rate limit exceeded (HTTP 429).")
                resp.raise_for_status()
                data = resp.json()

            hotels_data = ((data.get("hotels") or {}).get("hotels")) or []
            status_label = "TEST" if "test." in base_url else "LIVE"
            results: List[dict] = []
            for h in hotels_data[:max_results]:
                min_rate = float(h.get("minRate", 0)) if h.get("minRate") else None
                curr = h.get("currency") or currency
                results.append(
                    {
                        "id": f"hb_{h.get('code')}",
                        "name": h.get("name", "Hotel"),
                        "location": f"{h.get('destinationName') or destination}",
                        "description": f"Category: {h.get('categoryName', 'Hotel')} • Nights: {nights}",
                        "price": round_money(min_rate) if min_rate is not None else None,
                        "currency": curr,
                        "nights": nights,
                        "provider": "Hotelbeds APItude",
                        "status": status_label,
                        "availability": "Available" if min_rate is not None else "Check availability",
                        "booking_url": f"https://www.google.com/search?q={quote_plus(h.get('name', '') + ' ' + destination)}",
                        "image": None,
                    }
                )
            return make_provider_response(
                provider="Hotelbeds APItude",
                category="hotels",
                status=status_label,
                results=results,
                currency=currency,
                booking_url=ext_search_url,
                message=f"Returned {len(results)} hotel(s) from Hotelbeds APItude ({status_label}).",
            )
        except Exception as exc:
            logger.warning("Hotelbeds API unavailable (%s); falling back to sample estimates.", exc)
            fallback_msg = f"Hotelbeds API unavailable ({exc}). Showing clearly labelled sample estimates."
    else:
        fallback_msg = "Hotelbeds APItude credentials not configured. Showing clearly labelled sample estimates."

    # Sample Estimate Fallback (never labelled as LIVE)
    ordered = sorted(
        SAMPLE_HOTELS,
        key=lambda item: (0 if item["tier"] == hotel_tier else 1, item["estimatedPricePerNight"]),
    )
    est_results = [
        {
            "id": h["id"],
            "name": f"{h['name']} ({destination})",
            "location": f"{h['location']}, {destination}",
            "description": h["description"],
            "price": round_money(h["estimatedPricePerNight"] * nights),
            "currency": currency,
            "nights": nights,
            "tier": h["tier"],
            "provider": "Sample Estimate",
            "status": "ESTIMATE",
            "availability": "Estimated (Not Live)",
            "booking_url": ext_search_url,
            "image": h["image"],
            "last_checked": now_iso(),
        }
        for h in ordered[:max_results]
    ]

    return make_provider_response(
        provider="Hotelbeds APItude (Fallback Estimate)",
        category="hotels",
        status="ESTIMATE",
        results=est_results,
        currency=currency,
        booking_url=ext_search_url,
        message=fallback_msg,
    )

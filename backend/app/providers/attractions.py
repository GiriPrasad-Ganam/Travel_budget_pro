"""Tourist Attractions provider using OpenTripMap API (with Overpass OSM fallback)."""

import os
from typing import List
from urllib.parse import quote_plus

import httpx

from app.providers.base import logger, make_provider_response, request_with_retry
from app.services import places_service


def search_attractions(destination: str, radius_m: int = 10000, max_results: int = 8) -> dict:
    """Search tourist attractions via OpenTripMap or fall back to OpenStreetMap Overpass."""
    api_key = os.getenv("OPENTRIPMAP_API_KEY", "").strip()
    ext_url = f"https://www.openstreetmap.org/search?query={quote_plus(destination)}"

    try:
        geo = places_service.geocode_destination(destination)
        lat, lon = geo["lat"], geo["lon"]
    except Exception as exc:
        return make_provider_response(
            provider="OpenTripMap",
            category="attractions",
            status="UNAVAILABLE",
            booking_url=ext_url,
            message=f"Could not locate '{destination}': {exc}",
        )

    if api_key and not api_key.startswith("your-"):
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = request_with_retry(
                    lambda: client.get(
                        "https://api.opentripmap.com/0.1/en/places/radius",
                        params={
                            "radius": radius_m,
                            "lon": lon,
                            "lat": lat,
                            "rate": 2,
                            "format": "json",
                            "limit": max_results,
                            "apikey": api_key,
                        },
                    ),
                    "OpenTripMap",
                )
                if resp.status_code in {401, 403}:
                    raise RuntimeError("OpenTripMap API key invalid (HTTP 401/403).")
                if resp.status_code == 429:
                    raise RuntimeError("OpenTripMap rate limit exceeded (HTTP 429).")
                resp.raise_for_status()
                items = resp.json()

            results: List[dict] = []
            seen = set()
            for item in items:
                name = (item.get("name") or "").strip()
                if not name or name.lower() in seen:
                    continue
                seen.add(name.lower())
                pt = item.get("point") or {}
                p_lat, p_lon = pt.get("lat"), pt.get("lon")
                results.append(
                    {
                        "id": f"otm_{item.get('xid')}",
                        "name": name,
                        "category": (item.get("kinds") or "attraction").split(",")[0].replace("_", " ").title(),
                        "description": f"Mapped attraction near {destination}",
                        "location": destination,
                        "lat": p_lat,
                        "lon": p_lon,
                        "price": None,
                        "currency": "INR",
                        "image": None,
                        "provider": "OpenTripMap",
                        "status": "LIVE",
                        "booking_url": f"https://www.google.com/maps/search/?api=1&query={p_lat},{p_lon}" if p_lat else ext_url,
                    }
                )

            return make_provider_response(
                provider="OpenTripMap",
                category="attractions",
                status="LIVE",
                results=results,
                booking_url=ext_url,
                message=f"Returned {len(results)} attraction(s) from OpenTripMap.",
            )
        except Exception as exc:
            logger.warning("OpenTripMap failed (%s); falling back to OSM Overpass.", exc)

    # Fallback to OpenStreetMap Overpass attractions (real mapped data)
    try:
        osm_places = places_service.search_nearby_places(lat, lon, "attractions", radius_m=radius_m)
        results = [
            {
                "id": p["externalId"],
                "name": p["name"],
                "category": p["subType"].replace("_", " ").title(),
                "description": p["address"],
                "location": f"{p['distanceKm']} km from {destination}",
                "lat": p["lat"],
                "lon": p["lon"],
                "price": None,
                "currency": "INR",
                "image": None,
                "provider": "OpenStreetMap (Overpass)",
                "status": "LIVE",
                "booking_url": f"https://www.google.com/maps/search/?api=1&query={p['lat']},{p['lon']}",
            }
            for p in osm_places[:max_results]
        ]
        msg = (
            "OpenTripMap API key not configured; showing real mapped attractions from OpenStreetMap."
            if not api_key
            else "OpenTripMap unavailable; showing real mapped attractions from OpenStreetMap."
        )
        return make_provider_response(
            provider="OpenStreetMap (Overpass)",
            category="attractions",
            status="LIVE",
            results=results,
            booking_url=ext_url,
            message=msg,
        )
    except Exception as exc:
        return make_provider_response(
            provider="OpenTripMap / Overpass",
            category="attractions",
            status="UNAVAILABLE",
            booking_url=ext_url,
            message=f"Tourist attractions service temporarily unavailable ({exc}).",
        )

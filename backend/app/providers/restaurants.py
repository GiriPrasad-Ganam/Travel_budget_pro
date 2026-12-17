"""Restaurants provider using OpenStreetMap Overpass API (no invented ratings or prices)."""

from urllib.parse import quote_plus

from app.providers.base import logger, make_provider_response
from app.services import places_service


def search_restaurants(destination: str, radius_m: int = 5000, max_results: int = 8) -> dict:
    """Search real mapped restaurants via OpenStreetMap Overpass API."""
    ext_url = f"https://www.openstreetmap.org/search?query={quote_plus('restaurants in ' + destination)}"

    try:
        geo = places_service.geocode_destination(destination)
        osm_places = places_service.search_nearby_places(
            geo["lat"], geo["lon"], "restaurants", radius_m=radius_m
        )
        results = [
            {
                "id": p["externalId"],
                "name": p["name"],
                "category": p["subType"].replace("_", " ").title(),
                "cuisine": p.get("cuisine"),
                "description": (
                    f"Cuisine: {p['cuisine']} • {p['address']}"
                    if p.get("cuisine")
                    else p["address"]
                ),
                "location": f"{p['distanceKm']} km from {destination}",
                "lat": p["lat"],
                "lon": p["lon"],
                "price": None,  # Do not invent menu prices
                "currency": "INR",
                "provider": "OpenStreetMap (Overpass)",
                "status": "LIVE",
                "booking_url": f"https://www.google.com/maps/search/?api=1&query={p['lat']},{p['lon']}",
            }
            for p in osm_places[:max_results]
        ]
        return make_provider_response(
            provider="OpenStreetMap (Overpass)",
            category="restaurants",
            status="LIVE",
            results=results,
            booking_url=ext_url,
            message=(
                f"Returned {len(results)} mapped restaurant(s) from OpenStreetMap. "
                "Ratings, opening hours, and menu prices are not invented."
            ),
        )
    except Exception as exc:
        logger.warning("Overpass restaurants search failed: %s", exc)
        return make_provider_response(
            provider="OpenStreetMap (Overpass)",
            category="restaurants",
            status="UNAVAILABLE",
            booking_url=ext_url,
            message=f"Restaurants search temporarily unavailable ({exc}).",
        )

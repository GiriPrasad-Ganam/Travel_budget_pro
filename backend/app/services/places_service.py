"""OpenStreetMap (Nominatim + Overpass) and OSRM service with TTL caching."""

import math
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

import httpx

from app.schemas.places_schema import SavedPlaceCreate
from app.services.trip_service import get_trip

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_ENDPOINTS = [
    "https://overpass.openstreetmap.fr/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]
OSRM_BASE_URL = "https://router.project-osrm.org/route/v1"
USER_AGENT = "TravelBudgetPro/1.0 (https://github.com/travelbudget-pro)"

# Simple in-memory TTL cache to respect public OSM/Overpass/OSRM usage limits
_CACHE: Dict[str, Tuple[float, object]] = {}
CACHE_TTL_SECONDS = 600  # 10 minutes

FALLBACK_COORDS = {
    "goa": (15.2993, 74.1240, "Goa, India"),
    "mumbai": (19.0760, 72.8777, "Mumbai, Maharashtra, India"),
    "delhi": (28.6139, 77.2090, "New Delhi, Delhi, India"),
    "bengaluru": (12.9716, 77.5946, "Bengaluru, Karnataka, India"),
    "jaipur": (26.9124, 75.7873, "Jaipur, Rajasthan, India"),
    "manali": (32.2432, 77.1892, "Manali, Himachal Pradesh, India"),
    "kerala": (10.8505, 76.2711, "Kerala, India"),
    "paris": (48.8566, 2.3522, "Paris, France"),
    "london": (51.5072, -0.1276, "London, United Kingdom"),
    "tokyo": (35.6762, 139.6503, "Tokyo, Japan"),
}


def _cache_get(key: str):
    entry = _CACHE.get(key)
    if not entry:
        return None
    expires_at, value = entry
    if time.time() > expires_at:
        _CACHE.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: object, ttl: int = CACHE_TTL_SECONDS):
    _CACHE[key] = (time.time() + ttl, value)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return great-circle distance in kilometers rounded to 2 decimals."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def geocode_destination(query: str) -> dict:
    """Resolve a destination name to latitude/longitude using Nominatim."""
    cleaned = query.strip()
    if not cleaned:
        raise ValueError("Destination query cannot be empty.")

    cache_key = f"geo:{cleaned.lower()}"
    cached = _cache_get(cache_key)
    if cached:
        return cached

    try:
        with httpx.Client(timeout=10.0, headers={"User-Agent": USER_AGENT}) as client:
            resp = client.get(
                NOMINATIM_URL,
                params={"q": cleaned, "format": "json", "limit": 1},
            )
            resp.raise_for_status()
            items = resp.json()
            if items:
                item = items[0]
                result = {
                    "query": cleaned,
                    "lat": float(item["lat"]),
                    "lon": float(item["lon"]),
                    "displayName": item.get("display_name", cleaned),
                }
                _cache_set(cache_key, result)
                return result
    except Exception:
        # Fall back to known cities if Nominatim is temporarily unavailable
        pass

    lower = cleaned.lower()
    for key, (lat, lon, display) in FALLBACK_COORDS.items():
        if key in lower:
            result = {"query": cleaned, "lat": lat, "lon": lon, "displayName": display}
            _cache_set(cache_key, result)
            return result

    raise RuntimeError(f"Could not geocode destination '{cleaned}'. Try a more specific city or use your current location.")


def autocomplete_locations(query: str, limit: int = 7) -> List[dict]:
    """Return location suggestions for Origin/Destination autocomplete via configured provider."""
    from app.providers.locations import get_location_provider

    cleaned = (query or "").strip()
    if len(cleaned) < 2:
        return []
    try:
        return get_location_provider().search(cleaned, limit=limit)
    except RuntimeError:
        return []


def _classify_osm_category(tags: dict, requested_category: str) -> str:
    """Determine specific category ('hotels'|'restaurants'|'transport'|'attractions') from OSM tags."""
    if requested_category != "all":
        return requested_category
    tourism = (tags.get("tourism") or "").lower()
    amenity = (tags.get("amenity") or "").lower()
    if tourism in {"hotel", "hostel", "guest_house", "motel"}:
        return "hotels"
    if amenity in {"restaurant", "cafe", "fast_food", "food_court"}:
        return "restaurants"
    if (
        tags.get("highway") == "bus_stop"
        or amenity in {"bus_station", "taxi"}
        or tags.get("railway") in {"station", "halt", "subway_entrance"}
        or tags.get("aeroway") == "aerodrome"
    ):
        return "transport"
    return "attractions"


def _build_overpass_query(lat: float, lon: float, category: str, radius_m: int) -> str:
    r_km = max(0.5, radius_m / 1000.0)
    dlat = r_km / 111.0
    cos_lat = max(0.05, abs(math.cos(math.radians(lat))))
    dlon = r_km / (111.0 * cos_lat)
    bbox = f"{lat - dlat:.5f},{lon - dlon:.5f},{lat + dlat:.5f},{lon + dlon:.5f}"

    hotel_filter = 'nw["tourism"~"^(hotel|hostel|guest_house|motel)$"]["name"];'
    rest_filter = 'nw["amenity"~"^(restaurant|cafe|fast_food|food_court)$"]["name"];'
    trans_filter = (
        'node["highway"="bus_stop"]["name"];'
        'nw["amenity"~"^(bus_station|taxi)$"]["name"];'
        'nw["railway"~"^(station|halt|subway_entrance)$"]["name"];'
        'nw["aeroway"="aerodrome"]["name"];'
    )
    attr_filter = (
        'nw["tourism"~"^(attraction|museum|viewpoint|theme_park|zoo)$"]["name"];'
        'nw["historic"]["name"];'
        'nw["leisure"="park"]["name"];'
    )

    if category == "all":
        filters = hotel_filter + rest_filter + trans_filter + attr_filter
        limit = 60
    elif category == "hotels":
        filters = hotel_filter
        limit = 40
    elif category == "restaurants":
        filters = rest_filter
        limit = 40
    elif category == "transport":
        filters = trans_filter
        limit = 40
    else:  # attractions
        filters = attr_filter
        limit = 40

    return f"[out:json][timeout:15][bbox:{bbox}];({filters});out center {limit};"


def _format_osm_address(tags: dict) -> str:
    parts = [
        tags.get("addr:housenumber"),
        tags.get("addr:street"),
        tags.get("addr:suburb"),
        tags.get("addr:city") or tags.get("addr:town") or tags.get("addr:village"),
        tags.get("addr:postcode"),
    ]
    cleaned = [p.strip() for p in parts if p and p.strip()]
    if cleaned:
        return ", ".join(cleaned)
    return tags.get("addr:full") or "Address not listed in OpenStreetMap"


def search_nearby_places(
    lat: float,
    lon: float,
    category: str,
    radius_m: int = 5000,
) -> List[dict]:
    """Query Overpass API for nearby places and normalize results."""
    cache_key = f"overpass:{round(lat, 3)}:{round(lon, 3)}:{category}:{radius_m}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    query = _build_overpass_query(lat, lon, category, radius_m)
    payload = None
    last_error = "Unknown error"

    with httpx.Client(timeout=16.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        for endpoint in OVERPASS_ENDPOINTS:
            try:
                resp = client.post(endpoint, data={"data": query})
                if resp.status_code == 429:
                    last_error = f"Rate limited (HTTP 429) by {endpoint}"
                    continue
                if resp.status_code in {500, 502, 503, 504}:
                    last_error = f"Overpass mirror busy (HTTP {resp.status_code}) at {endpoint}"
                    continue
                resp.raise_for_status()
                data = resp.json()
                if "elements" not in data:
                    last_error = f"Unexpected response format from {endpoint}"
                    continue
                payload = data
                break
            except httpx.TimeoutException:
                last_error = f"Request timed out at {endpoint}"
            except ValueError:
                last_error = f"Non-JSON response returned by {endpoint}"
            except httpx.HTTPError as exc:
                last_error = f"HTTP error at {endpoint}: {exc}"

    if payload is None:
        raise RuntimeError(
            f"Nearby places search failed across all OpenStreetMap Overpass mirrors ({last_error}). Please try again shortly."
        )

    elements = payload.get("elements", [])
    places: List[dict] = []
    seen_names = set()

    for el in elements:
        tags = el.get("tags") or {}
        name = (tags.get("name") or tags.get("name:en") or "").strip()
        if not name:
            continue

        el_lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
        el_lon = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
        if el_lat is None or el_lon is None:
            continue

        dedup_key = f"{name.lower()}:{round(float(el_lat), 4)}:{round(float(el_lon), 4)}"
        if dedup_key in seen_names:
            continue
        seen_names.add(dedup_key)

        dist_km = haversine_km(lat, lon, float(el_lat), float(el_lon))
        if dist_km > (radius_m / 1000.0):
            continue

        resolved_cat = _classify_osm_category(tags, category)
        places.append(
            {
                "externalId": f"{el.get('type', 'node')}_{el.get('id')}",
                "name": name,
                "category": resolved_cat,
                "subType": (
                    tags.get("tourism")
                    or tags.get("amenity")
                    or tags.get("railway")
                    or tags.get("highway")
                    or tags.get("aeroway")
                    or tags.get("historic")
                    or tags.get("leisure")
                    or resolved_cat
                ),
                "address": _format_osm_address(tags),
                "lat": float(el_lat),
                "lon": float(el_lon),
                "distanceKm": dist_km,
                "cuisine": tags.get("cuisine"),
                "stars": tags.get("stars"),
                "website": tags.get("website") or tags.get("contact:website"),
            }
        )

    places.sort(key=lambda p: p["distanceKm"])
    places = places[: (40 if category == "all" else 30)]
    _cache_set(cache_key, places)
    return places


def calculate_osrm_route(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    mode: str = "driving",
) -> dict:
    """Calculate a driving or walking route using public OSRM API."""
    profile = "foot" if mode == "walking" else "driving"
    cache_key = (
        f"osrm:{profile}:{round(origin_lat, 4)}:{round(origin_lon, 4)}:"
        f"{round(dest_lat, 4)}:{round(dest_lon, 4)}"
    )
    cached = _cache_get(cache_key)
    if cached:
        return cached

    url = (
        f"{OSRM_BASE_URL}/{profile}/"
        f"{origin_lon},{origin_lat};{dest_lon},{dest_lat}"
    )
    try:
        with httpx.Client(timeout=12.0, headers={"User-Agent": USER_AGENT}) as client:
            resp = client.get(url, params={"overview": "full", "geometries": "geojson"})
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        raise RuntimeError("Routing service (OSRM) is temporarily unavailable.") from exc

    routes = data.get("routes") or []
    if not routes:
        raise RuntimeError("No route found between the selected points.")

    route = routes[0]
    coords_lon_lat = (route.get("geometry") or {}).get("coordinates") or []
    # Convert GeoJSON [lon, lat] to Leaflet [lat, lon]
    polyline = [[pt[1], pt[0]] for pt in coords_lon_lat]

    result = {
        "mode": mode,
        "distanceKm": round(float(route.get("distance", 0)) / 1000.0, 2),
        "durationMinutes": round(float(route.get("duration", 0)) / 60.0, 1),
        "geometry": polyline,
        "note": "Estimated route via OSRM (does not include live traffic).",
    }
    _cache_set(cache_key, result)
    return result


def list_saved_places(db, user_id: str, trip_id: str) -> Optional[List[dict]]:
    """List places saved to a trip owned by user_id."""
    trip = get_trip(db, user_id, trip_id)
    if not trip:
        return None
    docs = db.collection("trips").document(trip_id).collection("savedPlaces").stream()
    items = []
    for doc in docs:
        data = doc.to_dict() or {}
        data["id"] = doc.id
        items.append(data)
    items.sort(key=lambda x: x.get("savedDate", ""), reverse=True)
    return items


def save_place_to_trip(db, user_id: str, trip_id: str, payload: SavedPlaceCreate) -> Optional[dict]:
    """Save a place to a trip, preventing duplicate entries."""
    trip = get_trip(db, user_id, trip_id)
    if not trip:
        return None

    col = db.collection("trips").document(trip_id).collection("savedPlaces")
    existing = list(col.stream())
    for doc in existing:
        d = doc.to_dict() or {}
        if payload.externalId and d.get("externalId") == payload.externalId:
            raise ValueError("This place is already saved to this trip.")
        if (
            d.get("placeName", "").strip().lower() == payload.placeName.strip().lower()
            and abs(float(d.get("lat", 0)) - payload.lat) < 0.0005
            and abs(float(d.get("lon", 0)) - payload.lon) < 0.0005
        ):
            raise ValueError("This place is already saved to this trip.")

    default_map_url = f"https://www.google.com/maps/search/?api=1&query={payload.lat},{payload.lon}"
    doc_data = {
        "userId": user_id,
        "tripId": trip_id,
        "externalId": payload.externalId,
        "placeName": payload.placeName.strip(),
        "category": payload.category,
        "address": payload.address,
        "lat": payload.lat,
        "lon": payload.lon,
        "estimatedPrice": payload.estimatedPrice,
        "mapUrl": (payload.mapUrl or "").strip() or default_map_url,
        "savedDate": datetime.now(timezone.utc).isoformat(),
    }
    _, ref = col.add(doc_data)
    doc_data["id"] = ref.id
    return doc_data


def delete_saved_place(db, user_id: str, trip_id: str, place_id: str) -> bool:
    """Remove a saved place from a trip owned by user_id."""
    trip = get_trip(db, user_id, trip_id)
    if not trip:
        return False
    ref = db.collection("trips").document(trip_id).collection("savedPlaces").document(place_id)
    snap = ref.get()
    if not snap.exists:
        return False
    ref.delete()
    return True

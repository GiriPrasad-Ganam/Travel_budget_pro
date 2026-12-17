"""Amadeus Self-Service Travel API integration service.

Supports:
- OAuth2 Client Credentials token generation and expiry-aware reuse
- Hotel List API + Hotel Search (Offers) API
- Flight Offers Search API
- Tours and Activities API
"""

import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import httpx
from dotenv import load_dotenv

from app.services.currency_service import convert_price
from app.services.places_service import geocode_destination

_BACKEND_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=_BACKEND_ENV_PATH, override=False)

logger = logging.getLogger(__name__)

_TOKEN_CACHE: Dict[str, object] = {
    "access_token": None,
    "expires_at": 0.0,
}

# Common city -> IATA code mapping to minimize unnecessary location API calls
CITY_IATA_MAP = {
    "goa": "GOI",
    "mumbai": "BOM",
    "delhi": "DEL",
    "new delhi": "DEL",
    "bengaluru": "BLR",
    "bangalore": "BLR",
    "hyderabad": "HYD",
    "chennai": "MAA",
    "kolkata": "CCU",
    "jaipur": "JAI",
    "kochi": "COK",
    "pune": "PNQ",
    "ahmedabad": "AMD",
    "manali": "KUU",
    "paris": "PAR",
    "london": "LON",
    "tokyo": "TYO",
    "dubai": "DXB",
    "singapore": "SIN",
    "bangkok": "BKK",
    "new york": "NYC",
}


def _get_base_url() -> str:
    env = os.getenv("AMADEUS_ENV", "test").strip().lower()
    if env == "production":
        return "https://api.amadeus.com"
    return "https://test.api.amadeus.com"


def get_amadeus_credentials() -> Tuple[str, str]:
    """Read Amadeus credentials from environment without exposing them."""
    key = os.getenv("AMADEUS_API_KEY", "").strip()
    secret = os.getenv("AMADEUS_API_SECRET", "").strip()
    return key, secret


def is_amadeus_configured() -> bool:
    """Return True if valid non-placeholder Amadeus credentials are present."""
    key, secret = get_amadeus_credentials()
    return bool(
        key
        and secret
        and not key.startswith("your-")
        and not secret.startswith("your-")
    )


def clear_token_cache() -> None:
    """Reset the cached Amadeus OAuth token."""
    _TOKEN_CACHE["access_token"] = None
    _TOKEN_CACHE["expires_at"] = 0.0


def get_access_token(force_refresh: bool = False) -> str:
    """Obtain an Amadeus OAuth2 access token and reuse it until near expiry."""
    if not is_amadeus_configured():
        raise RuntimeError(
            "Amadeus API credentials are not configured. Set AMADEUS_API_KEY and AMADEUS_API_SECRET in backend/.env."
        )

    now = time.time()
    if (
        not force_refresh
        and _TOKEN_CACHE["access_token"]
        and now < float(_TOKEN_CACHE["expires_at"]) - 30.0
    ):
        logger.debug("Reusing cached Amadeus OAuth token.")
        return str(_TOKEN_CACHE["access_token"])

    key, secret = get_amadeus_credentials()
    token_url = f"{_get_base_url()}/v1/security/oauth2/token"
    logger.info("Requesting new Amadeus OAuth token from %s.", _get_base_url())

    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.post(
                token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": key,
                    "client_secret": secret,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            if resp.status_code in {401, 403}:
                logger.warning("Amadeus OAuth authentication failed (HTTP %s).", resp.status_code)
                raise RuntimeError("Amadeus authentication failed. Check AMADEUS_API_KEY and AMADEUS_API_SECRET.")
            resp.raise_for_status()
            data = resp.json()
    except httpx.TimeoutException as exc:
        logger.warning("Amadeus OAuth token request timed out.")
        raise RuntimeError("Amadeus OAuth token request timed out.") from exc
    except httpx.HTTPError as exc:
        logger.warning("Amadeus OAuth HTTP error: %s", type(exc).__name__)
        raise RuntimeError(f"Amadeus OAuth request failed: {exc}") from exc

    access_token = data.get("access_token")
    expires_in = float(data.get("expires_in", 1799))
    if not access_token:
        raise RuntimeError("Amadeus OAuth response did not include an access_token.")

    _TOKEN_CACHE["access_token"] = access_token
    _TOKEN_CACHE["expires_at"] = now + expires_in
    logger.info("Amadeus OAuth token acquired (expires in %ss).", int(expires_in))
    return str(access_token)


def _amadeus_get(path: str, params: dict) -> dict:
    """Perform an authenticated GET request to Amadeus with automatic 401 token refresh."""
    url = f"{_get_base_url()}{path}"
    token = get_access_token()

    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(
                url,
                params=params,
                headers={"Authorization": f"Bearer {token}"},
            )
            if resp.status_code == 401:
                clear_token_cache()
                token = get_access_token(force_refresh=True)
                resp = client.get(
                    url,
                    params=params,
                    headers={"Authorization": f"Bearer {token}"},
                )
            if resp.status_code == 429:
                raise RuntimeError("Amadeus API rate limit exceeded (HTTP 429). Please retry shortly.")
            if resp.status_code >= 500:
                raise RuntimeError(f"Amadeus server error (HTTP {resp.status_code}).")
            if resp.status_code >= 400:
                detail = resp.text[:250]
                raise RuntimeError(f"Amadeus API rejected request (HTTP {resp.status_code}): {detail}")
            return resp.json()
    except httpx.TimeoutException as exc:
        raise RuntimeError("Amadeus API request timed out.") from exc
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Amadeus API request failed: {exc}") from exc


def resolve_iata_code(city_or_code: str) -> str:
    """Resolve a city name or 3-letter IATA code using local map or Amadeus Location API."""
    cleaned = (city_or_code or "").strip()
    if not cleaned:
        raise ValueError("Location name cannot be empty.")

    if len(cleaned) == 3 and cleaned.isalpha():
        return cleaned.upper()

    lower = cleaned.lower()
    for city_key, code in CITY_IATA_MAP.items():
        if city_key in lower:
            return code

    if is_amadeus_configured():
        data = _amadeus_get(
            "/v1/reference-data/locations",
            {"subType": "CITY,AIRPORT", "keyword": cleaned[:30], "page[limit]": 1},
        )
        items = data.get("data") or []
        if items and items[0].get("iataCode"):
            return str(items[0]["iataCode"]).upper()

    raise ValueError(
        f"Could not resolve an airport/city IATA code for '{cleaned}'. Enter a major city or 3-letter IATA code (e.g., GOI, BOM)."
    )


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def search_hotels(
    destination: str,
    check_in_date: str,
    check_out_date: str,
    adults: int = 1,
    target_currency: str = "INR",
    max_hotels: int = 10,
) -> List[dict]:
    """Query Amadeus Hotel List API followed by Hotel Search (Offers) API."""
    city_code = resolve_iata_code(destination)
    list_resp = _amadeus_get(
        "/v1/reference-data/locations/hotels/by-city",
        {"cityCode": city_code},
    )
    hotel_entries = (list_resp.get("data") or [])[:max_hotels]
    if not hotel_entries:
        return []

    hotel_ids = [h["hotelId"] for h in hotel_entries if h.get("hotelId")]
    if not hotel_ids:
        return []

    offers_by_id: Dict[str, dict] = {}
    try:
        offers_resp = _amadeus_get(
            "/v3/shopping/hotel-offers",
            {
                "hotelIds": ",".join(hotel_ids),
                "adults": adults,
                "checkInDate": check_in_date,
                "checkOutDate": check_out_date,
                "roomQuantity": 1,
            },
        )
        for item in offers_resp.get("data") or []:
            hid = (item.get("hotel") or {}).get("hotelId")
            if hid:
                offers_by_id[hid] = item
    except RuntimeError:
        # If Hotel Offers returns no available rooms / error for batch, keep unconfirmed entries clearly labelled
        pass

    checked_at = _now_iso()
    results: List[dict] = []

    for h in hotel_entries:
        hid = h.get("hotelId")
        offer_item = offers_by_id.get(hid)
        offers = (offer_item or {}).get("offers") or []
        available = bool(offer_item and offer_item.get("available") and offers)

        if available:
            first_offer = offers[0]
            price_obj = first_offer.get("price") or {}
            orig_total = float(price_obj.get("total", 0)) if price_obj.get("total") else None
            orig_curr = price_obj.get("currency", target_currency)
            fx = convert_price(orig_total, orig_curr, target_currency)
            availability_status = "Available"
            price_type = "live"
        else:
            fx = convert_price(None, target_currency, target_currency)
            availability_status = "Unavailable / No Room Confirmed"
            price_type = "unavailable"

        geo = h.get("geoCode") or {}
        address_obj = h.get("address") or {}
        results.append(
            {
                "id": hid,
                "name": h.get("name", "Unnamed Hotel"),
                "location": address_obj.get("cityName") or destination,
                "lat": geo.get("latitude"),
                "lon": geo.get("longitude"),
                "provider": "Amadeus",
                "priceType": price_type,
                "availabilityStatus": availability_status,
                "originalAmount": fx["originalAmount"],
                "originalCurrency": fx["originalCurrency"],
                "convertedAmount": fx["convertedAmount"],
                "convertedCurrency": fx["convertedCurrency"],
                "exchangeRateSource": fx["exchangeRateSource"],
                "bookingUrl": f"https://www.google.com/search?q={h.get('name', '').replace(' ', '+')}+{destination.replace(' ', '+')}",
                "lastChecked": checked_at,
                "image": None,
            }
        )

    return results


def search_flights(
    origin: str,
    destination: str,
    departure_date: str,
    return_date: Optional[str] = None,
    adults: int = 1,
    target_currency: str = "INR",
    max_results: int = 5,
) -> List[dict]:
    """Query Amadeus Flight Offers Search API."""
    origin_code = resolve_iata_code(origin)
    dest_code = resolve_iata_code(destination)

    params = {
        "originLocationCode": origin_code,
        "destinationLocationCode": dest_code,
        "departureDate": departure_date,
        "adults": adults,
        "max": max_results,
    }
    if return_date and return_date >= departure_date:
        params["returnDate"] = return_date

    resp = _amadeus_get("/v2/shopping/flight-offers", params)
    checked_at = _now_iso()
    offers: List[dict] = []

    for item in resp.get("data") or []:
        price_obj = item.get("price") or {}
        orig_total = float(price_obj.get("total", 0)) if price_obj.get("total") else None
        orig_curr = price_obj.get("currency", target_currency)
        fx = convert_price(orig_total, orig_curr, target_currency)

        itineraries = item.get("itineraries") or []
        first_itin = itineraries[0] if itineraries else {}
        segments = first_itin.get("segments") or []
        carrier = segments[0].get("carrierCode", "Airline") if segments else "Airline"
        duration = first_itin.get("duration", "")

        offers.append(
            {
                "id": f"flight_{item.get('id')}",
                "mode": "Flight",
                "provider": f"Amadeus ({carrier})",
                "route": f"{origin_code} → {dest_code}",
                "duration": duration.replace("PT", "").lower() if duration else "See itinerary",
                "seatsAvailable": item.get("numberOfBookableSeats"),
                "availabilityStatus": "Available",
                "priceType": "live",
                "originalAmount": fx["originalAmount"],
                "originalCurrency": fx["originalCurrency"],
                "convertedAmount": fx["convertedAmount"],
                "convertedCurrency": fx["convertedCurrency"],
                "exchangeRateSource": fx["exchangeRateSource"],
                "bookingUrl": f"https://www.google.com/travel/flights?q=Flights+to+{dest_code}+from+{origin_code}+on+{departure_date}",
                "lastChecked": checked_at,
            }
        )

    return offers


def search_activities(
    destination: str,
    radius_km: int = 10,
    target_currency: str = "INR",
    max_results: int = 8,
) -> List[dict]:
    """Query Amadeus Tours and Activities API using destination coordinates."""
    geo = geocode_destination(destination)
    resp = _amadeus_get(
        "/v1/shopping/activities",
        {
            "latitude": geo["lat"],
            "longitude": geo["lon"],
            "radius": radius_km,
        },
    )
    checked_at = _now_iso()
    activities: List[dict] = []

    for item in (resp.get("data") or [])[:max_results]:
        price_obj = item.get("price") or {}
        amount_str = price_obj.get("amount")
        orig_amount = float(amount_str) if amount_str is not None else None
        orig_curr = price_obj.get("currencyCode", target_currency)
        fx = convert_price(orig_amount, orig_curr, target_currency)

        pictures = item.get("pictures") or []
        activities.append(
            {
                "id": f"act_{item.get('id')}",
                "name": item.get("name", "Activity"),
                "category": "Tour / Activity",
                "location": destination,
                "description": (item.get("shortDescription") or "")[:180],
                "image": pictures[0] if pictures else None,
                "provider": "Amadeus",
                "priceType": "live" if orig_amount is not None else "unavailable",
                "availabilityStatus": "Available" if orig_amount is not None else "Price Unavailable",
                "originalAmount": fx["originalAmount"],
                "originalCurrency": fx["originalCurrency"],
                "convertedAmount": fx["convertedAmount"],
                "convertedCurrency": fx["convertedCurrency"],
                "exchangeRateSource": fx["exchangeRateSource"],
                "bookingUrl": item.get("bookingLink"),
                "lastChecked": checked_at,
            }
        )

    return activities

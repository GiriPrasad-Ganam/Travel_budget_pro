"""Modular geocoding location search providers with safe fallbacks and TTL caching."""

from abc import ABC, abstractmethod
import logging
import os
import threading
import time
from typing import Dict, List, Optional, Tuple

import httpx

logger = logging.getLogger(__name__)

PHOTON_API_URL = os.getenv("PHOTON_API_URL", "https://photon.komoot.io/api/")
NOMINATIM_SEARCH_URL = os.getenv(
    "NOMINATIM_SEARCH_URL", "https://nominatim.openstreetmap.org/search"
)
OPENMETEO_GEOCODING_URL = os.getenv(
    "OPENMETEO_GEOCODING_URL", "https://geocoding-api.open-meteo.com/v1/search"
)
USER_AGENT = "TravelBudgetPro/1.0 (+https://github.com/GiriPrasad-Ganam/Travel_budget_pro)"
CACHE_TTL_SECONDS = 600  # 10 minutes
MAX_CACHE_ENTRIES = 256

_SEARCH_CACHE: Dict[str, Tuple[float, List[dict]]] = {}
_NOMINATIM_LOCK = threading.Lock()
_LAST_NOMINATIM_TS = 0.0


def clear_location_cache() -> None:
    """Clear in-memory location search cache (useful in tests)."""
    _SEARCH_CACHE.clear()


def _cache_get(key: str) -> Optional[List[dict]]:
    entry = _SEARCH_CACHE.get(key)
    if not entry:
        return None
    expires_at, value = entry
    if time.time() > expires_at:
        _SEARCH_CACHE.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: List[dict], ttl: int = CACHE_TTL_SECONDS) -> None:
    if len(_SEARCH_CACHE) >= MAX_CACHE_ENTRIES:
        oldest_key = min(_SEARCH_CACHE, key=lambda k: _SEARCH_CACHE[k][0])
        _SEARCH_CACHE.pop(oldest_key, None)
    _SEARCH_CACHE[key] = (time.time() + ttl, value)


def _format_address(name: str, city: str, state: str, country: str) -> str:
    parts: List[str] = []
    for part in (name, city, state, country):
        cleaned = (part or "").strip()
        if cleaned and cleaned.lower() not in {p.lower() for p in parts}:
            parts.append(cleaned)
    return ", ".join(parts) or name


class BaseLocationProvider(ABC):
    """Abstract interface allowing geocoding providers to be swapped cleanly."""

    provider_name: str = "base"

    @abstractmethod
    def search(self, query: str, limit: int = 7) -> List[dict]:
        """Return normalized location suggestions for a user query."""


class PhotonLocationProvider(BaseLocationProvider):
    """OpenStreetMap-based Photon geocoding provider."""

    provider_name = "photon"

    def __init__(self, base_url: str = PHOTON_API_URL, timeout: float = 6.0):
        self.base_url = base_url
        self.timeout = timeout

    def search(self, query: str, limit: int = 7) -> List[dict]:
        cleaned = (query or "").strip()
        if len(cleaned) < 2:
            return []

        clamped_limit = max(1, min(int(limit), 10))
        cache_key = f"{self.provider_name}:{cleaned.lower()}:{clamped_limit}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        try:
            with httpx.Client(
                timeout=self.timeout,
                follow_redirects=True,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            ) as client:
                resp = client.get(
                    self.base_url,
                    params={"q": cleaned, "limit": clamped_limit},
                )
                resp.raise_for_status()
                payload = resp.json()
        except httpx.TimeoutException as exc:
            raise RuntimeError(
                "Location search timed out while contacting the geocoding service. Please try again."
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Location search provider returned HTTP {exc.response.status_code}. Please try again later."
            ) from exc
        except httpx.RequestError as exc:
            raise RuntimeError(
                "Unable to reach the location search service. Check your connection and try again."
            ) from exc
        except ValueError as exc:
            raise RuntimeError("Invalid response received from location search provider.") from exc

        features = payload.get("features") if isinstance(payload, dict) else None
        if not isinstance(features, list):
            return []

        results: List[dict] = []
        seen = set()

        for feat in features:
            if not isinstance(feat, dict):
                continue
            geom = feat.get("geometry") or {}
            coords = geom.get("coordinates") or []
            if not isinstance(coords, list) or len(coords) < 2:
                continue
            try:
                lon = float(coords[0])
                lat = float(coords[1])
            except (TypeError, ValueError):
                continue

            props = feat.get("properties") or {}
            city = (
                props.get("city")
                or props.get("town")
                or props.get("village")
                or props.get("locality")
                or props.get("county")
                or ""
            ).strip()
            state = (props.get("state") or props.get("district") or "").strip()
            country = (props.get("country") or "").strip()
            name = (props.get("name") or city or state or country or cleaned).strip()
            formatted_address = _format_address(name, city, state, country)

            osm_id = props.get("osm_id")
            osm_type = (props.get("osm_type") or "").strip()
            location_id = f"osm:{osm_type}{osm_id}" if osm_id is not None else None
            place_type = (
                props.get("osm_value")
                or props.get("type")
                or props.get("osm_key")
                or ""
            ).strip()

            dedup_key = (
                name.lower(),
                formatted_address.lower(),
                round(lat, 4),
                round(lon, 4),
            )
            if dedup_key in seen:
                continue
            seen.add(dedup_key)

            results.append(
                {
                    "name": name,
                    "city": city,
                    "state": state,
                    "country": country,
                    "formattedAddress": formatted_address,
                    "displayName": formatted_address,
                    "lat": round(lat, 6),
                    "lon": round(lon, 6),
                    "provider": self.provider_name,
                    "locationId": location_id,
                    "placeType": place_type,
                }
            )
            if len(results) >= clamped_limit:
                break

        _cache_set(cache_key, results)
        return results


class NominatimLocationProvider(BaseLocationProvider):
    """OpenStreetMap Nominatim fallback adhering to public usage policy (User-Agent, 1 req/s, caching)."""

    provider_name = "nominatim"

    def __init__(self, base_url: str = NOMINATIM_SEARCH_URL, timeout: float = 8.0):
        self.base_url = base_url
        self.timeout = timeout

    def search(self, query: str, limit: int = 7) -> List[dict]:
        global _LAST_NOMINATIM_TS
        cleaned = (query or "").strip()
        if len(cleaned) < 2:
            return []

        clamped_limit = max(1, min(int(limit), 10))
        cache_key = f"{self.provider_name}:{cleaned.lower()}:{clamped_limit}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        with _NOMINATIM_LOCK:
            now = time.monotonic()
            wait_s = 1.05 - (now - _LAST_NOMINATIM_TS)
            if wait_s > 0:
                time.sleep(wait_s)
            _LAST_NOMINATIM_TS = time.monotonic()

            try:
                with httpx.Client(
                    timeout=self.timeout,
                    follow_redirects=True,
                    headers={
                        "User-Agent": USER_AGENT,
                        "Accept": "application/json",
                        "Accept-Language": "en",
                    },
                ) as client:
                    resp = client.get(
                        self.base_url,
                        params={
                            "q": cleaned,
                            "format": "jsonv2",
                            "addressdetails": 1,
                            "limit": clamped_limit,
                        },
                    )
                    resp.raise_for_status()
                    items = resp.json()
            except httpx.TimeoutException as exc:
                raise RuntimeError("Nominatim location search timed out.") from exc
            except httpx.HTTPStatusError as exc:
                raise RuntimeError(f"Nominatim returned HTTP {exc.response.status_code}.") from exc
            except httpx.RequestError as exc:
                raise RuntimeError("Unable to reach Nominatim location search.") from exc
            except ValueError as exc:
                raise RuntimeError("Invalid JSON response from Nominatim.") from exc

        if not isinstance(items, list):
            return []

        results: List[dict] = []
        seen = set()
        for item in items:
            if not isinstance(item, dict):
                continue
            try:
                lat = float(item["lat"])
                lon = float(item["lon"])
            except (KeyError, TypeError, ValueError):
                continue

            addr = item.get("address") or {}
            city = (
                addr.get("city")
                or addr.get("town")
                or addr.get("village")
                or addr.get("state_district")
                or addr.get("county")
                or ""
            ).strip()
            state = (addr.get("state") or "").strip()
            country = (addr.get("country") or "").strip()
            raw_display = (item.get("display_name") or "").strip()
            name = (
                item.get("name")
                or addr.get("aerodrome")
                or addr.get("station")
                or city
                or (raw_display.split(",")[0].strip() if raw_display else cleaned)
            ).strip()
            formatted_address = _format_address(name, city, state, country)
            osm_id = item.get("osm_id")
            osm_type = (item.get("osm_type") or "")[:1].upper()
            location_id = f"osm:{osm_type}{osm_id}" if osm_id is not None else None
            place_type = (item.get("type") or item.get("category") or "").strip()

            dedup_key = (name.lower(), formatted_address.lower(), round(lat, 4), round(lon, 4))
            if dedup_key in seen:
                continue
            seen.add(dedup_key)

            results.append(
                {
                    "name": name,
                    "city": city,
                    "state": state,
                    "country": country,
                    "formattedAddress": formatted_address,
                    "displayName": formatted_address,
                    "lat": round(lat, 6),
                    "lon": round(lon, 6),
                    "provider": self.provider_name,
                    "locationId": location_id,
                    "placeType": place_type,
                }
            )
            if len(results) >= clamped_limit:
                break

        _cache_set(cache_key, results)
        return results


class OpenMeteoLocationProvider(BaseLocationProvider):
    """Open-Meteo open geocoding fallback (no API key required, CDN-hosted)."""

    provider_name = "open-meteo"

    def __init__(self, base_url: str = OPENMETEO_GEOCODING_URL, timeout: float = 6.0):
        self.base_url = base_url
        self.timeout = timeout

    def search(self, query: str, limit: int = 7) -> List[dict]:
        cleaned = (query or "").strip()
        if len(cleaned) < 2:
            return []

        clamped_limit = max(1, min(int(limit), 10))
        cache_key = f"{self.provider_name}:{cleaned.lower()}:{clamped_limit}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        try:
            with httpx.Client(
                timeout=self.timeout,
                follow_redirects=True,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            ) as client:
                resp = client.get(
                    self.base_url,
                    params={
                        "name": cleaned,
                        "count": clamped_limit,
                        "language": "en",
                        "format": "json",
                    },
                )
                resp.raise_for_status()
                payload = resp.json()
        except httpx.TimeoutException as exc:
            raise RuntimeError("Open-Meteo geocoding timed out.") from exc
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(f"Open-Meteo geocoding returned HTTP {exc.response.status_code}.") from exc
        except httpx.RequestError as exc:
            raise RuntimeError("Unable to reach Open-Meteo geocoding service.") from exc
        except ValueError as exc:
            raise RuntimeError("Invalid JSON response from Open-Meteo geocoding.") from exc

        items = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            return []

        results: List[dict] = []
        seen = set()
        for item in items:
            if not isinstance(item, dict):
                continue
            try:
                lat = float(item["latitude"])
                lon = float(item["longitude"])
            except (KeyError, TypeError, ValueError):
                continue

            name = (item.get("name") or cleaned).strip()
            city = name
            state = (item.get("admin1") or item.get("admin2") or "").strip()
            country = (item.get("country") or "").strip()
            formatted_address = _format_address(name, city, state, country)
            loc_id = item.get("id")
            location_id = f"openmeteo:{loc_id}" if loc_id is not None else None
            place_type = (item.get("feature_code") or "place").strip().lower()

            dedup_key = (name.lower(), formatted_address.lower(), round(lat, 4), round(lon, 4))
            if dedup_key in seen:
                continue
            seen.add(dedup_key)

            results.append(
                {
                    "name": name,
                    "city": city,
                    "state": state,
                    "country": country,
                    "formattedAddress": formatted_address,
                    "displayName": formatted_address,
                    "lat": round(lat, 6),
                    "lon": round(lon, 6),
                    "provider": self.provider_name,
                    "locationId": location_id,
                    "placeType": place_type,
                }
            )
            if len(results) >= clamped_limit:
                break

        _cache_set(cache_key, results)
        return results


class CompositeLocationProvider(BaseLocationProvider):
    """Tries primary provider and falls back to alternative real geocoders on error."""

    def __init__(self, providers: List[BaseLocationProvider]):
        self.providers = providers
        self.provider_name = providers[0].provider_name if providers else "photon"

    def search(self, query: str, limit: int = 7) -> List[dict]:
        cleaned = (query or "").strip()
        if len(cleaned) < 2:
            return []

        clamped_limit = max(1, min(int(limit), 10))
        cache_key = f"composite:{cleaned.lower()}:{clamped_limit}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

        last_error: Optional[RuntimeError] = None
        for idx, provider in enumerate(self.providers):
            try:
                results = provider.search(cleaned, limit=clamped_limit)
                self.provider_name = provider.provider_name
                _cache_set(cache_key, results)
                return results
            except RuntimeError as exc:
                last_error = exc
                cause_msg = f"{type(exc.__cause__).__name__}: {exc.__cause__}" if exc.__cause__ else str(exc)
                logger.warning(
                    "Location provider '%s' failed for query '%s' (%s)%s",
                    provider.provider_name,
                    cleaned,
                    cause_msg,
                    "; trying fallback." if idx + 1 < len(self.providers) else ".",
                )

        if last_error is not None:
            raise RuntimeError(
                "Unable to reach the location search service. Check your connection and try again."
            ) from last_error
        return []


def get_location_provider() -> BaseLocationProvider:
    """Factory returning the configured location geocoding provider with safe fallbacks."""
    provider_key = os.getenv("LOCATION_PROVIDER", "photon").strip().lower()
    providers_by_name = {
        "photon": PhotonLocationProvider(),
        "nominatim": NominatimLocationProvider(),
        "open-meteo": OpenMeteoLocationProvider(),
    }
    ordered = [providers_by_name.get(provider_key, providers_by_name["photon"])]
    for name in ("photon", "nominatim", "open-meteo"):
        if name != ordered[0].provider_name:
            ordered.append(providers_by_name[name])
    return CompositeLocationProvider(ordered)

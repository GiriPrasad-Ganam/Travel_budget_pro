"""Modular geocoding location search providers (Photon OpenStreetMap default)."""

from abc import ABC, abstractmethod
import os
import time
from typing import Dict, List, Optional, Tuple

import httpx

PHOTON_API_URL = os.getenv("PHOTON_API_URL", "https://photon.komoot.io/api/")
USER_AGENT = "TravelBudgetPro/1.0 (https://github.com/travelbudget-pro)"
CACHE_TTL_SECONDS = 600  # 10 minutes
MAX_CACHE_ENTRIES = 256

_SEARCH_CACHE: Dict[str, Tuple[float, List[dict]]] = {}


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


class BaseLocationProvider(ABC):
    """Abstract interface allowing geocoding providers to be swapped cleanly."""

    provider_name: str = "base"

    @abstractmethod
    def search(self, query: str, limit: int = 7) -> List[dict]:
        """Return normalized location suggestions for a user query."""


class PhotonLocationProvider(BaseLocationProvider):
    """OpenStreetMap-based Photon geocoding provider."""

    provider_name = "photon"

    def __init__(self, base_url: str = PHOTON_API_URL, timeout: float = 8.0):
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
            name = (
                props.get("name")
                or city
                or state
                or country
                or cleaned
            ).strip()

            addr_parts: List[str] = []
            for part in (name, city, state, country):
                if part and part.lower() not in {p.lower() for p in addr_parts}:
                    addr_parts.append(part)
            formatted_address = ", ".join(addr_parts) or name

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


def get_location_provider() -> BaseLocationProvider:
    """Factory returning the configured location geocoding provider."""
    provider_key = os.getenv("LOCATION_PROVIDER", "photon").strip().lower()
    if provider_key == "photon":
        return PhotonLocationProvider()
    # Future providers (e.g., Mapbox, Google Places) can be registered here via server-side env keys.
    return PhotonLocationProvider()

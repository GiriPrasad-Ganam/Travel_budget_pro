"""Local transport provider using OSRM (driving, walking, cycling) + explicit fare estimates."""

import os
from typing import List

import httpx

from app.providers.base import logger, make_provider_response
from app.services import places_service
from app.utils.calculations import round_money


def _osrm_profile_route(
    base_url: str,
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    mode: str,
) -> dict:
    profile = {"driving": "driving", "walking": "foot", "cycling": "bike"}.get(mode, "driving")
    url = f"{base_url.rstrip('/')}/route/v1/{profile}/{lon1},{lat1};{lon2},{lat2}"
    with httpx.Client(timeout=10.0) as client:
        resp = client.get(url, params={"overview": "false"})
        resp.raise_for_status()
        data = resp.json()
    routes = data.get("routes") or []
    if not routes:
        raise RuntimeError(f"No {mode} route returned.")
    r = routes[0]
    return {
        "mode": mode,
        "distanceKm": round(float(r.get("distance", 0)) / 1000.0, 2),
        "durationMinutes": round(float(r.get("duration", 0)) / 60.0, 1),
    }


def get_local_transport_options(
    origin: str,
    destination: str,
    total_days: int,
    currency: str = "INR",
) -> dict:
    """Calculate OSRM route metrics (driving/walking/cycling) and clearly labelled fare estimates."""
    osrm_base = os.getenv("OSRM_BASE_URL", "https://router.project-osrm.org").rstrip("/")
    results: List[dict] = []

    try:
        o_geo = places_service.geocode_destination(origin)
        d_geo = places_service.geocode_destination(destination)
        # Local commute sample (5 km around destination) + intercity driving check
        local_lat2 = d_geo["lat"] + 0.03
        local_lon2 = d_geo["lon"] + 0.03

        for mode, rate_per_km, label in [
            ("driving", 18.0, "Local Cab / Auto (Driving)"),
            ("walking", 0.0, "Walking Route"),
            ("cycling", 4.0, "Bicycle / E-Bike Rental"),
        ]:
            try:
                r = _osrm_profile_route(osrm_base, d_geo["lat"], d_geo["lon"], local_lat2, local_lon2, mode)
                est_daily_cost = round_money(r["distanceKm"] * rate_per_km * 3) if rate_per_km > 0 else 0.0
                results.append(
                    {
                        "id": f"osrm_{mode}",
                        "name": label,
                        "mode": mode,
                        "location": destination,
                        "description": (
                            f"Sample {r['distanceKm']} km segment: ~{r['durationMinutes']} min via OSRM. "
                            + (f"Assumes ₹{int(rate_per_km)}/km fare estimate." if rate_per_km > 0 else "Free.")
                        ),
                        "distanceKm": r["distanceKm"],
                        "durationMinutes": r["durationMinutes"],
                        "price": round_money(est_daily_cost * total_days),
                        "currency": currency,
                        "provider": "OSRM + Fare Estimate",
                        "status": "ESTIMATE",
                    }
                )
            except Exception as mode_exc:
                logger.debug("OSRM %s mode skipped: %s", mode, mode_exc)

        intercity_km = places_service.haversine_km(o_geo["lat"], o_geo["lon"], d_geo["lat"], d_geo["lon"])
    except Exception as exc:
        logger.warning("Local transport OSRM calculation failed: %s", exc)
        intercity_km = None

    if not results:
        est_cost = round_money(total_days * 15.0 * 18.0)
        results.append(
            {
                "id": "osrm_fallback_driving",
                "name": "Local Commute Estimate",
                "mode": "driving",
                "location": destination,
                "description": "Assumes ~15 km/day local commute at ₹18/km (OSRM unavailable).",
                "price": est_cost,
                "currency": currency,
                "provider": "Local Fare Estimate",
                "status": "ESTIMATE",
            }
        )

    return make_provider_response(
        provider="OSRM",
        category="local_transport",
        status="ESTIMATE",
        results=results,
        currency=currency,
        message=(
            "Route distances & durations calculated via OSRM; monetary fares are estimates "
            "and not obtained from a live taxi/transit fare API."
            + (f" Intercity distance: {intercity_km} km." if intercity_km else "")
        ),
    )

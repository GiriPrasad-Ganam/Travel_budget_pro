"""Tests for modular external travel providers (Hotelbeds, Duffel, Viator, OpenTripMap, Overpass, OSRM, IRCTC, redBus, Frankfurter)."""

import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.providers import (
    activities as activities_provider,
    attractions as attractions_provider,
    buses as buses_provider,
    currency as currency_provider,
    flights as flights_provider,
    hotels as hotels_provider,
    restaurants as restaurants_provider,
    trains as trains_provider,
    transport as transport_provider,
)
from app.services import places_service, provider_service

client = TestClient(app)


def test_hotelbeds_missing_credentials_and_test_response(monkeypatch):
    monkeypatch.delenv("HOTELBEDS_HOTEL_API_KEY", raising=False)
    monkeypatch.delenv("HOTELBEDS_HOTEL_API_SECRET", raising=False)

    est = hotels_provider.search_hotels("Goa", "2026-12-15", "2026-12-19", travelers=2)
    assert est["status"] == "ESTIMATE"
    assert len(est["results"]) >= 1

    # Mocked Hotelbeds test response
    monkeypatch.setenv("HOTELBEDS_HOTEL_API_KEY", "hb_key")
    monkeypatch.setenv("HOTELBEDS_HOTEL_API_SECRET", "hb_secret")
    monkeypatch.setenv("HOTELBEDS_BASE_URL", "https://api.test.hotelbeds.com")
    monkeypatch.setattr(places_service, "geocode_destination", lambda q: {"lat": 15.29, "lon": 74.12, "displayName": "Goa"})

    class FakeResp:
        status_code = 200
        def raise_for_status(self): pass
        def json(self):
            return {
                "hotels": {
                    "hotels": [
                        {"code": 101, "name": "Test Goa Hotel", "destinationName": "Goa", "categoryName": "4 STARS", "minRate": "4500", "currency": "INR"}
                    ]
                }
            }

    class FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def post(self, *a, **kw): return FakeResp()

    monkeypatch.setattr(hotels_provider.httpx, "Client", FakeClient)
    live = hotels_provider.search_hotels("Goa", "2026-12-15", "2026-12-19", travelers=2)
    assert live["status"] == "TEST"
    assert live["results"][0]["name"] == "Test Goa Hotel"


def test_duffel_flights_test_mode_and_link_only_fallback(monkeypatch):
    monkeypatch.delenv("DUFFEL_ACCESS_TOKEN", raising=False)
    link_res = flights_provider.search_flights("Mumbai", "Goa", "2026-12-15")
    assert link_res["status"] == "LINK_ONLY"
    assert "google.com/travel/flights" in link_res["booking_url"]

    monkeypatch.setenv("DUFFEL_ACCESS_TOKEN", "duffel_test_tok")
    monkeypatch.setenv("DUFFEL_MODE", "test")

    class FakeResp:
        status_code = 200
        def raise_for_status(self): pass
        def json(self):
            return {
                "data": {
                    "offers": [
                        {
                            "id": "off_1",
                            "owner": {"name": "IndiGo"},
                            "total_amount": "4200.00",
                            "total_currency": "INR",
                            "slices": [{"duration": "PT1H15M", "segments": [{"departing_at": "2026-12-15T10:00:00", "arriving_at": "2026-12-15T11:15:00"}]}],
                        }
                    ]
                }
            }

    class FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def post(self, *a, **kw): return FakeResp()

    monkeypatch.setattr(flights_provider.httpx, "Client", FakeClient)
    test_res = flights_provider.search_flights("Mumbai", "Goa", "2026-12-15")
    assert test_res["status"] == "TEST"
    assert test_res["results"][0]["airline"] == "IndiGo"


def test_viator_partner_auth_failure_fallback(monkeypatch):
    monkeypatch.setenv("VIATOR_API_KEY", "bad_key")

    class FakeResp:
        status_code = 403
        def raise_for_status(self): pass

    class FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def post(self, *a, **kw): return FakeResp()

    monkeypatch.setattr(activities_provider.httpx, "Client", FakeClient)
    res = activities_provider.search_activities("Goa", travelers=2)
    assert res["status"] == "ESTIMATE"
    assert "401/403" in res["message"]


def test_trains_and_buses_link_only():
    tr = trains_provider.get_train_links("Mumbai", "Goa", "2026-12-15")
    assert tr["status"] == "LINK_ONLY"
    assert "irctc.co.in" in tr["booking_url"]

    bs = buses_provider.get_bus_links("Mumbai", "Goa", "2026-12-15")
    assert bs["status"] == "LINK_ONLY"
    assert "redbus.in" in bs["booking_url"]


def test_frankfurter_currency_conversion_and_failure(monkeypatch):
    currency_provider.cache_set("frankfurter:USD:INR", {"rate": 84.5, "date": "2026-12-10"}, ttl_seconds=60)
    ok = currency_provider.convert_currency(100, "USD", "INR")
    assert ok["status"] == "LIVE"
    assert ok["results"][0]["converted_amount"] == 8450.0

    # Timeout / unavailable handling
    class TimeoutClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def get(self, *a, **kw):
            raise httpx.TimeoutException("timeout")

    monkeypatch.setattr(currency_provider.httpx, "Client", TimeoutClient)
    fail = currency_provider.convert_currency(100, "JPY", "INR")
    assert fail["status"] == "UNAVAILABLE"

    # Endpoint check
    api_res = client.get("/api/recommendations/currency/convert", params={"amount": 10, "base": "USD", "target": "INR"})
    assert api_res.status_code == 200
    assert api_res.json()["results"][0]["converted_amount"] == 845.0


def test_attractions_restaurants_transport_and_pro_orchestration(monkeypatch):
    monkeypatch.setattr(places_service, "geocode_destination", lambda q: {"lat": 15.29, "lon": 74.12, "displayName": "Goa"})
    monkeypatch.setattr(
        places_service,
        "search_nearby_places",
        lambda lat, lon, category, radius_m=5000: [
            {
                "externalId": f"{category}_1",
                "name": f"Mapped {category}",
                "subType": category,
                "address": "Goa",
                "lat": 15.3,
                "lon": 74.13,
                "distanceKm": 1.1,
                "cuisine": "Seafood" if category == "restaurants" else None,
            }
        ],
    )
    monkeypatch.setattr(
        transport_provider,
        "_osrm_profile_route",
        lambda *a, **kw: {"mode": "driving", "distanceKm": 3.5, "durationMinutes": 9.0},
    )

    plan_pro = provider_service.orchestrate_smart_plan(
        {
            "origin": "Mumbai",
            "destination": "Goa",
            "startDate": "2026-12-15",
            "endDate": "2026-12-19",
            "travelers": 2,
            "totalBudget": 30000,
            "currency": "INR",
            "travelType": "leisure",
            "hotelPreference": "standard",
        },
        user_plan="Pro",
    )
    assert plan_pro["userPlan"] == "Pro"
    assert len(plan_pro["optimizationTips"]) >= 1
    assert set(plan_pro["providers"].keys()) == {
        "hotels",
        "flights",
        "activities",
        "attractions",
        "restaurants",
        "local_transport",
        "trains",
        "buses",
        "currency",
    }

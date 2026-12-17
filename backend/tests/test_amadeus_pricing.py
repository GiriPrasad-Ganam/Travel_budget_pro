"""Tests for Amadeus live pricing, OAuth token reuse/expiry, FX conversion, and Smart Planner integration."""

import time
from fastapi.testclient import TestClient

from app.main import app
from app.services import amadeus_service, currency_service, recommendation_service

client = TestClient(app)


def test_amadeus_oauth_token_reuse_and_expiry(monkeypatch):
    amadeus_service.clear_token_cache()
    monkeypatch.setenv("AMADEUS_API_KEY", "test_key_123")
    monkeypatch.setenv("AMADEUS_API_SECRET", "test_secret_456")

    calls = {"count": 0}

    class FakeResp:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"access_token": f"tok_{calls['count']}", "expires_in": 1800}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, *args, **kwargs):
            calls["count"] += 1
            return FakeResp()

    monkeypatch.setattr(amadeus_service.httpx, "Client", FakeClient)

    t1 = amadeus_service.get_access_token()
    t2 = amadeus_service.get_access_token()
    assert t1 == t2 == "tok_1"
    assert calls["count"] == 1  # Token reused

    # Simulate near-expired token
    amadeus_service._TOKEN_CACHE["expires_at"] = time.time() + 10
    t3 = amadeus_service.get_access_token()
    assert t3 == "tok_2"
    assert calls["count"] == 2


def test_currency_conversion_preserves_original_and_handles_failure(monkeypatch):
    monkeypatch.setattr(currency_service, "get_exchange_rate", lambda src, dst: 90.0 if src == "EUR" else None)

    ok = currency_service.convert_price(100.0, "EUR", "INR")
    assert ok["originalAmount"] == 100.0
    assert ok["originalCurrency"] == "EUR"
    assert ok["convertedAmount"] == 9000.0
    assert ok["convertedCurrency"] == "INR"

    failed = currency_service.convert_price(50.0, "JPY", "INR")
    assert failed["originalAmount"] == 50.0
    assert failed["originalCurrency"] == "JPY"
    assert failed["convertedAmount"] is None


def test_pricing_endpoints_and_smart_planner_live_and_fallback(monkeypatch):
    # 1. Unconfigured credentials -> status reports False and /api/pricing/hotels returns 503
    monkeypatch.setenv("AMADEUS_API_KEY", "your-amadeus-api-key")
    monkeypatch.setenv("AMADEUS_API_SECRET", "your-amadeus-api-secret")

    st = client.get("/api/pricing/status")
    assert st.status_code == 200
    assert st.json()["amadeusConfigured"] is False

    unconf = client.get(
        "/api/pricing/hotels",
        params={"destination": "Goa", "checkInDate": "2026-12-15", "checkOutDate": "2026-12-19", "adults": 2},
    )
    assert unconf.status_code == 503

    # Smart Planner falls back to clearly labelled sample estimates when unconfigured
    plan_unconf = recommendation_service.generate_smart_plan(
        {
            "origin": "Mumbai",
            "destination": "Goa",
            "startDate": "2026-12-15",
            "endDate": "2026-12-19",
            "travelers": 2,
            "totalBudget": 30000,
        }
    )
    assert plan_unconf["liveProviderStatus"] == "unconfigured"

    # 2. Configured credentials with mocked Amadeus responses (including unavailable hotel & FX)
    monkeypatch.setenv("AMADEUS_API_KEY", "live_key")
    monkeypatch.setenv("AMADEUS_API_SECRET", "live_secret")

    monkeypatch.setattr(
        amadeus_service,
        "search_hotels",
        lambda **kwargs: [
            {
                "id": "H1",
                "name": "Goa Live Resort",
                "location": "Goa",
                "provider": "Amadeus",
                "priceType": "live",
                "availabilityStatus": "Available",
                "originalAmount": 120.0,
                "originalCurrency": "EUR",
                "convertedAmount": 10800.0,
                "convertedCurrency": "INR",
                "exchangeRateSource": "open.er-api.com",
                "bookingUrl": "https://example.com/h1",
                "lastChecked": "2026-12-11T06:00:00Z",
                "image": None,
            },
            {
                "id": "H2",
                "name": "Sold Out Suites",
                "location": "Goa",
                "provider": "Amadeus",
                "priceType": "unavailable",
                "availabilityStatus": "Unavailable / No Room Confirmed",
                "originalAmount": None,
                "originalCurrency": "INR",
                "convertedAmount": None,
                "convertedCurrency": "INR",
                "exchangeRateSource": None,
                "bookingUrl": "https://example.com/h2",
                "lastChecked": "2026-12-11T06:00:00Z",
                "image": None,
            },
        ],
    )
    monkeypatch.setattr(
        amadeus_service,
        "search_flights",
        lambda **kwargs: [
            {
                "id": "flight_1",
                "mode": "Flight",
                "provider": "Amadeus (AI)",
                "route": "BOM → GOI",
                "duration": "1h 15m",
                "availabilityStatus": "Available",
                "priceType": "live",
                "originalAmount": 4500.0,
                "originalCurrency": "INR",
                "convertedAmount": 4500.0,
                "convertedCurrency": "INR",
                "bookingUrl": "https://example.com/f1",
                "lastChecked": "2026-12-11T06:00:00Z",
            }
        ],
    )
    monkeypatch.setattr(
        amadeus_service,
        "search_activities",
        lambda **kwargs: [
            {
                "id": "act_1",
                "name": "Dudhsagar Falls Tour",
                "category": "Tour / Activity",
                "location": "Goa",
                "provider": "Amadeus",
                "priceType": "live",
                "availabilityStatus": "Available",
                "originalAmount": 2000.0,
                "originalCurrency": "INR",
                "convertedAmount": 2000.0,
                "convertedCurrency": "INR",
                "bookingUrl": "https://example.com/a1",
                "lastChecked": "2026-12-11T06:00:00Z",
                "image": None,
            }
        ],
    )

    h_res = client.get(
        "/api/pricing/hotels",
        params={"destination": "Goa", "checkInDate": "2026-12-15", "checkOutDate": "2026-12-19", "adults": 2},
    )
    assert h_res.status_code == 200
    assert h_res.json()["count"] == 2
    assert h_res.json()["hotels"][1]["priceType"] == "unavailable"

    f_res = client.get(
        "/api/pricing/flights",
        params={"origin": "Mumbai", "destination": "Goa", "departureDate": "2026-12-15", "adults": 2},
    )
    assert f_res.status_code == 200
    assert f_res.json()["flights"][0]["originalAmount"] == 4500.0

    # Smart Planner with insufficient budget triggers budgetWarnings
    body = recommendation_service.generate_smart_plan(
        {
            "origin": "Mumbai",
            "destination": "Goa",
            "startDate": "2026-12-15",
            "endDate": "2026-12-19",
            "travelers": 2,
            "totalBudget": 10000,
            "includeFlights": True,
        }
    )
    assert body["liveProviderStatus"] == "live"
    assert len(body["budgetWarnings"]) >= 1
    assert body["localTransportEstimate"]["priceType"] == "estimated"

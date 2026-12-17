"""Tests for Gemini-powered Smart Travel Planner, grounding sources, error handling, and Firestore save."""

import json
from types import SimpleNamespace
from fastapi.testclient import TestClient

from app.main import app
from app.services import gemini_service, places_service

client = TestClient(app)


def _sample_gemini_json(total_budget=30000, is_pro=False):
    hotels = [
        {
            "name": f"Goa Stay {i}",
            "location": "Calangute, Goa",
            "category": "standard",
            "approxPricePerNight": 2200,
            "totalEstimatedCost": 8800,
            "facilities": ["Wi-Fi", "Breakfast"],
            "whyRecommended": "Good value near beach" + (" — Detailed Pro comparison" if is_pro else ""),
            "websiteUrl": None,
            "priceStatus": "AI ESTIMATE",
        }
        for i in range(1, 6 if is_pro else 4)
    ]
    return json.dumps(
        {
            "hotels": hotels,
            "restaurants": [
                {
                    "name": "Fisherman's Wharf",
                    "cuisine": "Goan Seafood",
                    "location": "Goa",
                    "approxCostPerPerson": 500,
                    "estimatedTotalCost": 1000,
                    "recommendedDishes": ["Fish Curry"],
                    "whyRecommended": "Popular local spot",
                    "websiteUrl": None,
                    "priceStatus": "AI ESTIMATE",
                }
            ],
            "attractions": [
                {
                    "name": "Aguada Fort",
                    "description": "17th-century Portuguese fort overlooking the Arabian Sea.",
                    "location": "Sinquerim, Goa",
                    "entryFee": "Free",
                    "estimatedDuration": "2 hours",
                    "whyWorthVisiting": "Panoramic coastal views",
                    "priceStatus": "VERIFIED SOURCE",
                }
            ],
            "activities": [
                {
                    "name": "Mandovi River Cruise",
                    "description": "Evening sunset cruise",
                    "approxCostPerPerson": 600,
                    "duration": "2 hours",
                    "location": "Panaji, Goa",
                    "suitability": "leisure",
                    "priceStatus": "AI ESTIMATE",
                }
            ],
            "transportOptions": [
                {
                    "mode": "Train",
                    "description": "Konkan Kanya Express",
                    "estimatedCost": 2500,
                    "distanceInfo": "580 km",
                    "durationInfo": "9h",
                    "priceStatus": "AI ESTIMATE",
                }
            ],
            "itinerary": [
                {
                    "dayNumber": 1,
                    "date": "2026-12-15",
                    "morning": "Arrive and check in",
                    "afternoon": "Visit Aguada Fort",
                    "evening": "Sunset at Calangute Beach",
                    "recommendedRestaurants": ["Fisherman's Wharf"],
                    "suggestedTransport": "Local cab",
                    "estimatedDailyExpense": 4500,
                }
            ],
            "budgetBreakdown": {
                "Accommodation": 8800,
                "Food": 5000,
                "Transportation": 2500,
                "LocalTransport": 2000,
                "Activities": 3000,
                "Shopping": 2000,
                "EmergencyReserve": 3000,
            },
            "optimizationTips": ["Book train early"] if is_pro else [],
            "alternativeItineraryNote": "Consider South Goa beaches for quieter stay" if is_pro else None,
        }
    )


def _patch_fake_genai(monkeypatch, response_text=None, exc_to_raise=None):
    gemini_service.clear_gemini_cache()

    class FakeModels:
        async def generate_content(self, **kwargs):
            if exc_to_raise:
                raise exc_to_raise
            chunk_web = SimpleNamespace(web=SimpleNamespace(uri="https://example.com/goa", title="Goa Guide"), maps=None)
            chunk_maps = SimpleNamespace(web=None, maps=SimpleNamespace(uri="https://maps.google.com/?q=Goa", title="Aguada Fort"))
            meta = SimpleNamespace(grounding_chunks=[chunk_web, chunk_maps])
            cand = SimpleNamespace(grounding_metadata=meta)
            return SimpleNamespace(text=response_text, candidates=[cand])

    class FakeClient:
        def __init__(self, **kwargs):
            self.aio = SimpleNamespace(models=FakeModels())

    monkeypatch.setattr(gemini_service.genai, "Client", FakeClient)


def test_missing_gemini_key_falls_back_cleanly(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(places_service, "geocode_destination", lambda q: {"lat": 15.29, "lon": 74.12, "displayName": q})

    res = client.post(
        "/api/recommendations/generate",
        json={
            "origin": "Mumbai",
            "destination": "Goa",
            "startDate": "2026-12-15",
            "endDate": "2026-12-19",
            "travelers": 2,
            "totalBudget": 30000,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["geminiStatus"] == "UNCONFIGURED"
    assert "allocations" in body
    assert len(body["recommendations"]["hotels"]) >= 6
    assert len(body["recommendations"]["restaurants"]) >= 6
    assert len(body["recommendations"]["activities"]) >= 6
    assert "google.com/maps/search" in body["recommendations"]["hotels"][0]["googleMapsUrl"]
    assert "google.com/travel/flights" in body["transportSearchLinks"]["Flight"]
    assert "irctc.co.in" in body["transportSearchLinks"]["Train"]
    assert "redbus.in" in body["transportSearchLinks"]["Bus"]


def test_valid_gemini_key_basic_pro_grounding_and_firestore_save(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "valid_test_key_123")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    monkeypatch.setattr(places_service, "geocode_destination", lambda q: {"lat": 15.29, "lon": 74.12, "displayName": q})

    # Basic plan
    client.put("/api/auth/profile", json={"plan": "Basic"})
    _patch_fake_genai(monkeypatch, response_text=_sample_gemini_json(is_pro=False))

    res_basic = client.post(
        "/api/recommendations/generate",
        json={
            "origin": "Mumbai",
            "destination": "Goa",
            "startDate": "2026-12-15",
            "endDate": "2026-12-19",
            "travelers": 2,
            "totalBudget": 30000,
        },
    )
    assert res_basic.status_code == 200
    b = res_basic.json()
    assert b["geminiStatus"] == "LIVE_GEMINI"
    assert b["googleSearchGrounded"] is True
    assert b["googleMapsGrounded"] is True
    assert len(b["groundingSources"]) == 2
    assert len(b["recommendations"]["hotels"]) == 3
    assert "google.com/maps/search" in b["recommendations"]["hotels"][0]["googleMapsUrl"]
    assert "google.com/maps/search" in b["recommendations"]["restaurants"][0]["googleMapsUrl"]
    assert "google.com/maps/search" in b["recommendations"]["activities"][0]["googleMapsUrl"]
    assert len(b["recommendations"]["transport"]) == 3  # Flight, Train, Bus ensured
    assert len(b["itinerary"]) == 1
    assert b["plannedTotal"] == 26300.0
    assert b["remainingBudget"] == 3700.0

    # Pro plan
    client.put("/api/auth/profile", json={"plan": "Pro"})
    _patch_fake_genai(monkeypatch, response_text=_sample_gemini_json(is_pro=True))
    res_pro = client.post(
        "/api/recommendations/generate",
        json={
            "origin": "Mumbai",
            "destination": "Goa",
            "startDate": "2026-12-15",
            "endDate": "2026-12-19",
            "travelers": 2,
            "totalBudget": 30000,
        },
    )
    assert res_pro.status_code == 200
    p = res_pro.json()
    assert len(p["recommendations"]["hotels"]) == 5
    assert len(p["optimizationTips"]) >= 1

    # Save plan to Firestore & retrieve
    save_res = client.post(
        "/api/recommendations/save-plan",
        json={
            "tripName": "Gemini Goa Plan",
            "origin": "Mumbai",
            "destination": "Goa",
            "startDate": "2026-12-15",
            "endDate": "2026-12-19",
            "travelers": 2,
            "totalBudget": 30000,
            "currency": "INR",
            "categoryAllocations": b["allocations"],
            "selectedHotel": b["defaultSelection"]["hotel"],
            "selectedTransport": b["defaultSelection"]["transport"],
            "selectedRestaurants": b["defaultSelection"]["restaurants"],
            "selectedActivities": b["defaultSelection"]["activities"],
        },
    )
    assert save_res.status_code == 201
    trip_id = save_res.json()["id"]
    fetched = client.get(f"/api/trips/{trip_id}")
    assert fetched.status_code == 200
    assert fetched.json()["tripName"] == "Gemini Goa Plan"
    client.delete(f"/api/trips/{trip_id}")


def test_gemini_error_modes_invalid_key_quota_timeout_and_bad_json(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test_key_err")
    monkeypatch.setattr(places_service, "geocode_destination", lambda q: {"lat": 15.29, "lon": 74.12, "displayName": q})

    payload = {
        "origin": "Mumbai",
        "destination": "Goa",
        "startDate": "2026-12-15",
        "endDate": "2026-12-19",
        "travelers": 2,
        "totalBudget": 30000,
    }

    for err_msg, expected_sub in [
        ("401 API_KEY_INVALID", "Invalid Gemini API key"),
        ("429 RESOURCE_EXHAUSTED daily limit per day reached", "daily quota"),
        ("429 RESOURCE_EXHAUSTED rate limit", "temporary rate limit"),
        ("Request timed out", "timed out"),
    ]:
        _patch_fake_genai(monkeypatch, exc_to_raise=RuntimeError(err_msg))
        r = client.post("/api/recommendations/generate", json=payload)
        assert r.status_code == 200
        assert r.json()["geminiStatus"] == "ERROR_FALLBACK"
        assert expected_sub.lower() in r.json()["geminiError"].lower()

    # Invalid JSON from Gemini
    _patch_fake_genai(monkeypatch, response_text="not valid json {{{")
    r_bad = client.post("/api/recommendations/generate", json=payload)
    assert r_bad.status_code == 200
    assert r_bad.json()["geminiStatus"] == "ERROR_FALLBACK"
    assert "invalid response format" in r_bad.json()["geminiError"].lower()


def test_gemini_one_way_vs_round_trip_transport(monkeypatch):
    from app.dependencies import get_current_user
    from app.main import app

    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-gemini-key")
    monkeypatch.setattr(places_service, "geocode_destination", lambda q: {"lat": 15.29, "lon": 74.12, "displayName": q})
    prev_override = app.dependency_overrides.get(get_current_user)
    if prev_override is None:
        app.dependency_overrides[get_current_user] = lambda: {
            "uid": "test-user-gemini-rt",
            "email": "gemini@example.com",
            "name": "Gemini Test User",
        }
    try:
        sample = json.loads(_sample_gemini_json())
        sample["returnTransportOptions"] = [
            {
                **item,
                "title": f"Return {item.get('mode', 'Transport')}",
                "route": "Goa -> Hyderabad",
            }
            for item in sample.get("transportOptions", [])
        ]
        _patch_fake_genai(monkeypatch, response_text=json.dumps(sample))

        # 1. One-Way journey should suppress return transport
        one_way_res = client.post(
            "/api/recommendations/generate",
            json={
                "tripType": "one_way",
                "origin": "Hyderabad",
                "destination": "Goa",
                "startDate": "2026-12-20",
                "endDate": None,
                "travelers": 2,
                "totalBudget": 25000,
                "currency": "INR",
            },
        )
        assert one_way_res.status_code == 200
        ow_body = one_way_res.json()
        assert ow_body["tripSummary"]["tripType"] == "one_way"
        assert len(ow_body["recommendations"]["outboundTransport"]) >= 1
        assert ow_body["recommendations"]["returnTransport"] == []
        assert ow_body["defaultSelection"]["returnTransport"] is None

        # 2. Round Trip journey should populate separate outbound and return transport
        round_res = client.post(
            "/api/recommendations/generate",
            json={
                "tripType": "round_trip",
                "origin": "Hyderabad",
                "destination": "Goa",
                "startDate": "2026-12-20",
                "endDate": "2026-12-24",
                "travelers": 2,
                "totalBudget": 35000,
                "currency": "INR",
            },
        )
        assert round_res.status_code == 200
        rt_body = round_res.json()
        assert rt_body["tripSummary"]["tripType"] == "round_trip"
        assert len(rt_body["recommendations"]["outboundTransport"]) >= 1
        assert len(rt_body["recommendations"]["returnTransport"]) >= 1
        assert rt_body["defaultSelection"]["returnTransport"] is not None

        # 3. Save One-Way plan and verify Firestore persistence without endDate
        save_res = client.post(
            "/api/recommendations/save-plan",
            json={
                "tripType": "one_way",
                "tripName": "Hyderabad to Goa One-Way",
                "origin": "Hyderabad",
                "destination": "Goa",
                "startDate": "2026-12-20",
                "endDate": None,
                "travelers": 2,
                "totalBudget": 25000,
                "currency": "INR",
                "categoryAllocations": rt_body["allocations"],
                "selectedHotel": ow_body["recommendations"]["hotels"][0],
                "selectedOutboundTransport": ow_body["recommendations"]["outboundTransport"][0],
                "selectedReturnTransport": None,
                "selectedRestaurants": [],
                "selectedActivities": [],
                "customExpenses": [],
            },
        )
        assert save_res.status_code == 201
        saved_trip_id = save_res.json()["id"]
        fetched = client.get(f"/api/trips/{saved_trip_id}")
        assert fetched.status_code == 200
        fetched_data = fetched.json()
        assert fetched_data["tripType"] == "one_way"
        assert fetched_data["endDate"] is None
        assert fetched_data["selectedPlan"]["returnTransport"] is None
        client.delete(f"/api/trips/{saved_trip_id}")
    finally:
        if prev_override is None:
            app.dependency_overrides.pop(get_current_user, None)

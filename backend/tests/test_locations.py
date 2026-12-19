"""Tests for Photon location search API, validation, and trip coordinate persistence."""

from contextlib import contextmanager
import httpx
from fastapi.testclient import TestClient

from app.dependencies import get_current_user, get_db
from app.main import app
from app.providers import locations as location_provider

client = TestClient(app)


class _FakeSnap:
    def __init__(self, doc_id: str, data: dict | None):
        self.id = doc_id
        self._data = data
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class _FakeDocRef:
    def __init__(self, store: dict, doc_id: str):
        self._store = store
        self.id = doc_id

    @property
    def reference(self):
        return self

    def get(self):
        return _FakeSnap(self.id, self._store.get(self.id))

    def update(self, updates: dict):
        if self.id in self._store:
            self._store[self.id].update(updates)

    def delete(self):
        self._store.pop(self.id, None)


class _FakeQuery:
    def __init__(self, store: dict, filters: list | None = None):
        self._store = store
        self._filters = filters or []

    def where(self, field: str, op: str, value):
        return _FakeQuery(self._store, [*self._filters, (field, op, value)])

    def stream(self):
        out = []
        for doc_id, data in list(self._store.items()):
            matched = True
            for field, op, value in self._filters:
                if op == "==" and data.get(field) != value:
                    matched = False
                    break
            if matched:
                ref = _FakeDocRef(self._store, doc_id)
                snap = _FakeSnap(doc_id, data)
                snap.reference = ref
                out.append(snap)
        return out


class _FakeCollection(_FakeQuery):
    def __init__(self, store: dict):
        super().__init__(store)
        self._counter = 0

    def add(self, data: dict):
        self._counter += 1
        doc_id = f"loc-trip-{self._counter}"
        self._store[doc_id] = dict(data)
        ref = _FakeDocRef(self._store, doc_id)
        return None, ref

    def document(self, doc_id: str):
        return _FakeDocRef(self._store, doc_id)


class _FakeFirestore:
    def __init__(self):
        self._collections: dict[str, dict] = {}
        self._col_objs: dict[str, _FakeCollection] = {}

    def collection(self, name: str):
        if name not in self._col_objs:
            self._collections[name] = {}
            self._col_objs[name] = _FakeCollection(self._collections[name])
        return self._col_objs[name]


@contextmanager
def _override_auth_and_db(fake_db: _FakeFirestore):
    prev_user = app.dependency_overrides.get(get_current_user)
    prev_db = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_current_user] = lambda: {
        "uid": "loc-test-user",
        "email": "loc@example.com",
        "name": "Location Test User",
    }
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        yield
    finally:
        if prev_user is None:
            app.dependency_overrides.pop(get_current_user, None)
        else:
            app.dependency_overrides[get_current_user] = prev_user
        if prev_db is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = prev_db


def test_photon_location_search_caching_empty_and_error(monkeypatch):
    location_provider.clear_location_cache()
    fake_db = _FakeFirestore()
    calls = []

    class FakeResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "type": "FeatureCollection",
                "features": [
                    {
                        "geometry": {"coordinates": [78.474061, 17.360589], "type": "Point"},
                        "properties": {
                            "osm_type": "N",
                            "osm_id": 1001,
                            "name": "Hyderabad",
                            "city": "Hyderabad",
                            "state": "Telangana",
                            "country": "India",
                            "osm_value": "city",
                        },
                    },
                    {
                        "geometry": {"coordinates": [78.429385, 17.240263], "type": "Point"},
                        "properties": {
                            "osm_type": "W",
                            "osm_id": 2002,
                            "name": "Rajiv Gandhi International Airport",
                            "city": "Hyderabad",
                            "state": "Telangana",
                            "country": "India",
                            "osm_value": "aerodrome",
                        },
                    },
                    {
                        "geometry": {"coordinates": [78.4671, 17.3908], "type": "Point"},
                        "properties": {
                            "osm_type": "N",
                            "osm_id": 3003,
                            "name": "Hyderabad Deccan Railway Station",
                            "city": "Hyderabad",
                            "state": "Telangana",
                            "country": "India",
                            "osm_value": "station",
                        },
                    },
                ],
            }

    class FakeHttpClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, params=None):
            calls.append((url, dict(params or {})))
            query_val = (params or {}).get("q") or (params or {}).get("name")
            if query_val == "NoMatchPlaceXYZ":
                return type("Empty", (), {"raise_for_status": lambda s: None, "json": lambda s: {"features": []}})()
            if query_val == "TimeoutPlace":
                raise httpx.TimeoutException("timed out")
            return FakeResp()

    monkeypatch.setattr(location_provider.httpx, "Client", FakeHttpClient)

    with _override_auth_and_db(fake_db):
        # 1. Short query rejected cleanly
        short_res = client.get("/api/locations/search", params={"q": "H"})
        assert short_res.status_code == 422

        # 2. Valid Photon search returns cities, airports, stations with coordinates
        res = client.get("/api/locations/search", params={"q": "Hyd", "limit": 7})
        assert res.status_code == 200
        body = res.json()
        assert body["provider"] == "photon"
        assert body["count"] == 3
        assert body["results"][0]["name"] == "Hyderabad"
        assert body["results"][0]["state"] == "Telangana"
        assert body["results"][0]["country"] == "India"
        assert body["results"][0]["lat"] == 17.360589
        assert body["results"][0]["lon"] == 78.474061
        assert body["results"][0]["locationId"] == "osm:N1001"
        assert "Hyderabad Deccan Railway Station" in [r["name"] for r in body["results"]]
        assert len(calls) == 1
        assert calls[0][1]["limit"] == 7

        # 3. Repeated identical search hits cache instead of external HTTP
        res_cached = client.get("/api/locations/search", params={"q": "hyd", "limit": 7})
        assert res_cached.status_code == 200
        assert res_cached.json()["count"] == 3
        assert len(calls) == 1

        # 4. Empty results return clean empty list without fake fallback
        empty_res = client.get("/api/locations/search", params={"q": "NoMatchPlaceXYZ"})
        assert empty_res.status_code == 200
        assert empty_res.json()["results"] == []

        # 5. Network/timeout failure returns 503 cleanly without fake locations
        err_res = client.get("/api/locations/search", params={"q": "TimeoutPlace"})
        assert err_res.status_code == 503


def test_trip_coordinates_persistence_same_location_validation_and_legacy_compat():
    fake_db = _FakeFirestore()
    with _override_auth_and_db(fake_db):
        # 1. Create trip with selected coordinates & full metadata
        payload = {
            "tripType": "round_trip",
            "tripName": "Hyderabad to Goa Getaway",
            "origin": "Hyderabad",
            "originLat": 17.360589,
            "originLon": 78.474061,
            "originDetails": {
                "name": "Hyderabad",
                "city": "Hyderabad",
                "state": "Telangana",
                "country": "India",
                "formattedAddress": "Hyderabad, Telangana, India",
                "lat": 17.360589,
                "lon": 78.474061,
                "provider": "photon",
                "locationId": "osm:N1001",
            },
            "destination": "Goa",
            "destinationLat": 15.299326,
            "destinationLon": 74.123996,
            "destinationDetails": {
                "name": "Goa",
                "city": "",
                "state": "Goa",
                "country": "India",
                "formattedAddress": "Goa, India",
                "lat": 15.299326,
                "lon": 74.123996,
                "provider": "photon",
                "locationId": "osm:R1997192",
            },
            "startDate": "2026-12-20",
            "endDate": "2026-12-24",
            "travelers": 2,
            "totalBudget": 30000,
            "currency": "INR",
        }
        create_res = client.post("/api/trips", json=payload)
        assert create_res.status_code == 201
        created = create_res.json()
        assert created["originLat"] == 17.360589
        assert created["originLon"] == 78.474061
        assert created["originDetails"]["locationId"] == "osm:N1001"
        assert created["destinationLat"] == 15.299326
        assert created["destinationDetails"]["formattedAddress"] == "Goa, India"

        # 2. Fetch back from Firestore mock and confirm coordinates persisted
        fetch_res = client.get(f"/api/trips/{created['id']}")
        assert fetch_res.status_code == 200
        fetched = fetch_res.json()
        assert fetched["originLat"] == 17.360589
        assert fetched["destinationLon"] == 74.123996

        # 3. Editing origin text without new coordinates clears stale origin coordinates
        upd_res = client.put(f"/api/trips/{created['id']}", json={"origin": "Secunderabad"})
        assert upd_res.status_code == 200
        updated = upd_res.json()
        assert updated["origin"] == "Secunderabad"
        assert updated["originLat"] is None
        assert updated["originDetails"] is None

        # 4. Prevent selecting the same origin and destination (name or coordinates)
        same_res = client.post(
            "/api/trips",
            json={
                "tripType": "one_way",
                "tripName": "Invalid Same Place",
                "origin": "Hyderabad",
                "destination": "hyderabad",
                "startDate": "2026-12-20",
                "travelers": 1,
                "totalBudget": 5000,
            },
        )
        assert same_res.status_code == 422

        # 5. Legacy trip without coordinates remains supported
        legacy_res = client.post(
            "/api/trips",
            json={
                "tripType": "one_way",
                "tripName": "Legacy Trip",
                "origin": "Mumbai",
                "destination": "Pune",
                "startDate": "2026-12-22",
                "travelers": 2,
                "totalBudget": 8000,
            },
        )
        assert legacy_res.status_code == 201
        assert legacy_res.json()["originLat"] is None
        assert legacy_res.json()["destinationLat"] is None


def test_location_provider_fallbacks_when_photon_fails(monkeypatch):
    location_provider.clear_location_cache()
    fake_db = _FakeFirestore()
    attempted_urls = []

    class FakeHttpClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, params=None):
            attempted_urls.append(url)
            if "photon.komoot.io" in url:
                raise httpx.ConnectError("photon blocked or unreachable")
            if "nominatim.openstreetmap.org" in url:
                # Simulate Nominatim also temporarily unavailable on cloud host for 'Goa'
                if (params or {}).get("q") == "Goa":
                    raise httpx.ConnectError("nominatim unreachable")
                return type(
                    "NomResp",
                    (),
                    {
                        "raise_for_status": lambda s: None,
                        "json": lambda s: [
                            {
                                "osm_type": "relation",
                                "osm_id": 7888990,
                                "name": "Mumbai",
                                "display_name": "Mumbai, Maharashtra, India",
                                "lat": "19.054999",
                                "lon": "72.869204",
                                "type": "city",
                                "address": {
                                    "city": "Mumbai",
                                    "state": "Maharashtra",
                                    "country": "India",
                                },
                            }
                        ],
                    },
                )()
            # Open-Meteo fallback succeeds
            return type(
                "OmResp",
                (),
                {
                    "raise_for_status": lambda s: None,
                    "json": lambda s: {
                        "results": [
                            {
                                "id": 1271157,
                                "name": "Goa",
                                "latitude": 15.3333,
                                "longitude": 74.0833,
                                "admin1": "Goa",
                                "country": "India",
                                "feature_code": "ADM1",
                            }
                        ]
                    },
                },
            )()

    monkeypatch.setattr(location_provider.httpx, "Client", FakeHttpClient)

    with _override_auth_and_db(fake_db):
        # Case 1: Photon fails -> Nominatim fallback succeeds for Mumbai
        r1 = client.get("/api/locations/search", params={"q": "Mumbai", "limit": 7})
        assert r1.status_code == 200
        b1 = r1.json()
        assert b1["provider"] == "nominatim"
        assert b1["results"][0]["name"] == "Mumbai"
        assert b1["results"][0]["state"] == "Maharashtra"
        assert b1["results"][0]["country"] == "India"
        assert b1["results"][0]["lat"] == 19.054999

        # Case 2: Both Photon & Nominatim fail -> Open-Meteo fallback succeeds for Goa
        r2 = client.get("/api/locations/search", params={"q": "Goa", "limit": 7})
        assert r2.status_code == 200
        b2 = r2.json()
        assert b2["provider"] == "open-meteo"
        assert b2["results"][0]["name"] == "Goa"
        assert b2["results"][0]["country"] == "India"
        assert b2["results"][0]["lat"] == 15.3333

    assert any("photon.komoot.io" in u for u in attempted_urls)
    assert any("nominatim.openstreetmap.org" in u for u in attempted_urls)
    assert any("open-meteo.com" in u for u in attempted_urls)

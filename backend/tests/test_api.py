"""FastAPI endpoint tests using an in-memory Firestore mock and auth override."""

import uuid
from fastapi.testclient import TestClient

from app.dependencies import get_current_user, get_db
from app.main import app


class FakeDocSnapshot:
    def __init__(self, doc_id: str, data: dict | None, ref=None):
        self.id = doc_id
        self._data = data
        self.reference = ref

    @property
    def exists(self) -> bool:
        return self._data is not None

    def to_dict(self) -> dict | None:
        return dict(self._data) if self._data is not None else None


class FakeQuery:
    def __init__(self, docs_dict: dict, filters: list | None = None, parent_collection=None):
        self._docs = docs_dict
        self._filters = filters or []
        self._parent = parent_collection

    def where(self, field: str, op: str, value):
        return FakeQuery(self._docs, [*self._filters, (field, op, value)], self._parent)

    def stream(self):
        results = []
        for doc_id, data in list(self._docs.items()):
            match = True
            for field, op, val in self._filters:
                if op == "==" and data.get(field) != val:
                    match = False
                    break
            if match:
                results.append(
                    FakeDocSnapshot(doc_id, data, ref=FakeDocRef(self._docs, doc_id))
                )
        return results


class FakeDocRef:
    def __init__(self, store: dict, doc_id: str, subcollections: dict | None = None):
        self._store = store
        self.id = doc_id
        self._subcollections = subcollections if subcollections is not None else {}

    def get(self):
        return FakeDocSnapshot(self.id, self._store.get(self.id), ref=self)

    def set(self, data: dict):
        self._store[self.id] = dict(data)

    def update(self, updates: dict):
        if self.id in self._store:
            self._store[self.id].update(updates)

    def delete(self):
        self._store.pop(self.id, None)

    def collection(self, name: str):
        key = f"{self.id}:{name}"
        if key not in self._subcollections:
            self._subcollections[key] = {}
        return FakeCollection(self._subcollections[key], self._subcollections)


class FakeCollection:
    def __init__(self, store: dict, subcollections: dict):
        self._store = store
        self._subcollections = subcollections

    def document(self, doc_id: str):
        return FakeDocRef(self._store, doc_id, self._subcollections)

    def add(self, data: dict):
        doc_id = uuid.uuid4().hex[:12]
        self._store[doc_id] = dict(data)
        return None, FakeDocRef(self._store, doc_id, self._subcollections)

    def where(self, field: str, op: str, value):
        return FakeQuery(self._store, [(field, op, value)], self)

    def stream(self):
        return FakeQuery(self._store).stream()


class FakeBatch:
    def __init__(self):
        self._ops = []

    def set(self, ref, data: dict):
        self._ops.append(("set", ref, data))

    def update(self, ref, updates: dict):
        self._ops.append(("update", ref, updates))

    def delete(self, ref):
        self._ops.append(("delete", ref, None))

    def commit(self):
        for kind, ref, payload in self._ops:
            if kind == "set":
                ref.set(payload)
            elif kind == "update":
                ref.update(payload)
            elif kind == "delete":
                ref.delete()


class FakeFirestore:
    def __init__(self):
        self._collections: dict[str, dict] = {}
        self._subcollections: dict[str, dict] = {}

    def collection(self, name: str):
        if name not in self._collections:
            self._collections[name] = {}
        return FakeCollection(self._collections[name], self._subcollections)

    def batch(self):
        return FakeBatch()


fake_db = FakeFirestore()
CURRENT_UID = "test-user-1"


def override_get_db():
    return fake_db


def override_get_user():
    return {"uid": CURRENT_UID, "email": "traveler@example.com", "name": "Test Traveler"}


app.dependency_overrides[get_db] = override_get_db
app.dependency_overrides[get_current_user] = override_get_user

client = TestClient(app)


def test_health_and_root():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_trip_and_expense_lifecycle_and_user_isolation():
    global CURRENT_UID
    CURRENT_UID = "user-alpha"

    # Invalid trip dates should fail Pydantic validation (422)
    bad_trip = client.post(
        "/api/trips",
        json={
            "tripName": "Bad Dates",
            "origin": "Delhi",
            "destination": "Goa",
            "startDate": "2026-12-20",
            "endDate": "2026-12-15",
            "travelers": 2,
            "totalBudget": 30000,
        },
    )
    assert bad_trip.status_code == 422

    # Create valid trip
    create_res = client.post(
        "/api/trips",
        json={
            "tripName": "Goa Winter Escape",
            "origin": "Mumbai",
            "destination": "Goa",
            "startDate": "2026-12-15",
            "endDate": "2026-12-19",
            "travelers": 2,
            "totalBudget": 30000,
            "currency": "INR",
        },
    )
    assert create_res.status_code == 201
    trip_id = create_res.json()["id"]

    # Add expense
    exp_res = client.post(
        "/api/expenses",
        json={
            "tripId": trip_id,
            "title": "Hotel Deposit",
            "amount": 9000,
            "category": "Accommodation",
            "date": "2026-12-15",
            "paymentMethod": "UPI",
        },
    )
    assert exp_res.status_code == 201

    # Check budget summary & analytics
    budget_res = client.get(f"/api/budget/{trip_id}")
    assert budget_res.status_code == 200
    assert budget_res.json()["totalExpenses"] == 9000.0
    assert budget_res.json()["remainingBudget"] == 21000.0

    analytics_res = client.get(f"/api/analytics/{trip_id}")
    assert analytics_res.status_code == 200
    assert analytics_res.json()["highestSpendingCategory"]["category"] == "Accommodation"

    # Verify user isolation: another user cannot access user-alpha's trip
    CURRENT_UID = "user-beta"
    forbidden_res = client.get(f"/api/trips/{trip_id}")
    assert forbidden_res.status_code == 404

    CURRENT_UID = "user-alpha"
    del_res = client.delete(f"/api/trips/{trip_id}")
    assert del_res.status_code == 200


def test_smart_planner_and_group_split(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    plan_res = client.post(
        "/api/recommendations/generate",
        json={
            "origin": "Bengaluru",
            "destination": "Goa",
            "startDate": "2026-12-15",
            "endDate": "2026-12-19",
            "travelers": 2,
            "totalBudget": 30000,
            "currency": "INR",
            "travelType": "leisure",
            "hotelPreference": "standard",
            "foodPreference": "any",
        },
    )
    assert plan_res.status_code == 200
    data = plan_res.json()
    assert data["allocations"]["Accommodation"] == 9000.0
    assert len(data["recommendations"]["hotels"]) >= 3

    recalc_res = client.post(
        "/api/recommendations/recalculate",
        json={
            "totalBudget": 30000,
            "selectedHotelCost": 12000,
            "selectedTransportCost": 2500,
            "selectedRestaurantsCost": 1500,
            "selectedActivitiesCost": 1000,
        },
    )
    assert recalc_res.status_code == 200
    assert recalc_res.json()["remainingBudget"] == 13000.0

    # Group expenses
    grp_res = client.post(
        "/api/groups",
        json={"groupName": "Goa Squad", "members": ["Asha", "Rahul", "Vikram"], "currency": "INR"},
    )
    assert grp_res.status_code == 201
    grp_id = grp_res.json()["id"]

    gexp_res = client.post(
        f"/api/groups/{grp_id}/expenses",
        json={
            "title": "Dinner",
            "amount": 3000,
            "paidBy": "Asha",
            "participants": ["Asha", "Rahul", "Vikram"],
            "splitType": "equal",
            "date": "2026-12-16",
            "category": "Food",
        },
    )
    assert gexp_res.status_code == 201

    bal_res = client.get(f"/api/groups/{grp_id}/balances")
    assert bal_res.status_code == 200
    assert bal_res.json()["balances"]["Asha"] == 2000.0
    assert len(bal_res.json()["settlements"]) == 2


def test_settings_preferences_thresholds_and_notifications():
    global CURRENT_UID
    CURRENT_UID = "settings-user-1"

    # 1. Update display name and currency
    prof_res = client.put(
        "/api/auth/profile",
        json={"displayName": "Asha Traveler", "preferredCurrency": "USD"},
    )
    assert prof_res.status_code == 200
    assert prof_res.json()["displayName"] == "Asha Traveler"
    assert prof_res.json()["preferredCurrency"] == "USD"

    # 2. Invalid ascending-order thresholds should fail validation (422)
    bad_thresh = client.put(
        "/api/auth/settings/alerts",
        json={
            "warning_50": 80,
            "warning_75": 70,
            "critical_90": 90,
            "exceeded_100": 100,
        },
    )
    assert bad_thresh.status_code == 422

    # Out-of-range threshold should fail validation (422)
    bad_range = client.put(
        "/api/auth/settings/alerts",
        json={
            "warning_50": 0,
            "warning_75": 75,
            "critical_90": 90,
            "exceeded_100": 100,
        },
    )
    assert bad_range.status_code == 422

    # 3. Valid custom thresholds should save and be used by Budget Manager
    good_thresh = client.put(
        "/api/auth/settings/alerts",
        json={
            "warning_50": 40,
            "warning_75": 60,
            "critical_90": 80,
            "exceeded_100": 100,
            "preferredCurrency": "EUR",
        },
    )
    assert good_thresh.status_code == 200
    assert good_thresh.json()["alertThresholds"]["warning_75"] == 60.0
    assert good_thresh.json()["preferredCurrency"] == "EUR"

    # Create a trip and spend 65% -> should trigger Warning using custom 60% threshold
    trip_res = client.post(
        "/api/trips",
        json={
            "tripName": "Paris Trip",
            "origin": "London",
            "destination": "Paris",
            "startDate": "2026-12-20",
            "endDate": "2026-12-25",
            "travelers": 1,
            "totalBudget": 1000,
            "currency": "EUR",
        },
    )
    assert trip_res.status_code == 201
    trip_id = trip_res.json()["id"]

    client.post(
        "/api/expenses",
        json={
            "tripId": trip_id,
            "title": "Eurostar",
            "amount": 650,
            "category": "Transportation",
            "date": "2026-12-20",
        },
    )

    budget_res = client.get(f"/api/budget/{trip_id}")
    assert budget_res.status_code == 200
    assert budget_res.json()["budgetStatus"] == "Warning"
    assert any(a["key"] == "budget_75" for a in budget_res.json()["alerts"])

    # 4. Disable warning notifications and trip reminders -> alerts & notifications respect prefs
    notif_res = client.put(
        "/api/auth/settings/notifications",
        json={
            "budgetInfo": True,
            "budgetWarning": False,
            "criticalOverspending": True,
            "tripReminders": False,
        },
    )
    assert notif_res.status_code == 200
    assert notif_res.json()["notificationPreferences"]["budgetWarning"] is False

    budget_after = client.get(f"/api/budget/{trip_id}")
    assert budget_after.status_code == 200
    assert not any(a["level"] == "warning" for a in budget_after.json()["alerts"])

    # Verify persistence on /api/auth/me (simulating reload/re-login)
    me_res = client.get("/api/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["displayName"] == "Asha Traveler"
    assert me_res.json()["preferredCurrency"] == "EUR"
    assert me_res.json()["notificationPreferences"]["tripReminders"] is False
    assert "createdAt" in me_res.json()

    # Delete account data
    del_acc = client.delete("/api/auth/account")
    assert del_acc.status_code == 200
    assert client.get("/api/trips").json() == []


def test_nearby_places_route_and_saved_places(monkeypatch):
    global CURRENT_UID
    CURRENT_UID = "places-user-1"

    from app.services import places_service

    monkeypatch.setattr(
        places_service,
        "geocode_destination",
        lambda q: {"query": q, "lat": 15.2993, "lon": 74.124, "displayName": "Goa, India"},
    )
    monkeypatch.setattr(
        places_service,
        "search_nearby_places",
        lambda lat, lon, category, radius_m=5000: [
            {
                "externalId": f"node_{category}_1",
                "name": f"Sample {category.title()} Place",
                "category": category,
                "subType": category,
                "address": "Beach Road, Goa",
                "lat": 15.301,
                "lon": 74.126,
                "distanceKm": 0.29,
                "cuisine": None,
                "stars": None,
                "website": None,
            }
        ],
    )
    monkeypatch.setattr(
        places_service,
        "calculate_osrm_route",
        lambda origin_lat, origin_lon, dest_lat, dest_lon, mode="driving": {
            "mode": mode,
            "distanceKm": 1.4,
            "durationMinutes": 4.5,
            "geometry": [[origin_lat, origin_lon], [dest_lat, dest_lon]],
            "note": "Estimated route via OSRM",
        },
    )

    # Search nearby all, hotels, restaurants, transport with radius
    for cat, rad in [("all", 5000), ("hotels", 2000), ("restaurants", 5000), ("transport", 10000)]:
        res = client.get(
            "/api/places/nearby",
            params={"destination": "Goa", "category": cat, "radius": rad},
        )
        assert res.status_code == 200
        assert res.json()["count"] == 1
        assert res.json()["places"][0]["category"] == cat

    # Calculate OSRM route
    route_res = client.get(
        "/api/places/route",
        params={
            "originLat": 15.2993,
            "originLon": 74.124,
            "destLat": 15.301,
            "destLon": 74.126,
            "mode": "walking",
        },
    )
    assert route_res.status_code == 200
    assert route_res.json()["mode"] == "walking"
    assert route_res.json()["distanceKm"] == 1.4

    # Create trip and save place (plus duplicate prevention)
    trip_res = client.post(
        "/api/trips",
        json={
            "tripName": "Goa Explorer",
            "origin": "Mumbai",
            "destination": "Goa",
            "startDate": "2026-12-20",
            "endDate": "2026-12-24",
            "travelers": 2,
            "totalBudget": 25000,
        },
    )
    trip_id = trip_res.json()["id"]

    place_payload = {
        "externalId": "node_hotels_1",
        "placeName": "Sample Hotels Place",
        "category": "hotels",
        "address": "Beach Road, Goa",
        "lat": 15.301,
        "lon": 74.126,
        "estimatedPrice": 3500.0,
        "mapUrl": "https://www.google.com/maps/search/?api=1&query=15.301,74.126",
    }
    save_res = client.post(f"/api/trips/{trip_id}/saved-places", json=place_payload)
    assert save_res.status_code == 201
    saved_doc = save_res.json()
    saved_id = saved_doc["id"]
    assert saved_doc["estimatedPrice"] == 3500.0
    assert saved_doc["mapUrl"] == "https://www.google.com/maps/search/?api=1&query=15.301,74.126"
    assert saved_doc["savedDate"] is not None

    dup_res = client.post(f"/api/trips/{trip_id}/saved-places", json=place_payload)
    assert dup_res.status_code == 409

    list_res = client.get(f"/api/trips/{trip_id}/saved-places")
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    del_place = client.delete(f"/api/trips/{trip_id}/saved-places/{saved_id}")
    assert del_place.status_code == 200
    assert client.get(f"/api/trips/{trip_id}/saved-places").json() == []

    # Unavailable Overpass service returns 503 cleanly
    def fail_overpass(*args, **kwargs):
        raise RuntimeError("Overpass unavailable")

    monkeypatch.setattr(places_service, "search_nearby_places", fail_overpass)
    err_res = client.get("/api/places/nearby", params={"destination": "Goa", "category": "hotels"})
    assert err_res.status_code == 503

    client.delete(f"/api/trips/{trip_id}")


def test_editable_category_allocations_persist_and_reset():
    global CURRENT_UID
    CURRENT_UID = "alloc-user-1"

    trip_res = client.post(
        "/api/trips",
        json={
            "tripName": "Allocation Persistence Trip",
            "origin": "Mumbai",
            "destination": "Goa",
            "startDate": "2026-12-20",
            "endDate": "2026-12-25",
            "travelers": 2,
            "totalBudget": 30000,
            "currency": "INR",
        },
    )
    assert trip_res.status_code == 201
    trip_id = trip_res.json()["id"]

    custom_allocs = {
        "Accommodation": 10000,
        "Transportation": 5000,
        "Food": 5000,
        "Activities": 3000,
        "Shopping": 2000,
        "Local transport": 2000,
        "Emergency reserve": 4000,
    }
    upd_res = client.put(
        f"/api/budget/{trip_id}/allocations",
        json={"allocations": custom_allocs},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["categoryAllocations"]["Accommodation"] == 10000.0
    assert upd_res.json()["categoryAllocations"]["Emergency reserve"] == 4000.0

    # Verify persistence and that other trip fields were not overwritten
    trip_get = client.get(f"/api/trips/{trip_id}")
    assert trip_get.status_code == 200
    assert trip_get.json()["tripName"] == "Allocation Persistence Trip"
    assert trip_get.json()["totalBudget"] == 30000.0
    assert trip_get.json()["categoryAllocations"]["Accommodation"] == 10000.0

    # Verify reset restores recommended allocations
    reset_res = client.post(f"/api/budget/{trip_id}/allocations/reset")
    assert reset_res.status_code == 200
    assert reset_res.json()["categoryAllocations"]["Accommodation"] == 9000.0

    # Verify Basic and Pro plan switching works alongside allocations
    pro_res = client.put("/api/auth/profile", json={"plan": "Pro"})
    assert pro_res.status_code == 200
    assert pro_res.json()["plan"] == "Pro"

    basic_res = client.put("/api/auth/profile", json={"plan": "Basic"})
    assert basic_res.status_code == 200
    assert basic_res.json()["plan"] == "Basic"

    client.delete(f"/api/trips/{trip_id}")


def test_theme_and_language_preferences_sync():
    global CURRENT_UID
    CURRENT_UID = "pref-user-1"

    me_res = client.get("/api/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["appearanceMode"] == "light"
    assert me_res.json()["accentColor"] == "blue"
    assert me_res.json()["language"] == "en"

    upd_res = client.put(
        "/api/auth/profile",
        json={"appearanceMode": "dark", "accentColor": "purple", "language": "te"},
    )
    assert upd_res.status_code == 200
    data = upd_res.json()
    assert data["appearanceMode"] == "dark"
    assert data["accentColor"] == "purple"
    assert data["language"] == "te"
    assert data["plan"] == "Basic"

    bad_res = client.put("/api/auth/profile", json={"language": "xx"})
    assert bad_res.status_code == 422


def test_group_and_settlement_full_lifecycle():
    global CURRENT_UID
    CURRENT_UID = "group-owner-1"

    # 1. Create group & empty group permanent delete
    empty_grp = client.post(
        "/api/groups",
        json={"groupName": "Temp Empty Group", "members": ["A", "B"], "currency": "INR"},
    )
    assert empty_grp.status_code == 201
    empty_id = empty_grp.json()["id"]
    del_empty = client.delete(f"/api/groups/{empty_id}")
    assert del_empty.status_code == 200
    assert del_empty.json()["deleted"] is True

    # 2. Create main group with description, add member, edit group
    grp_res = client.post(
        "/api/groups",
        json={
            "groupName": "Goa Trip 2026",
            "description": "Beach weekend expenses",
            "members": ["Asha", "Rahul", "Vikram"],
            "currency": "INR",
        },
    )
    assert grp_res.status_code == 201
    gid = grp_res.json()["id"]

    add_mem = client.post(f"/api/groups/{gid}/members", json={"memberName": "Priya"})
    assert add_mem.status_code == 200
    assert "Priya" in add_mem.json()["members"]

    # Edit group name, description, and remove Priya cleanly (zero balance)
    edit_grp = client.put(
        f"/api/groups/{gid}",
        json={
            "groupName": "Goa Squad Updated",
            "description": "Updated description",
            "members": ["Asha", "Rahul", "Vikram"],
        },
    )
    assert edit_grp.status_code == 200
    assert edit_grp.json()["groupName"] == "Goa Squad Updated"
    assert edit_grp.json()["description"] == "Updated description"
    assert edit_grp.json()["members"] == ["Asha", "Rahul", "Vikram"]

    # 3. Record shared expense (3000 paid by Asha split equally -> Asha +2000, Rahul -1000, Vikram -1000)
    exp_res = client.post(
        f"/api/groups/{gid}/expenses",
        json={
            "title": "Villa Booking",
            "amount": 3000,
            "paidBy": "Asha",
            "participants": ["Asha", "Rahul", "Vikram"],
            "splitType": "equal",
            "date": "2026-12-15",
            "category": "Accommodation",
        },
    )
    assert exp_res.status_code == 201

    # Cannot remove Rahul while he has unresolved balance (-1000) without explicit transfer
    blocked_rm = client.put(
        f"/api/groups/{gid}",
        json={"members": ["Asha", "Vikram"]},
    )
    assert blocked_rm.status_code == 400

    # 4. Unauthorized user cannot edit, add settlement, settle, delete settlement, or archive group
    CURRENT_UID = "intruder-user-2"
    assert client.put(f"/api/groups/{gid}", json={"groupName": "Hacked"}).status_code == 403
    assert client.delete(f"/api/groups/{gid}").status_code == 403
    assert (
        client.post(
            f"/api/groups/{gid}/settlements",
            json={"fromMember": "Rahul", "toMember": "Asha", "amount": 500},
        ).status_code
        == 403
    )

    CURRENT_UID = "group-owner-1"

    # 5. Add manual settlement (Rahul -> Asha 400, Pending) & verify duplicate/invalid rules
    bad_amt = client.post(
        f"/api/groups/{gid}/settlements",
        json={"fromMember": "Rahul", "toMember": "Asha", "amount": -50},
    )
    assert bad_amt.status_code == 422

    bad_member = client.post(
        f"/api/groups/{gid}/settlements",
        json={"fromMember": "Unknown", "toMember": "Asha", "amount": 400},
    )
    assert bad_member.status_code == 400

    s_res = client.post(
        f"/api/groups/{gid}/settlements",
        json={
            "fromMember": "Rahul",
            "toMember": "Asha",
            "amount": 400,
            "notes": "First UPI transfer",
        },
    )
    assert s_res.status_code == 201
    sid = s_res.json()["id"]
    assert s_res.json()["status"] == "Pending"

    # Duplicate pending settlement rejected
    dup_s = client.post(
        f"/api/groups/{gid}/settlements",
        json={"fromMember": "Rahul", "toMember": "Asha", "amount": 400},
    )
    assert dup_s.status_code == 400

    # Pending settlement must NOT alter net balances yet
    bal_pending = client.get(f"/api/groups/{gid}/balances").json()
    assert bal_pending["balances"]["Rahul"] == -1000.0
    assert bal_pending["balances"]["Asha"] == 2000.0
    assert bal_pending["balanceCheck"]["isZeroSum"] is True

    # 6. Edit pending settlement (amount 400 -> 1000)
    upd_s = client.put(
        f"/api/groups/{gid}/settlements/{sid}",
        json={"amount": 1000, "notes": "Full UPI settlement"},
    )
    assert upd_s.status_code == 200
    assert upd_s.json()["amount"] == 1000.0

    # 7. Create a second pending settlement and delete it; confirm original expenses remain intact
    s2_res = client.post(
        f"/api/groups/{gid}/settlements",
        json={"fromMember": "Vikram", "toMember": "Asha", "amount": 500, "notes": "Mistake"},
    )
    assert s2_res.status_code == 201
    s2_id = s2_res.json()["id"]

    del_s2 = client.delete(f"/api/groups/{gid}/settlements/{s2_id}")
    assert del_s2.status_code == 200
    after_del = client.get(f"/api/groups/{gid}/balances").json()
    assert len(after_del["expenses"]) == 1
    assert after_del["expenses"][0]["title"] == "Villa Booking"
    assert any(log["action"] == "settlement_deleted" for log in after_del["auditLogs"])

    # 8. Mark settlement #1 as Settled -> net balances recalculate cleanly and editing/deleting completed record is blocked
    settle_res = client.post(f"/api/groups/{gid}/settlements/{sid}/settle")
    assert settle_res.status_code == 200
    assert settle_res.json()["status"] == "Settled"
    assert settle_res.json()["settledAt"] is not None
    assert settle_res.json()["settledBy"] == "group-owner-1"

    bal_after_settle = client.get(f"/api/groups/{gid}/balances").json()
    assert bal_after_settle["balances"]["Rahul"] == 0.0
    assert bal_after_settle["balances"]["Asha"] == 1000.0
    assert bal_after_settle["balances"]["Vikram"] == -1000.0
    assert bal_after_settle["expenseBalances"]["Asha"] == 2000.0
    assert bal_after_settle["balanceCheck"]["isZeroSum"] is True
    assert bal_after_settle["settlements"] == [
        {"fromMember": "Vikram", "toMember": "Asha", "amount": 1000.0}
    ]

    # Completed settlements cannot be edited or deleted
    assert client.put(f"/api/groups/{gid}/settlements/{sid}", json={"amount": 200}).status_code == 400
    assert client.delete(f"/api/groups/{gid}/settlements/{sid}").status_code == 400

    # 9. Removing Rahul now succeeds cleanly (balance is 0.0)
    rm_rahul = client.put(f"/api/groups/{gid}", json={"members": ["Asha", "Vikram"]})
    assert rm_rahul.status_code == 200
    assert rm_rahul.json()["members"] == ["Asha", "Vikram"]

    # 10. Deleting a group with financial history soft-archives instead of wiping data, and restore works
    arch_res = client.delete(f"/api/groups/{gid}")
    assert arch_res.status_code == 200
    assert arch_res.json()["archived"] is True
    assert arch_res.json()["deleted"] is False

    # Hidden from default active list, shown when includeArchived=true
    assert all(g["id"] != gid for g in client.get("/api/groups").json())
    assert any(g["id"] == gid for g in client.get("/api/groups", params={"includeArchived": True}).json())

    # Archived group rejects mutations until restored
    assert (
        client.post(
            f"/api/groups/{gid}/settlements",
            json={"fromMember": "Vikram", "toMember": "Asha", "amount": 100},
        ).status_code
        == 400
    )

    rest_res = client.post(f"/api/groups/{gid}/restore")
    assert rest_res.status_code == 200
    assert rest_res.json()["status"] == "active"


def test_one_way_and_round_trip_lifecycle_and_planner(monkeypatch):
    global CURRENT_UID
    CURRENT_UID = "journey-user-1"
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # 1. Round trip requires return date strictly later than departure date
    missing_ret = client.post(
        "/api/trips",
        json={
            "tripType": "round_trip",
            "tripName": "Missing Return",
            "origin": "Hyderabad",
            "destination": "Goa",
            "startDate": "2026-12-20",
            "travelers": 2,
            "totalBudget": 20000,
        },
    )
    assert missing_ret.status_code == 422

    same_day_ret = client.post(
        "/api/trips",
        json={
            "tripType": "round_trip",
            "tripName": "Same Day Return",
            "origin": "Hyderabad",
            "destination": "Goa",
            "startDate": "2026-12-20",
            "endDate": "2026-12-20",
            "travelers": 2,
            "totalBudget": 20000,
        },
    )
    assert same_day_ret.status_code == 422

    # 2. Create One-Way trip (no endDate) + add expense
    ow_res = client.post(
        "/api/trips",
        json={
            "tripType": "one_way",
            "tripName": "Hyderabad to Goa One-Way",
            "origin": "Hyderabad",
            "destination": "Goa",
            "startDate": "2026-12-20",
            "travelers": 2,
            "totalBudget": 18000,
            "currency": "INR",
        },
    )
    assert ow_res.status_code == 201
    ow_trip = ow_res.json()
    ow_id = ow_trip["id"]
    assert ow_trip["tripType"] == "one_way"
    assert ow_trip["endDate"] is None
    assert ow_trip["return_date"] is None

    exp_res = client.post(
        "/api/expenses",
        json={
            "tripId": ow_id,
            "title": "One-Way Flight",
            "amount": 6000,
            "category": "Transportation",
            "date": "2026-12-20",
        },
    )
    assert exp_res.status_code == 201

    # 3. Switching One-Way -> Round Trip without valid return date fails (400)
    bad_switch = client.put(f"/api/trips/{ow_id}", json={"tripType": "round_trip"})
    assert bad_switch.status_code == 400

    # Switching One-Way -> Round Trip with valid return date succeeds & keeps existing expenses
    to_rt = client.put(
        f"/api/trips/{ow_id}",
        json={"tripType": "round_trip", "endDate": "2026-12-24"},
    )
    assert to_rt.status_code == 200
    assert to_rt.json()["tripType"] == "round_trip"
    assert to_rt.json()["endDate"] == "2026-12-24"
    assert len(client.get("/api/expenses", params={"tripId": ow_id}).json()) == 1

    # Switching Round Trip -> One-Way clears endDate and preserves expenses
    back_ow = client.put(f"/api/trips/{ow_id}", json={"tripType": "one_way"})
    assert back_ow.status_code == 200
    assert back_ow.json()["tripType"] == "one_way"
    assert back_ow.json()["endDate"] is None
    assert len(client.get("/api/expenses", params={"tripId": ow_id}).json()) == 1

    # 4. Smart Planner: One-Way generates outbound only; Round Trip generates outbound + return
    ow_plan = client.post(
        "/api/recommendations/generate",
        json={
            "tripType": "one_way",
            "origin": "Hyderabad",
            "destination": "Goa",
            "startDate": "2026-12-20",
            "travelers": 2,
            "totalBudget": 20000,
            "currency": "INR",
        },
    )
    assert ow_plan.status_code == 200
    ow_data = ow_plan.json()
    assert ow_data["tripSummary"]["tripType"] == "one_way"
    assert len(ow_data["recommendations"]["outboundTransport"]) >= 3
    assert ow_data["recommendations"]["returnTransport"] == []
    assert ow_data["defaultSelection"]["returnTransport"] is None

    rt_plan = client.post(
        "/api/recommendations/generate",
        json={
            "tripType": "round_trip",
            "origin": "Hyderabad",
            "destination": "Goa",
            "startDate": "2026-12-20",
            "endDate": "2026-12-24",
            "travelers": 2,
            "totalBudget": 30000,
            "currency": "INR",
        },
    )
    assert rt_plan.status_code == 200
    rt_data = rt_plan.json()
    assert rt_data["tripSummary"]["tripType"] == "round_trip"
    assert len(rt_data["recommendations"]["outboundTransport"]) >= 3
    assert len(rt_data["recommendations"]["returnTransport"]) >= 3
    assert rt_data["defaultSelection"]["returnTransport"] is not None

    # 5. Budget recalculation ignores return transport for One-Way and includes both for Round Trip
    recalc_ow = client.post(
        "/api/recommendations/recalculate",
        json={
            "tripType": "one_way",
            "totalBudget": 20000,
            "selectedHotelCost": 5000,
            "selectedOutboundTransportCost": 2500,
            "selectedReturnTransportCost": 2500,
            "selectedRestaurantsCost": 1000,
            "selectedActivitiesCost": 500,
        },
    ).json()
    assert recalc_ow["transportTotal"] == 2500.0
    assert recalc_ow["totalSelectedCost"] == 9000.0
    assert recalc_ow["remainingBudget"] == 11000.0

    recalc_rt = client.post(
        "/api/recommendations/recalculate",
        json={
            "tripType": "round_trip",
            "totalBudget": 20000,
            "selectedHotelCost": 5000,
            "selectedOutboundTransportCost": 2500,
            "selectedReturnTransportCost": 2500,
            "selectedRestaurantsCost": 1000,
            "selectedActivitiesCost": 500,
        },
    ).json()
    assert recalc_rt["transportTotal"] == 5000.0
    assert recalc_rt["totalSelectedCost"] == 11500.0
    assert recalc_rt["remainingBudget"] == 8500.0

    # 6. Legacy trip without tripType still normalizes and works
    legacy_id = "legacy-trip-doc"
    fake_db.collection("trips").document(legacy_id).set(
        {
            "userId": "journey-user-1",
            "tripName": "Legacy Saved Trip",
            "origin": "Mumbai",
            "destination": "Goa",
            "startDate": "2026-12-10",
            "endDate": "2026-12-14",
            "travelers": 2,
            "totalBudget": 25000,
            "currency": "INR",
            "status": "Upcoming",
            "categoryAllocations": {"Accommodation": 7500},
        }
    )
    legacy_get = client.get(f"/api/trips/{legacy_id}")
    assert legacy_get.status_code == 200
    assert legacy_get.json()["tripType"] == "round_trip"

    client.delete(f"/api/trips/{ow_id}")
    client.delete(f"/api/trips/{legacy_id}")

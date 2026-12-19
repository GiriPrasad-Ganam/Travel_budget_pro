"""Tests for Smart Budget Predictor edge cases, phases, dates, and expense mutations."""

from contextlib import contextmanager
from datetime import date
from fastapi.testclient import TestClient

from app.dependencies import get_current_user, get_db
from app.main import app
from app.services.budget_predictor import build_trip_budget_summary

client = TestClient(app)


def _sample_trip(start="2026-12-15", end="2026-12-17", budget=12000.0):
    return {
        "id": "trip-pred-1",
        "userId": "user-pred",
        "tripName": "Devotion Trip",
        "startDate": start,
        "endDate": end,
        "totalBudget": budget,
        "currency": "INR",
        "categoryAllocations": {"Accommodation": 4000.0, "Food": 3000.0},
    }


def test_predictor_zero_expenses_ongoing_trip():
    summary = build_trip_budget_summary(
        _sample_trip("2026-12-15", "2026-12-17", 12000.0),
        [],
        reference_date="2026-12-16",
    )
    assert summary["totalExpenses"] == 0.0
    assert summary["totalDays"] == 3
    assert summary["daysTravelled"] == 2
    assert summary["dailyAverage"] == 0.0
    assert summary["predictedFinalExpense"] is None
    assert summary["expectedOverspending"] == 0.0
    assert summary["predictionStatus"] == "Insufficient Expense Data"


def test_predictor_ongoing_trip_with_existing_expenses_and_dedup():
    expenses = [
        {"id": "e1", "amount": 4000.0, "category": "Accommodation", "date": "2026-12-15"},
        {"id": "e1", "amount": 4000.0, "category": "Accommodation", "date": "2026-12-15"},  # duplicate id
        {"id": "e2", "amount": 3243.50, "category": "Food", "date": "2026-12-16"},
    ]
    summary = build_trip_budget_summary(
        _sample_trip("2026-12-15", "2026-12-17", 12000.0),
        expenses,
        reference_date="2026-12-16",
    )
    assert summary["totalExpenses"] == 7243.5
    assert summary["elapsedExpenses"] == 7243.5
    assert summary["totalDays"] == 3
    assert summary["daysTravelled"] == 2
    assert summary["dailyAverage"] == 3621.75
    assert summary["predictedFinalExpense"] == 10865.25
    assert summary["expectedOverspending"] == 0.0
    assert summary["predictionStatus"] == "Approaching Budget Limit"


def test_predictor_future_trip_zero_and_existing_pre_trip_expenses():
    trip = _sample_trip("2026-12-20", "2026-12-22", 12000.0)

    # Zero expenses before departure
    s_empty = build_trip_budget_summary(trip, [], reference_date="2026-12-18")
    assert s_empty["daysTravelled"] == 0
    assert s_empty["totalDays"] == 3
    assert s_empty["dailyAverage"] == 0.0
    assert s_empty["predictedFinalExpense"] is None
    assert s_empty["predictionStatus"] == "Trip Not Started"
    assert s_empty["dataWarning"] is None

    # Pre-trip expenses recorded before departure (no division by zero, clear explanation)
    pre_expenses = [{"id": "e1", "amount": 7243.50, "category": "Accommodation", "date": "2026-12-18"}]
    s_pre = build_trip_budget_summary(trip, pre_expenses, reference_date="2026-12-18")
    assert s_pre["totalExpenses"] == 7243.5
    assert s_pre["daysTravelled"] == 0
    assert s_pre["dailyAverage"] == 0.0
    assert s_pre["predictedFinalExpense"] is None
    assert s_pre["expectedOverspending"] == 0.0
    assert s_pre["predictionStatus"] == "Trip Not Started"
    assert s_pre["dataWarning"] is not None
    assert "pre-trip" in s_pre["dataWarning"].lower()


def test_predictor_completed_trip_and_expected_overspending():
    trip = _sample_trip("2026-12-10", "2026-12-12", 10000.0)
    expenses = [
        {"id": "e1", "amount": 5000.0, "category": "Accommodation", "date": "2026-12-10"},
        {"id": "e2", "amount": 4000.0, "category": "Food", "date": "2026-12-11"},
        {"id": "e3", "amount": 3500.0, "category": "Activities", "date": "2026-12-12"},
    ]
    summary = build_trip_budget_summary(trip, expenses, reference_date="2026-12-18")
    assert summary["tripPhase"] == "completed"
    assert summary["totalDays"] == 3
    assert summary["daysTravelled"] == 3
    assert summary["totalExpenses"] == 12500.0
    assert summary["dailyAverage"] == 4166.67
    assert summary["predictedFinalExpense"] == 12500.0
    assert summary["expectedOverspending"] == 2500.0
    assert summary["predictionStatus"] == "Expected Overspending"


def test_predictor_on_track_and_overspending_ongoing():
    trip = _sample_trip("2026-12-15", "2026-12-18", 20000.0)

    # Day 2: ₹4,000 spent -> ₹2,000/day * 4 = ₹8,000 (40% < 75%) -> On Track
    s_ok = build_trip_budget_summary(
        trip,
        [{"id": "e1", "amount": 4000.0, "category": "Food", "date": "2026-12-15"}],
        reference_date="2026-12-16",
    )
    assert s_ok["predictedFinalExpense"] == 8000.0
    assert s_ok["expectedOverspending"] == 0.0
    assert s_ok["predictionStatus"] == "On Track"

    # Day 2: ₹12,000 spent -> ₹6,000/day * 4 = ₹24,000 -> Expected Overspending by ₹4,000
    s_over = build_trip_budget_summary(
        trip,
        [{"id": "e1", "amount": 12000.0, "category": "Accommodation", "date": "2026-12-15"}],
        reference_date="2026-12-16",
    )
    assert s_over["predictedFinalExpense"] == 24000.0
    assert s_over["expectedOverspending"] == 4000.0
    assert s_over["predictionStatus"] == "Expected Overspending"


def test_predictor_missing_or_invalid_dates_show_warning():
    trip = _sample_trip("2026-12-15", "2026-12-18", 12000.0)

    # All expenses missing/invalid dates -> Insufficient Expense Data + warning
    bad_expenses = [
        {"id": "e1", "amount": 2500.0, "category": "Food", "date": ""},
        {"id": "e2", "amount": 1500.0, "category": "Shopping", "date": "not-a-date"},
    ]
    s_bad = build_trip_budget_summary(trip, bad_expenses, reference_date="2026-12-16")
    assert s_bad["totalExpenses"] == 4000.0
    assert s_bad["invalidExpenseDatesCount"] == 2
    assert s_bad["predictedFinalExpense"] is None
    assert s_bad["predictionStatus"] == "Insufficient Expense Data"
    assert s_bad["dataWarning"] is not None

    # Mixed valid + invalid dates -> valid dated expenses drive pace + clear warning about excluded record
    mixed = [
        {"id": "e1", "amount": 3000.0, "category": "Food", "date": "2026-12-15"},
        {"id": "e2", "amount": 1000.0, "category": "Shopping", "date": None},
    ]
    s_mixed = build_trip_budget_summary(trip, mixed, reference_date="2026-12-16")
    assert s_mixed["totalExpenses"] == 4000.0
    assert s_mixed["elapsedExpenses"] == 3000.0
    assert s_mixed["dailyAverage"] == 1500.0
    assert s_mixed["predictedFinalExpense"] == 6000.0
    assert s_mixed["invalidExpenseDatesCount"] == 1
    assert s_mixed["dataWarning"] is not None

    # Invalid trip dates handled gracefully without crashing
    bad_trip = _sample_trip("", "2026-12-18", 12000.0)
    s_bad_trip = build_trip_budget_summary(bad_trip, mixed, reference_date=date(2026, 12, 16))
    assert s_bad_trip["tripPhase"] == "invalid_dates"
    assert s_bad_trip["predictionStatus"] == "Insufficient Expense Data"
    assert s_bad_trip["dataWarning"] is not None


class _Snap:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = data
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class _Ref:
    def __init__(self, store, doc_id):
        self._store = store
        self.id = doc_id
        self.reference = self

    def get(self):
        return _Snap(self.id, self._store.get(self.id))

    def set(self, data):
        self._store[self.id] = dict(data)

    def update(self, updates):
        if self.id in self._store:
            self._store[self.id].update(updates)

    def delete(self):
        self._store.pop(self.id, None)


class _Query:
    def __init__(self, store, filters=None):
        self._store = store
        self._filters = filters or []

    def where(self, field, op, val):
        return _Query(self._store, [*self._filters, (field, op, val)])

    def stream(self):
        res = []
        for doc_id, data in list(self._store.items()):
            if all(op == "==" and data.get(f) == v for f, op, v in self._filters):
                s = _Snap(doc_id, data)
                s.reference = _Ref(self._store, doc_id)
                res.append(s)
        return res


class _Col(_Query):
    def __init__(self, store):
        super().__init__(store)
        self._n = 0

    def add(self, data):
        self._n += 1
        doc_id = f"doc-{self._n}"
        self._store[doc_id] = dict(data)
        return None, _Ref(self._store, doc_id)

    def document(self, doc_id):
        return _Ref(self._store, doc_id)


class _DB:
    def __init__(self):
        self._cols = {}

    def collection(self, name):
        if name not in self._cols:
            self._cols[name] = _Col({})
        return self._cols[name]


@contextmanager
def _with_fake_env():
    db = _DB()
    prev_user = app.dependency_overrides.get(get_current_user)
    prev_db = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_current_user] = lambda: {
        "uid": "pred-api-user",
        "email": "pred@example.com",
        "name": "Predictor Tester",
    }
    app.dependency_overrides[get_db] = lambda: db
    try:
        yield db
    finally:
        if prev_user is None:
            app.dependency_overrides.pop(get_current_user, None)
        else:
            app.dependency_overrides[get_current_user] = prev_user
        if prev_db is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = prev_db


def test_predict_and_budget_endpoints_recalculate_on_expense_mutations():
    with _with_fake_env():
        tr_res = client.post(
            "/api/trips",
            json={
                "tripType": "round_trip",
                "tripName": "Devotion",
                "origin": "Hyderabad",
                "destination": "Tirupati",
                "startDate": "2026-12-17",
                "endDate": "2026-12-19",
                "travelers": 2,
                "totalBudget": 12000,
                "currency": "INR",
            },
        )
        assert tr_res.status_code == 201
        trip_id = tr_res.json()["id"]

        # Add expense -> /api/budget and /api/predict stay consistent for referenceDate=2026-12-18 (Day 2/3)
        exp_res = client.post(
            "/api/expenses",
            json={
                "tripId": trip_id,
                "title": "Hotel & Darshan",
                "amount": 7243.50,
                "category": "Accommodation",
                "date": "2026-12-18",
                "paymentMethod": "UPI",
            },
        )
        assert exp_res.status_code == 201
        exp_id = exp_res.json()["id"]

        b1 = client.get(f"/api/budget/{trip_id}", params={"referenceDate": "2026-12-18"})
        p1 = client.get(f"/api/predict/{trip_id}", params={"referenceDate": "2026-12-18"})
        assert b1.status_code == 200 and p1.status_code == 200
        assert b1.json()["totalExpenses"] == 7243.5
        assert b1.json()["daysTravelled"] == 2
        assert b1.json()["dailyAverage"] == 3621.75
        assert b1.json()["predictedFinalExpense"] == 10865.25
        assert p1.json()["predictedFinalExpense"] == b1.json()["predictedFinalExpense"]
        assert p1.json()["predictionStatus"] == "Approaching Budget Limit"

        # Edit expense to trigger Expected Overspending
        upd = client.put(f"/api/expenses/{exp_id}", json={"amount": 10000.0})
        assert upd.status_code == 200
        p2 = client.get(f"/api/predict/{trip_id}", params={"referenceDate": "2026-12-18"})
        assert p2.json()["dailyAverage"] == 5000.0
        assert p2.json()["predictedFinalExpense"] == 15000.0
        assert p2.json()["expectedOverspending"] == 3000.0
        assert p2.json()["predictionStatus"] == "Expected Overspending"

        # Delete expense -> reverts to Insufficient Expense Data cleanly
        d = client.delete(f"/api/expenses/{exp_id}")
        assert d.status_code == 200
        p3 = client.get(f"/api/predict/{trip_id}", params={"referenceDate": "2026-12-18"})
        assert p3.json()["totalExpenses"] == 0.0
        assert p3.json()["predictedFinalExpense"] is None
        assert p3.json()["predictionStatus"] == "Insufficient Expense Data"

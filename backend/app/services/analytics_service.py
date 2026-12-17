"""Analytics and Final Trip Report service using Pandas and NumPy."""

import numpy as np
import pandas as pd

from app.services.budget_predictor import build_trip_budget_summary
from app.utils.calculations import round_money


def build_trip_analytics(trip: dict, expenses: list[dict]) -> dict:
    """Compute Chart.js datasets and final trip report metrics using Pandas & NumPy."""
    budget_summary = build_trip_budget_summary(trip, expenses)
    allocations = trip.get("categoryAllocations") or {}

    if not expenses:
        return {
            **budget_summary,
            "highestSpendingCategory": None,
            "categoryBreakdown": [],
            "dailyExpenses": [],
            "plannedVsActual": [
                {"category": cat, "planned": round_money(val), "actual": 0.0}
                for cat, val in allocations.items()
            ],
            "expenseCount": 0,
            "averageTransaction": 0.0,
            "maxTransaction": 0.0,
        }

    df = pd.DataFrame(expenses)
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0.0)

    # Category-wise aggregation
    cat_series = df.groupby("category")["amount"].sum().sort_values(ascending=False)
    category_breakdown = [
        {"category": str(cat), "amount": round_money(val)}
        for cat, val in cat_series.items()
    ]
    highest_cat = category_breakdown[0] if category_breakdown else None

    # Daily expense aggregation
    daily_series = df.groupby("date")["amount"].sum().sort_index()
    daily_expenses = [
        {"date": str(dt), "amount": round_money(val)}
        for dt, val in daily_series.items()
    ]

    # Planned vs Actual across union of categories
    all_cats = list(dict.fromkeys(list(allocations.keys()) + list(cat_series.index)))
    planned_vs_actual = [
        {
            "category": cat,
            "planned": round_money(allocations.get(cat, 0.0)),
            "actual": round_money(cat_series.get(cat, 0.0)),
        }
        for cat in all_cats
    ]

    amounts_np = df["amount"].to_numpy(dtype=float)

    return {
        **budget_summary,
        "highestSpendingCategory": highest_cat,
        "categoryBreakdown": category_breakdown,
        "dailyExpenses": daily_expenses,
        "plannedVsActual": planned_vs_actual,
        "expenseCount": int(len(df)),
        "averageTransaction": round_money(float(np.mean(amounts_np))),
        "maxTransaction": round_money(float(np.max(amounts_np))),
    }


def build_dashboard_summary(trips: list[dict], expenses: list[dict], notifications: list[dict]) -> dict:
    """Aggregate cross-trip KPIs and charts for the main Dashboard."""
    total_trips = len(trips)
    total_planned = round_money(sum(float(t.get("totalBudget", 0)) for t in trips))
    total_spent = round_money(sum(float(e.get("amount", 0)) for e in expenses))
    remaining = round_money(total_planned - total_spent)
    utilization = round_money((total_spent / total_planned) * 100) if total_planned > 0 else 0.0

    category_totals: dict[str, float] = {}
    for exp in expenses:
        cat = exp.get("category", "Other")
        category_totals[cat] = round_money(category_totals.get(cat, 0.0) + float(exp.get("amount", 0)))

    upcoming_trips = [t for t in trips if t.get("status") in {"Upcoming", "Ongoing"}][:5]
    recent_expenses = expenses[:6]

    return {
        "totalTrips": total_trips,
        "totalPlannedBudget": total_planned,
        "totalAmountSpent": total_spent,
        "remainingBudget": remaining,
        "budgetUtilizationPercentage": utilization,
        "upcomingTrips": upcoming_trips,
        "recentExpenses": recent_expenses,
        "categoryBreakdown": [
            {"category": k, "amount": v} for k, v in category_totals.items()
        ],
        "recentNotifications": notifications[:5],
    }

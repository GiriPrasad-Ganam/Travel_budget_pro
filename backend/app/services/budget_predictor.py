"""Smart Budget Predictor and trip budget summary service."""

from typing import Dict, Optional

from app.utils.calculations import (
    calculate_budget_percentage,
    calculate_daily_average,
    calculate_remaining_budget,
    check_budget_alert,
    predict_final_expense,
    round_money,
)
from app.utils.validators import compute_trip_days


def filter_alerts_by_preferences(
    alerts: list[dict],
    notification_prefs: Optional[Dict[str, bool]] = None,
) -> list[dict]:
    """Filter alerts/notifications according to user notification preferences."""
    if not notification_prefs:
        return alerts

    level_to_pref = {
        "info": notification_prefs.get("budgetInfo", True),
        "warning": notification_prefs.get("budgetWarning", True),
        "danger": notification_prefs.get("criticalOverspending", True),
    }
    return [a for a in alerts if level_to_pref.get(a.get("level", "info"), True)]


def build_trip_budget_summary(
    trip: dict,
    expenses: list[dict],
    thresholds: Optional[Dict[str, float]] = None,
    notification_prefs: Optional[Dict[str, bool]] = None,
) -> dict:
    """Compute complete budget status, category breakdown, and rule-based forecast."""
    total_budget = float(trip.get("totalBudget", 0))
    total_expenses = round_money(sum(float(e.get("amount", 0)) for e in expenses))
    remaining_budget = calculate_remaining_budget(total_budget, total_expenses)
    utilization_pct = calculate_budget_percentage(total_budget, total_expenses)

    total_days, days_travelled = compute_trip_days(trip["startDate"], trip.get("endDate"))
    daily_average = calculate_daily_average(total_expenses, days_travelled)
    predicted_final = predict_final_expense(total_expenses, days_travelled, total_days)

    expected_overspend = 0.0
    if predicted_final is not None and predicted_final > total_budget:
        expected_overspend = round_money(predicted_final - total_budget)

    # Category totals vs category allocations
    category_spent: Dict[str, float] = {}
    for exp in expenses:
        cat = exp.get("category", "Other")
        category_spent[cat] = round_money(category_spent.get(cat, 0.0) + float(exp.get("amount", 0)))

    allocations = trip.get("categoryAllocations") or {}
    category_warnings = []
    for cat, spent in category_spent.items():
        allocated = float(allocations.get(cat, 0))
        if allocated > 0 and spent > allocated:
            category_warnings.append(
                {
                    "key": f"category_exceeded_{cat}",
                    "level": "warning",
                    "title": f"{cat} Allocation Exceeded",
                    "message": f"Spent {spent} vs planned {round_money(allocated)} in {cat}.",
                    "category": cat,
                }
            )

    alerts = check_budget_alert(
        total_budget=total_budget,
        total_expenses=total_expenses,
        thresholds=thresholds,
        predicted_final=predicted_final,
    )
    alerts.extend(category_warnings)
    alerts = filter_alerts_by_preferences(alerts, notification_prefs)

    cfg = {
        "warning_75": 75.0,
        "critical_90": 90.0,
        "exceeded_100": 100.0,
    }
    if thresholds:
        cfg.update(thresholds)

    if utilization_pct > cfg["exceeded_100"]:
        budget_status = "Over Budget"
    elif utilization_pct >= cfg["critical_90"]:
        budget_status = "Critical"
    elif utilization_pct >= cfg["warning_75"]:
        budget_status = "Warning"
    else:
        budget_status = "On Track"

    return {
        "tripId": trip["id"],
        "tripName": trip["tripName"],
        "currency": trip.get("currency", "INR"),
        "totalBudget": round_money(total_budget),
        "totalExpenses": total_expenses,
        "remainingBudget": remaining_budget,
        "utilizationPercentage": utilization_pct,
        "totalDays": total_days,
        "daysTravelled": days_travelled,
        "dailyAverage": daily_average,
        "predictedFinalExpense": predicted_final,
        "expectedOverspending": expected_overspend,
        "budgetStatus": budget_status,
        "categoryAllocations": allocations,
        "categorySpent": category_spent,
        "alerts": alerts,
        "forecastMethod": "Rule-based linear daily projection",
    }

"""Smart Budget Predictor and trip budget summary service."""

from datetime import date
import math
from typing import Dict, Optional

from app.utils.calculations import (
    calculate_budget_percentage,
    calculate_daily_average,
    calculate_remaining_budget,
    check_budget_alert,
    predict_final_expense,
    round_money,
)
from app.utils.validators import parse_iso_date, safe_compute_trip_days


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


def _resolve_reference_date(reference_date: Optional[str | date]) -> date:
    if isinstance(reference_date, date):
        return reference_date
    if isinstance(reference_date, str) and reference_date.strip():
        try:
            return parse_iso_date(reference_date.strip())
        except ValueError:
            pass
    return date.today()


def build_trip_budget_summary(
    trip: dict,
    expenses: list[dict],
    thresholds: Optional[Dict[str, float]] = None,
    notification_prefs: Optional[Dict[str, bool]] = None,
    reference_date: Optional[str | date] = None,
) -> dict:
    """Compute complete budget status, category breakdown, and rule-based forecast."""
    currency = trip.get("currency", "INR")
    total_budget = round_money(max(0.0, float(trip.get("totalBudget") or 0)))

    # Deduplicate expense records by ID (if present) and ignore invalid amounts
    seen_ids = set()
    valid_expenses: list[tuple[float, dict]] = []
    valid_dated_expenses: list[tuple[date, float, dict]] = []
    invalid_date_count = 0

    for exp in expenses or []:
        if not isinstance(exp, dict):
            continue
        exp_id = exp.get("id")
        if exp_id:
            if exp_id in seen_ids:
                continue
            seen_ids.add(exp_id)

        try:
            amt = float(exp.get("amount", 0))
        except (TypeError, ValueError):
            continue
        if not math.isfinite(amt) or amt <= 0:
            continue

        valid_expenses.append((amt, exp))
        raw_date = str(exp.get("date") or "").strip()
        try:
            parsed_date = parse_iso_date(raw_date)
            valid_dated_expenses.append((parsed_date, amt, exp))
        except ValueError:
            invalid_date_count += 1

    total_expenses = round_money(sum(amt for amt, _ in valid_expenses))
    remaining_budget = calculate_remaining_budget(total_budget, total_expenses)
    utilization_pct = calculate_budget_percentage(total_budget, total_expenses)

    ref_date = _resolve_reference_date(reference_date)
    total_days, days_travelled, trip_phase, trip_date_error = safe_compute_trip_days(
        trip.get("startDate"),
        trip.get("endDate"),
        today=ref_date,
    )

    cfg = {
        "warning_75": 75.0,
        "critical_90": 90.0,
        "exceeded_100": 100.0,
    }
    if thresholds:
        cfg.update(thresholds)

    elapsed_expenses = 0.0
    daily_average = 0.0
    predicted_final: Optional[float] = None
    expected_overspend = 0.0
    data_warning: Optional[str] = None

    if trip_phase == "invalid_dates":
        prediction_status = "Insufficient Expense Data"
        expected_overspend = round_money(max(0.0, total_expenses - total_budget)) if total_expenses > 0 else 0.0
        data_warning = trip_date_error or "Trip start or end date is missing or invalid."
    elif trip_phase == "future":
        prediction_status = "Trip Not Started"
        expected_overspend = (
            round_money(max(0.0, total_expenses - total_budget)) if total_expenses > total_budget else 0.0
        )
        if total_expenses > 0:
            if invalid_date_count > 0:
                data_warning = (
                    f"Trip starts on {trip.get('startDate')} (0 elapsed travel days). "
                    f"{currency} {total_expenses:,.2f} in expenses recorded, and {invalid_date_count} "
                    f"expense record(s) have missing or invalid dates."
                )
            else:
                data_warning = (
                    f"Trip has not started yet (starts {trip.get('startDate')}). "
                    f"{currency} {total_expenses:,.2f} in pre-trip expenses is already recorded; "
                    f"daily pace projection begins on the departure date."
                )
    else:
        # Ongoing or completed trip (days_travelled > 0)
        elapsed_dated = [(d, amt) for d, amt, _ in valid_dated_expenses if d <= ref_date]
        future_dated_count = sum(1 for d, _, _ in valid_dated_expenses if d > ref_date)
        elapsed_expenses = round_money(sum(amt for _, amt in elapsed_dated))

        if total_expenses == 0:
            prediction_status = "Insufficient Expense Data"
        elif len(valid_dated_expenses) == 0:
            prediction_status = "Insufficient Expense Data"
            expected_overspend = round_money(max(0.0, total_expenses - total_budget))
            data_warning = (
                f"{invalid_date_count} expense record(s) ({currency} {total_expenses:,.2f}) have missing or invalid dates. "
                f"Add valid dates (YYYY-MM-DD) to calculate daily spending projections."
            )
        elif len(elapsed_dated) == 0:
            prediction_status = "Insufficient Expense Data"
            expected_overspend = round_money(max(0.0, total_expenses - total_budget))
            data_warning = (
                "Recorded expenses are dated after the current date; "
                "daily pace projection will update once those dates are reached."
            )
        else:
            daily_average = calculate_daily_average(elapsed_expenses, days_travelled)
            predicted_final = predict_final_expense(elapsed_expenses, days_travelled, total_days)
            expected_overspend = (
                round_money(max(0.0, predicted_final - total_budget))
                if predicted_final is not None
                else 0.0
            )

            if invalid_date_count > 0 and future_dated_count > 0:
                data_warning = (
                    f"{invalid_date_count} expense(s) with missing or invalid dates and "
                    f"{future_dated_count} future-dated expense(s) were excluded from daily pace."
                )
            elif invalid_date_count > 0:
                data_warning = (
                    f"{invalid_date_count} expense record(s) had missing or invalid dates and "
                    f"were excluded from daily pace."
                )
            elif future_dated_count > 0:
                data_warning = (
                    f"{future_dated_count} future-dated expense record(s) were excluded from current elapsed daily pace."
                )

            if expected_overspend > 0:
                prediction_status = "Expected Overspending"
            elif total_budget > 0 and (
                (predicted_final is not None and predicted_final >= total_budget * (cfg["warning_75"] / 100.0))
                or utilization_pct >= cfg["warning_75"]
            ):
                prediction_status = "Approaching Budget Limit"
            else:
                prediction_status = "On Track"

    # Category totals vs category allocations (using validated, deduplicated expenses)
    category_spent: Dict[str, float] = {}
    for amt, exp in valid_expenses:
        cat = exp.get("category", "Other")
        category_spent[cat] = round_money(category_spent.get(cat, 0.0) + amt)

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
        "currency": currency,
        "totalBudget": total_budget,
        "totalExpenses": total_expenses,
        "elapsedExpenses": elapsed_expenses,
        "remainingBudget": remaining_budget,
        "utilizationPercentage": utilization_pct,
        "totalDays": total_days,
        "daysTravelled": days_travelled,
        "tripPhase": trip_phase,
        "dailyAverage": daily_average,
        "predictedFinalExpense": predicted_final,
        "expectedOverspending": expected_overspend,
        "predictionStatus": prediction_status,
        "dataWarning": data_warning,
        "invalidExpenseDatesCount": invalid_date_count,
        "budgetStatus": budget_status,
        "categoryAllocations": allocations,
        "categorySpent": category_spent,
        "alerts": alerts,
        "forecastMethod": "Rule-based linear daily projection",
    }

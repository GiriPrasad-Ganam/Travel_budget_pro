"""Unit tests for reusable financial, prediction, and group-split calculations."""

import pytest

from app.utils.calculations import (
    allocate_budget_by_categories,
    calculate_budget_percentage,
    calculate_daily_average,
    calculate_group_split,
    calculate_remaining_budget,
    calculate_settlements,
    check_budget_alert,
    predict_final_expense,
)


def test_remaining_budget():
    assert calculate_remaining_budget(30000, 12500.50) == 17499.50
    assert calculate_remaining_budget(10000, 12000) == -2000.00


def test_budget_percentage_and_zero_budget():
    assert calculate_budget_percentage(20000, 10000) == 50.0
    assert calculate_budget_percentage(0, 500) == 0.0
    assert calculate_budget_percentage(-100, 500) == 0.0


def test_daily_average_and_zero_days():
    assert calculate_daily_average(10000, 2) == 5000.0
    assert calculate_daily_average(10000, 0) == 0.0
    assert calculate_daily_average(10000, -3) == 0.0


def test_predict_final_expense():
    # Prompt example: budget 20,000, 5 days, 2 days travelled, 10,000 spent -> 25,000 predicted
    assert predict_final_expense(10000, 2, 5) == 25000.0
    assert predict_final_expense(10000, 0, 5) is None
    assert predict_final_expense(10000, 2, 0) is None


def test_group_split_equal_and_custom():
    equal = calculate_group_split(3000, ["Asha", "Rahul", "Vikram"], "equal")
    assert equal == {"Asha": 1000.0, "Rahul": 1000.0, "Vikram": 1000.0}

    # Penny-accurate remainder distribution
    uneven = calculate_group_split(100, ["A", "B", "C"], "equal")
    assert round(sum(uneven.values()), 2) == 100.0

    custom = calculate_group_split(
        1000,
        ["A", "B"],
        "custom",
        {"A": 650, "B": 350},
    )
    assert custom == {"A": 650.0, "B": 350.0}

    with pytest.raises(ValueError):
        calculate_group_split(1000, ["A", "B"], "custom", {"A": 500, "B": 200})

    pct = calculate_group_split(1000, ["A", "B", "C"], "percentage", {"A": 50, "B": 30, "C": 20})
    assert pct == {"A": 500.0, "B": 300.0, "C": 200.0}

    sh = calculate_group_split(900, ["A", "B"], "shares", {"A": 2, "B": 1})
    assert sh == {"A": 600.0, "B": 300.0}


def test_settlements_who_owes_whom():
    expenses = [
        {"paidBy": "Asha", "amount": 3000, "shares": {"Asha": 1000, "Rahul": 1000, "Vikram": 1000}}
    ]
    res = calculate_settlements(expenses, ["Asha", "Rahul", "Vikram"])
    assert res["balances"]["Asha"] == 2000.0
    assert res["balances"]["Rahul"] == -1000.0
    assert res["balances"]["Vikram"] == -1000.0
    assert res["isZeroSum"] is True
    assert res["totalOwed"] == res["totalReceivable"]
    assert len(res["settlements"]) == 2

    # Pending settlement must not affect balances; Settled payment adjusts remaining balances
    recorded = [
        {"fromMember": "Rahul", "toMember": "Asha", "amount": 1000, "status": "Pending"},
        {"fromMember": "Vikram", "toMember": "Asha", "amount": 400, "status": "Settled"},
    ]
    res2 = calculate_settlements(expenses, ["Asha", "Rahul", "Vikram"], recorded)
    assert res2["expenseBalances"]["Asha"] == 2000.0
    assert res2["balances"]["Asha"] == 1600.0
    assert res2["balances"]["Rahul"] == -1000.0
    assert res2["balances"]["Vikram"] == -600.0
    assert res2["isZeroSum"] is True
    assert res2["totalOwed"] == res2["totalReceivable"] == 1600.0


def test_budget_alerts_thresholds():
    alerts_50 = check_budget_alert(10000, 5000)
    assert any(a["key"] == "budget_50" for a in alerts_50)

    alerts_90 = check_budget_alert(10000, 9200)
    assert any(a["key"] == "budget_90" for a in alerts_90)

    alerts_over = check_budget_alert(20000, 21000, predicted_final=25000)
    keys = {a["key"] for a in alerts_over}
    assert "budget_exceeded" in keys
    assert "predicted_overspend" in keys


def test_allocate_budget_by_categories():
    res = allocate_budget_by_categories(30000, hotel_preference="standard")
    assert res["plannedTotal"] == 27000.0
    assert res["remainingBudget"] == 3000.0
    assert res["allocations"]["Accommodation"] == 9000.0

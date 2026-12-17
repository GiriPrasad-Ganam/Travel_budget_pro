"""Reusable financial, budget prediction, and group-split calculations."""

from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional


def round_money(value: float | int | Decimal) -> float:
    """Round a numeric monetary value to 2 decimal places using half-up rounding."""
    if value is None:
        return 0.0
    dec = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return float(dec)


def calculate_remaining_budget(total_budget: float, total_expenses: float) -> float:
    """Return remaining budget (total_budget - total_expenses)."""
    budget = Decimal(str(total_budget or 0))
    expenses = Decimal(str(total_expenses or 0))
    return round_money(budget - expenses)


def calculate_budget_percentage(total_budget: float, total_expenses: float) -> float:
    """Return budget utilization percentage; returns 0.0 when total_budget <= 0."""
    if total_budget is None or total_budget <= 0:
        return 0.0
    expenses = max(0.0, float(total_expenses or 0))
    pct = (Decimal(str(expenses)) / Decimal(str(total_budget))) * Decimal("100")
    return round_money(pct)


def calculate_daily_average(total_expenses: float, days_travelled: int) -> float:
    """Return average daily expense; returns 0.0 when days_travelled <= 0."""
    if days_travelled is None or days_travelled <= 0:
        return 0.0
    expenses = max(0.0, float(total_expenses or 0))
    avg = Decimal(str(expenses)) / Decimal(str(days_travelled))
    return round_money(avg)


def predict_final_expense(
    total_expenses: float, days_travelled: int, total_days: int
) -> Optional[float]:
    """Predict final trip expense based on current daily spending rate."""
    if (
        days_travelled is None
        or total_days is None
        or days_travelled <= 0
        or total_days <= 0
    ):
        return None
    expenses = max(0.0, float(total_expenses or 0))
    avg_daily = Decimal(str(expenses)) / Decimal(str(days_travelled))
    predicted = avg_daily * Decimal(str(total_days))
    return round_money(predicted)


def calculate_group_split(
    total_amount: float,
    participants: List[str],
    split_type: str = "equal",
    custom_shares: Optional[Dict[str, float]] = None,
) -> Dict[str, float]:
    """Calculate per-member shares for equal, custom, percentage, or share-based splits."""
    if total_amount is None or total_amount <= 0:
        raise ValueError("Total amount must be greater than zero.")
    if not participants:
        raise ValueError("At least one participant is required.")

    unique_participants = list(dict.fromkeys(p.strip() for p in participants if p and p.strip()))
    if not unique_participants:
        raise ValueError("At least one valid participant is required.")

    total_cents = int(
        (Decimal(str(total_amount)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )

    if split_type == "custom":
        if not custom_shares:
            raise ValueError("Custom shares must be provided for custom split.")
        shares: Dict[str, float] = {}
        total_custom = Decimal("0.00")
        for member in unique_participants:
            amount = Decimal(str(custom_shares.get(member, 0)))
            if amount < 0:
                raise ValueError(f"Share for {member} cannot be negative.")
            shares[member] = round_money(amount)
            total_custom += Decimal(str(shares[member]))

        expected = Decimal(str(round_money(total_amount)))
        if abs(total_custom - expected) > Decimal("0.05"):
            raise ValueError(
                f"Custom shares ({float(total_custom)}) must sum to total amount ({float(expected)})."
            )
        return shares

    if split_type == "percentage":
        if not custom_shares:
            raise ValueError("Percentages must be provided for percentage split.")
        weights: Dict[str, Decimal] = {}
        total_pct = Decimal("0.00")
        for member in unique_participants:
            pct = Decimal(str(custom_shares.get(member, 0)))
            if pct < 0:
                raise ValueError(f"Percentage for {member} cannot be negative.")
            weights[member] = pct
            total_pct += pct
        if abs(total_pct - Decimal("100")) > Decimal("0.05"):
            raise ValueError(
                f"Percentages ({float(total_pct)}%) must sum to 100%."
            )
        return _allocate_by_weights(total_cents, unique_participants, weights)

    if split_type == "shares":
        if not custom_shares:
            raise ValueError("Share weights must be provided for share-based split.")
        weights = {}
        total_weight = Decimal("0")
        for member in unique_participants:
            w = Decimal(str(custom_shares.get(member, 0)))
            if w < 0:
                raise ValueError(f"Share weight for {member} cannot be negative.")
            weights[member] = w
            total_weight += w
        if total_weight <= 0:
            raise ValueError("Total share weights must be greater than zero.")
        return _allocate_by_weights(total_cents, unique_participants, weights)

    # Equal split with penny-accurate remainder distribution
    n = len(unique_participants)
    base_cents, remainder = divmod(total_cents, n)
    result: Dict[str, float] = {}
    for idx, member in enumerate(unique_participants):
        cents = base_cents + (1 if idx < remainder else 0)
        result[member] = round_money(Decimal(cents) / Decimal("100"))
    return result


def _allocate_by_weights(
    total_cents: int,
    participants: List[str],
    weights: Dict[str, Decimal],
) -> Dict[str, float]:
    """Allocate integer cents proportionally by weights with penny-exact remainder."""
    total_weight = sum(weights.values())
    if total_weight <= 0:
        raise ValueError("Total weight must be positive.")

    raw_cents = {}
    remainders = {}
    allocated = 0
    for member in participants:
        exact = (Decimal(total_cents) * weights[member]) / total_weight
        floored = int(exact)
        raw_cents[member] = floored
        remainders[member] = exact - Decimal(floored)
        allocated += floored

    leftover = total_cents - allocated
    ordered = sorted(participants, key=lambda m: remainders[m], reverse=True)
    for idx in range(leftover):
        raw_cents[ordered[idx % len(ordered)]] += 1

    return {m: round_money(Decimal(raw_cents[m]) / Decimal("100")) for m in participants}


def calculate_settlements(
    expenses: List[dict],
    members: List[str],
    recorded_settlements: Optional[List[dict]] = None,
) -> Dict[str, object]:
    """Compute original expense net balances, settled payment adjustments, and suggested settlements.

    - Expense net balance for member m = total paid - total allocated share.
    - Only settlements with status == 'Settled' adjust remaining net balances.
      Pending settlements and prior suggestions never alter expense balances.
    - Total net balance across all members is verified to sum to 0.00 (+/- 0.01 tolerance).
    """
    expense_balances: Dict[str, Decimal] = {m: Decimal("0.00") for m in members}

    for exp in expenses:
        paid_by = exp.get("paidBy")
        amount = Decimal(str(exp.get("amount", 0)))
        shares = exp.get("shares") or {}
        if paid_by:
            expense_balances[paid_by] = expense_balances.get(paid_by, Decimal("0.00")) + amount
        for member, share_val in shares.items():
            expense_balances[member] = expense_balances.get(member, Decimal("0.00")) - Decimal(
                str(share_val)
            )

    net_balances: Dict[str, Decimal] = dict(expense_balances)
    for item in recorded_settlements or []:
        if (item.get("status") or "").lower() != "settled":
            continue
        payer = item.get("fromMember")
        receiver = item.get("toMember")
        amt = Decimal(str(item.get("amount", 0)))
        if payer and receiver and payer != receiver and amt > Decimal("0"):
            net_balances[payer] = net_balances.get(payer, Decimal("0.00")) + amt
            net_balances[receiver] = net_balances.get(receiver, Decimal("0.00")) - amt

    rounded_expense_balances = {m: round_money(val) for m, val in expense_balances.items()}
    rounded_balances = {m: round_money(val) for m, val in net_balances.items()}

    total_net = round_money(sum(Decimal(str(v)) for v in rounded_balances.values()))

    debtors = [
        [m, -Decimal(str(val))]
        for m, val in rounded_balances.items()
        if val < -0.009
    ]
    creditors = [
        [m, Decimal(str(val))]
        for m, val in rounded_balances.items()
        if val > 0.009
    ]
    debtors.sort(key=lambda x: x[1], reverse=True)
    creditors.sort(key=lambda x: x[1], reverse=True)

    settlements = []
    seen_pairs = set()
    i = 0
    j = 0
    while i < len(debtors) and j < len(creditors):
        debtor, debt_amt = debtors[i]
        creditor, cred_amt = creditors[j]
        transfer = min(debt_amt, cred_amt)
        if transfer > Decimal("0.009") and (debtor, creditor) not in seen_pairs:
            seen_pairs.add((debtor, creditor))
            settlements.append(
                {
                    "fromMember": debtor,
                    "toMember": creditor,
                    "amount": round_money(transfer),
                }
            )
        debtors[i][1] -= transfer
        creditors[j][1] -= transfer
        if debtors[i][1] <= Decimal("0.009"):
            i += 1
        if creditors[j][1] <= Decimal("0.009"):
            j += 1

    total_owed = round_money(sum(s["amount"] for s in settlements))
    total_receivable = round_money(
        sum(Decimal(str(v)) for v in rounded_balances.values() if v > 0.009)
    )

    return {
        "expenseBalances": rounded_expense_balances,
        "balances": rounded_balances,
        "settlements": settlements,
        "totalNetBalance": total_net,
        "isZeroSum": abs(total_net) <= 0.01,
        "totalOwed": total_owed,
        "totalReceivable": total_receivable,
    }


def check_budget_alert(
    total_budget: float,
    total_expenses: float,
    thresholds: Optional[Dict[str, float]] = None,
    predicted_final: Optional[float] = None,
) -> List[Dict[str, object]]:
    """Evaluate budget thresholds and return triggered alert descriptors."""
    if total_budget is None or total_budget <= 0:
        return []

    cfg = {
        "warning_50": 50.0,
        "warning_75": 75.0,
        "critical_90": 90.0,
        "exceeded_100": 100.0,
    }
    if thresholds:
        cfg.update(thresholds)

    pct = calculate_budget_percentage(total_budget, total_expenses)
    alerts: List[Dict[str, object]] = []

    if pct > cfg["exceeded_100"]:
        alerts.append(
            {
                "key": "budget_exceeded",
                "level": "danger",
                "title": "Budget Exceeded",
                "message": f"You have spent {pct:.1f}% of your budget ({round_money(total_expenses)} / {round_money(total_budget)}).",
                "percentage": pct,
            }
        )
    elif pct >= cfg["critical_90"]:
        alerts.append(
            {
                "key": "budget_90",
                "level": "danger",
                "title": f"Critical Budget Alert ({cfg['critical_90']:g}%+)",
                "message": f"You have used {pct:.1f}% of your total budget.",
                "percentage": pct,
            }
        )
    elif pct >= cfg["warning_75"]:
        alerts.append(
            {
                "key": "budget_75",
                "level": "warning",
                "title": f"Budget Warning ({cfg['warning_75']:g}%+)",
                "message": f"You have used {pct:.1f}% of your total budget.",
                "percentage": pct,
            }
        )
    elif pct >= cfg["warning_50"]:
        alerts.append(
            {
                "key": "budget_50",
                "level": "info",
                "title": f"Halfway Budget Notice ({cfg['warning_50']:g}%+)",
                "message": f"You have used {pct:.1f}% of your total budget.",
                "percentage": pct,
            }
        )

    if predicted_final is not None and predicted_final > total_budget:
        overspend = round_money(predicted_final - total_budget)
        alerts.append(
            {
                "key": "predicted_overspend",
                "level": "warning",
                "title": "Predicted Overspending",
                "message": f"At your current daily pace, final spending is projected at {round_money(predicted_final)} (+{overspend} over budget).",
                "percentage": pct,
            }
        )

    return alerts


def allocate_budget_by_categories(
    total_budget: float,
    hotel_preference: str = "standard",
    travel_type: str = "leisure",
    trip_type: str = "round_trip",
) -> Dict[str, object]:
    """Generate default category-wise budget allocation with 10% unallocated buffer."""
    if total_budget is None or total_budget <= 0:
        raise ValueError("Total budget must be greater than zero.")

    # Weights sum to 0.90 so 10% remains as unallocated flexibility buffer
    weights = {
        "Accommodation": 0.30,
        "Transportation": 0.10 if trip_type == "round_trip" else 0.06,
        "Food": 0.17,
        "Activities": 0.10 if trip_type == "round_trip" else 0.12,
        "Shopping": 0.07,
        "Local transport": 0.06,
        "Emergency reserve": 0.10 if trip_type == "round_trip" else 0.12,
    }

    if hotel_preference == "budget":
        weights["Accommodation"] = 0.22
        weights["Activities"] = 0.14
        weights["Food"] = 0.21
    elif hotel_preference == "premium":
        weights["Accommodation"] = 0.36
        weights["Shopping"] = 0.05
        weights["Local transport"] = 0.05
        weights["Emergency reserve"] = 0.07

    if travel_type == "adventure":
        weights["Activities"] += 0.06
        weights["Shopping"] = max(0.02, weights["Shopping"] - 0.04)
        weights["Food"] = max(0.12, weights["Food"] - 0.02)
    elif travel_type == "family":
        weights["Food"] += 0.03
        weights["Local transport"] += 0.02
        weights["Shopping"] = max(0.03, weights["Shopping"] - 0.03)
        weights["Activities"] = max(0.08, weights["Activities"] - 0.02)
    elif travel_type == "business":
        weights["Transportation"] += 0.05
        weights["Local transport"] += 0.02
        weights["Activities"] = max(0.04, weights["Activities"] - 0.05)
        weights["Shopping"] = max(0.02, weights["Shopping"] - 0.02)

    allocations = {
        cat: round_money(Decimal(str(total_budget)) * Decimal(str(w)))
        for cat, w in weights.items()
    }
    planned_total = round_money(sum(allocations.values()))
    remaining_buffer = calculate_remaining_budget(total_budget, planned_total)

    return {
        "allocations": allocations,
        "plannedTotal": planned_total,
        "remainingBudget": remaining_buffer,
    }

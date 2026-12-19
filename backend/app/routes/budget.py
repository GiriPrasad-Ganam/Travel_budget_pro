"""Budget management, predictor, and alert routes."""

from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import get_current_user, get_db, get_user_profile
from app.schemas.budget_schema import BudgetAllocationsUpdate
from app.services import budget_predictor, expense_service, notification_service, trip_service
from app.utils.calculations import allocate_budget_by_categories, round_money

router = APIRouter(tags=["Budget"])


@router.get("/api/budget/{trip_id}")
def get_trip_budget(
    trip_id: str,
    referenceDate: Optional[str] = Query(default=None, description="Caller local date (YYYY-MM-DD)"),
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Get budget summary, category breakdown, and alerts for a trip."""
    trip = trip_service.get_trip(db, user["uid"], trip_id)
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    expenses = expense_service.list_expenses(db, user["uid"], trip_id=trip_id)
    profile = get_user_profile(db, user["uid"], user.get("email", ""), user.get("name", ""))
    summary = budget_predictor.build_trip_budget_summary(
        trip,
        expenses,
        thresholds=profile.get("alertThresholds"),
        notification_prefs=profile.get("notificationPreferences"),
        reference_date=referenceDate,
    )
    notification_service.sync_trip_notifications(db, user["uid"], trip_id, summary["alerts"])
    return summary


@router.put("/api/budget/{trip_id}/allocations")
def update_trip_allocations(
    trip_id: str,
    payload: BudgetAllocationsUpdate,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Update editable category budget allocations for a trip without overwriting other trip fields."""
    trip = trip_service.get_trip(db, user["uid"], trip_id)
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")

    cleaned = {k: round_money(max(0.0, float(v))) for k, v in payload.allocations.items()}
    updated_at = datetime.now(timezone.utc).isoformat()
    db.collection("trips").document(trip_id).update(
        {"categoryAllocations": cleaned, "updatedAt": updated_at}
    )
    trip["categoryAllocations"] = cleaned
    return {"tripId": trip_id, "categoryAllocations": cleaned, "updatedAt": updated_at}


@router.post("/api/budget/{trip_id}/allocations/reset")
def reset_trip_allocations(
    trip_id: str,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Reset category allocations for a trip to recommended defaults."""
    trip = trip_service.get_trip(db, user["uid"], trip_id)
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")

    recommended = allocate_budget_by_categories(float(trip.get("totalBudget", 0)))["allocations"]
    updated_at = datetime.now(timezone.utc).isoformat()
    db.collection("trips").document(trip_id).update(
        {"categoryAllocations": recommended, "updatedAt": updated_at}
    )
    return {"tripId": trip_id, "categoryAllocations": recommended, "updatedAt": updated_at}


@router.get("/api/predict/{trip_id}")
def predict_trip_budget(
    trip_id: str,
    referenceDate: Optional[str] = Query(default=None, description="Caller local date (YYYY-MM-DD)"),
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Return Smart Budget Predictor forecast for a trip."""
    trip = trip_service.get_trip(db, user["uid"], trip_id)
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    expenses = expense_service.list_expenses(db, user["uid"], trip_id=trip_id)
    profile = get_user_profile(db, user["uid"], user.get("email", ""), user.get("name", ""))
    return budget_predictor.build_trip_budget_summary(
        trip,
        expenses,
        thresholds=profile.get("alertThresholds"),
        notification_prefs=profile.get("notificationPreferences"),
        reference_date=referenceDate,
    )


@router.get("/api/notifications")
def get_notifications(
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """List recent deduplicated budget alerts and trip reminders respecting user preferences."""
    profile = get_user_profile(db, user["uid"], user.get("email", ""), user.get("name", ""))
    prefs = profile.get("notificationPreferences") or {}
    notifications = budget_predictor.filter_alerts_by_preferences(
        notification_service.list_user_notifications(db, user["uid"]),
        prefs,
    )
    if prefs.get("tripReminders", True):
        trips = trip_service.list_trips(db, user["uid"])
        for t in trips:
            if t.get("status") == "Upcoming":
                notifications.append(
                    {
                        "id": f"reminder_{t['id']}",
                        "tripId": t["id"],
                        "level": "info",
                        "title": "Upcoming Trip Reminder",
                        "message": f"{t['tripName']} to {t['destination']} starts on {t['startDate']}.",
                        "createdAt": t.get("startDate", ""),
                    }
                )
    return notifications

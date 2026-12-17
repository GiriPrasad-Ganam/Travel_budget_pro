"""Analytics, Dashboard Summary, and Final Trip Report routes."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies import get_current_user, get_db, get_user_profile
from app.services import analytics_service, budget_predictor, expense_service, notification_service, trip_service

router = APIRouter(prefix="/api/analytics", tags=["Analytics & Reports"])


@router.get("/dashboard/summary")
def get_dashboard_summary(
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Return real aggregated dashboard metrics from Firestore."""
    profile = get_user_profile(db, user["uid"], user.get("email", ""), user.get("name", ""))
    prefs = profile.get("notificationPreferences") or {}
    trips = trip_service.list_trips(db, user["uid"])
    expenses = expense_service.list_expenses(db, user["uid"])
    notifications = budget_predictor.filter_alerts_by_preferences(
        notification_service.list_user_notifications(db, user["uid"]),
        prefs,
    )
    if prefs.get("tripReminders", True):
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
    return analytics_service.build_dashboard_summary(trips, expenses, notifications)


@router.get("/{trip_id}")
def get_trip_analytics(
    trip_id: str,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Return category-wise, daily, planned vs actual charts and final report for a trip."""
    trip = trip_service.get_trip(db, user["uid"], trip_id)
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    expenses = expense_service.list_expenses(db, user["uid"], trip_id=trip_id)
    return analytics_service.build_trip_analytics(trip, expenses)

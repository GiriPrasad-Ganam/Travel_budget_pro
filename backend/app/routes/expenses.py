"""Expense management REST API routes."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import get_current_user, get_db, get_user_profile
from app.schemas.expense_schema import ExpenseCreate, ExpenseUpdate
from app.services import budget_predictor, expense_service, notification_service, trip_service

router = APIRouter(prefix="/api/expenses", tags=["Expenses"])


def _sync_alerts_for_trip(db, user: dict, trip_id: str):
    trip = trip_service.get_trip(db, user["uid"], trip_id)
    if not trip:
        return
    expenses = expense_service.list_expenses(db, user["uid"], trip_id=trip_id)
    profile = get_user_profile(db, user["uid"], user.get("email", ""), user.get("name", ""))
    summary = budget_predictor.build_trip_budget_summary(
        trip,
        expenses,
        thresholds=profile.get("alertThresholds"),
        notification_prefs=profile.get("notificationPreferences"),
    )
    notification_service.sync_trip_notifications(db, user["uid"], trip_id, summary["alerts"])


@router.get("")
def list_user_expenses(
    tripId: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    startDate: Optional[str] = Query(default=None),
    endDate: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """List expenses for the authenticated user with optional filters."""
    return expense_service.list_expenses(
        db,
        user["uid"],
        trip_id=tripId,
        category=category,
        start_date=startDate,
        end_date=endDate,
        search=search,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user_expense(
    payload: ExpenseCreate,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Create a new expense and evaluate budget alerts."""
    created = expense_service.create_expense(db, user["uid"], payload)
    if not created:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Associated trip not found.",
        )
    _sync_alerts_for_trip(db, user, payload.tripId)
    return created


@router.put("/{expense_id}")
def update_user_expense(
    expense_id: str,
    payload: ExpenseUpdate,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Update an existing expense."""
    updated = expense_service.update_expense(db, user["uid"], expense_id, payload)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")
    _sync_alerts_for_trip(db, user, updated["tripId"])
    return updated


@router.delete("/{expense_id}")
def delete_user_expense(
    expense_id: str,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Delete an expense and re-evaluate trip budget alerts."""
    existing = expense_service.get_expense(db, user["uid"], expense_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")
    deleted = expense_service.delete_expense(db, user["uid"], expense_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")
    _sync_alerts_for_trip(db, user, existing["tripId"])
    return {"message": "Expense deleted successfully.", "id": expense_id}

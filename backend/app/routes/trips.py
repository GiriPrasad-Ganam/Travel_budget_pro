"""Trip management REST API routes."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import get_current_user, get_db
from app.schemas.trip_schema import TripCreate, TripUpdate
from app.services import trip_service

router = APIRouter(prefix="/api/trips", tags=["Trips"])


@router.get("")
def list_user_trips(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """List all trips for the authenticated user."""
    return trip_service.list_trips(db, user["uid"], status_filter=status_filter, search=search)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user_trip(
    payload: TripCreate,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Create a new trip for the authenticated user."""
    return trip_service.create_trip(db, user["uid"], payload)


@router.get("/{trip_id}")
def get_user_trip(
    trip_id: str,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Get a single trip by ID."""
    trip = trip_service.get_trip(db, user["uid"], trip_id)
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    return trip


@router.put("/{trip_id}")
def update_user_trip(
    trip_id: str,
    payload: TripUpdate,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Update an existing trip."""
    try:
        updated = trip_service.update_trip(db, user["uid"], trip_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    return updated


@router.delete("/{trip_id}", status_code=status.HTTP_200_OK)
def delete_user_trip(
    trip_id: str,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Delete a trip and its expenses."""
    deleted = trip_service.delete_trip(db, user["uid"], trip_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    return {"message": "Trip deleted successfully.", "id": trip_id}

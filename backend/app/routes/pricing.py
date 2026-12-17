"""Dedicated Live Travel Pricing REST API routes (Amadeus Self-Service)."""

import os
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import get_current_user
from app.services import amadeus_service
from app.utils.validators import validate_date_range

router = APIRouter(prefix="/api/pricing", tags=["Live Travel Pricing"])


@router.get("/status")
def get_pricing_provider_status(user: dict = Depends(get_current_user)):
    """Report whether Amadeus live pricing is configured (never exposing secrets)."""
    return {
        "amadeusConfigured": amadeus_service.is_amadeus_configured(),
        "environment": os.getenv("AMADEUS_ENV", "test").strip().lower(),
    }


@router.get("/hotels")
def search_live_hotels(
    destination: str = Query(min_length=2, max_length=120),
    checkInDate: str = Query(pattern=r"^\d{4}-\d{2}-\d{2}$"),
    checkOutDate: str = Query(pattern=r"^\d{4}-\d{2}-\d{2}$"),
    adults: int = Query(default=2, gt=0, le=20),
    currency: str = Query(default="INR", min_length=3, max_length=6),
    user: dict = Depends(get_current_user),
):
    """Search live hotel availability and prices via Amadeus Hotel List & Offers APIs."""
    try:
        validate_date_range(checkInDate, checkOutDate)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if not amadeus_service.is_amadeus_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Amadeus API credentials are not configured on the backend.",
        )

    try:
        hotels = amadeus_service.search_hotels(
            destination=destination,
            check_in_date=checkInDate,
            check_out_date=checkOutDate,
            adults=adults,
            target_currency=currency.upper(),
        )
        return {"provider": "Amadeus", "count": len(hotels), "hotels": hotels}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.get("/flights")
def search_live_flights(
    origin: str = Query(min_length=2, max_length=120),
    destination: str = Query(min_length=2, max_length=120),
    departureDate: str = Query(pattern=r"^\d{4}-\d{2}-\d{2}$"),
    returnDate: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    adults: int = Query(default=1, gt=0, le=20),
    currency: str = Query(default="INR", min_length=3, max_length=6),
    user: dict = Depends(get_current_user),
):
    """Search live flight offers via Amadeus Flight Offers Search API."""
    if returnDate:
        try:
            validate_date_range(departureDate, returnDate)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if not amadeus_service.is_amadeus_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Amadeus API credentials are not configured on the backend.",
        )

    try:
        flights = amadeus_service.search_flights(
            origin=origin,
            destination=destination,
            departure_date=departureDate,
            return_date=returnDate,
            adults=adults,
            target_currency=currency.upper(),
        )
        return {"provider": "Amadeus", "count": len(flights), "flights": flights}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.get("/activities")
def search_live_activities(
    destination: str = Query(min_length=2, max_length=120),
    radius: int = Query(default=10, ge=1, le=50),
    currency: str = Query(default="INR", min_length=3, max_length=6),
    user: dict = Depends(get_current_user),
):
    """Search live tours and activities via Amadeus Tours & Activities API."""
    if not amadeus_service.is_amadeus_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Amadeus API credentials are not configured on the backend.",
        )

    try:
        activities = amadeus_service.search_activities(
            destination=destination,
            radius_km=radius,
            target_currency=currency.upper(),
        )
        return {"provider": "Amadeus", "count": len(activities), "activities": activities}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

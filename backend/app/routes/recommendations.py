"""Smart Travel Planner and Recommendation routes."""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import get_current_user, get_db, get_user_profile
from app.providers import currency as currency_provider
from app.schemas.recommendation_schema import (
    PlanRecalculateRequest,
    SaveCustomizedPlanRequest,
    SmartPlanRequest,
)
from app.schemas.trip_schema import TripCreate
from app.services import recommendation_service, travel_recommendation_service, trip_service

router = APIRouter(prefix="/api/recommendations", tags=["Smart Planner & Recommendations"])


@router.get("")
def get_sample_recommendations(
    destination: str = Query(default="Goa"),
    budget: float = Query(default=30000, gt=0),
    travelers: int = Query(default=2, gt=0),
    startDate: str = Query(default="2026-12-15"),
    endDate: str = Query(default="2026-12-19"),
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Return budget-filtered sample recommendations for a destination."""
    profile = get_user_profile(db, user["uid"], user.get("email", ""), user.get("name", ""))
    return recommendation_service.generate_smart_plan(
        {
            "origin": "Origin City",
            "destination": destination,
            "startDate": startDate,
            "endDate": endDate,
            "travelers": travelers,
            "totalBudget": budget,
            "currency": profile.get("preferredCurrency", "INR"),
            "hotelPreference": "standard",
            "travelType": "leisure",
        },
        user_plan=profile.get("plan", "Basic"),
    )


@router.post("/generate")
async def generate_smart_travel_plan(
    payload: SmartPlanRequest,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Generate a complete Smart Travel Planner budget & recommendations powered by Google Gemini."""
    profile = get_user_profile(db, user["uid"], user.get("email", ""), user.get("name", ""))
    user_plan = profile.get("plan", "Basic")
    return await travel_recommendation_service.generate_ai_smart_plan(
        payload.model_dump(),
        user_plan=user_plan,
    )


@router.get("/currency/convert")
def convert_currency_endpoint(
    amount: float = Query(ge=0),
    base: str = Query(default="INR", min_length=3, max_length=6),
    target: str = Query(default="USD", min_length=3, max_length=6),
    user: dict = Depends(get_current_user),
):
    """Convert currency using Frankfurter API (ECB reference rates)."""
    return currency_provider.convert_currency(amount=amount, base_currency=base, target_currency=target)


@router.post("/recalculate")
def recalculate_budget(
    payload: PlanRecalculateRequest,
    user: dict = Depends(get_current_user),
):
    """Recalculate remaining budget when user changes hotel, transport, restaurants, or activities."""
    return recommendation_service.recalculate_plan_budget(
        total_budget=payload.totalBudget,
        selected_hotel_cost=payload.selectedHotelCost,
        selected_transport_cost=payload.selectedTransportCost,
        selected_outbound_transport_cost=payload.selectedOutboundTransportCost,
        selected_return_transport_cost=payload.selectedReturnTransportCost,
        selected_restaurants_cost=payload.selectedRestaurantsCost,
        selected_activities_cost=payload.selectedActivitiesCost,
        custom_expenses_cost=payload.customExpensesCost,
        category_allocations=payload.categoryAllocations,
        trip_type=payload.tripType,
    )


@router.post("/save-plan", status_code=status.HTTP_201_CREATED)
def save_customized_trip_plan(
    payload: SaveCustomizedPlanRequest,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Save the customized Smart Travel Planner output as a Trip in Firestore."""
    trip_name = (payload.tripName or f"{payload.destination} Smart Trip").strip()
    outbound_transport = payload.selectedOutboundTransport or payload.selectedTransport
    return_transport = None if payload.tripType == "one_way" else payload.selectedReturnTransport

    trip_payload = TripCreate(
        tripType=payload.tripType,
        tripName=trip_name,
        origin=payload.origin,
        destination=payload.destination,
        startDate=payload.startDate,
        endDate=None if payload.tripType == "one_way" else payload.endDate,
        travelers=payload.travelers,
        totalBudget=payload.totalBudget,
        currency=payload.currency,
        description="Created via Smart Travel Planner",
        categoryAllocations=payload.categoryAllocations,
        selectedPlan={
            "tripType": payload.tripType,
            "hotel": payload.selectedHotel,
            "transport": outbound_transport,
            "outboundTransport": outbound_transport,
            "returnTransport": return_transport,
            "restaurants": payload.selectedRestaurants,
            "activities": payload.selectedActivities,
            "customExpenses": payload.customExpenses,
        },
    )
    created_trip = trip_service.create_trip(db, user["uid"], trip_payload)

    # Also store a reference in recommendations collection
    db.collection("recommendations").add(
        {
            "userId": user["uid"],
            "tripId": created_trip["id"],
            "destination": payload.destination,
            "selectedPlan": created_trip["selectedPlan"],
        }
    )
    return created_trip

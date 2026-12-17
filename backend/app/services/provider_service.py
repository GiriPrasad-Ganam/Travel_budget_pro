"""Multi-provider orchestration service for Smart Travel Planner."""

from typing import Dict

from app.providers import (
    activities as activities_provider,
    attractions as attractions_provider,
    buses as buses_provider,
    currency as currency_provider,
    flights as flights_provider,
    hotels as hotels_provider,
    restaurants as restaurants_provider,
    trains as trains_provider,
    transport as transport_provider,
)
from app.utils.calculations import allocate_budget_by_categories, round_money
from app.utils.validators import compute_trip_days


def orchestrate_smart_plan(request_data: dict, user_plan: str = "Basic") -> dict:
    """Collect results across all modular providers without letting one failure break others."""
    origin = request_data["origin"]
    destination = request_data["destination"]
    start_date = request_data["startDate"]
    end_date = request_data["endDate"]
    travelers = int(request_data["travelers"])
    total_budget = float(request_data["totalBudget"])
    currency = (request_data.get("currency") or "INR").upper()
    travel_type = request_data.get("travelType", "leisure")
    hotel_tier = request_data.get("hotelPreference", "standard")

    total_days, _ = compute_trip_days(start_date, end_date)
    nights = max(1, total_days - 1)
    is_pro = user_plan == "Pro"

    allocation_info = allocate_budget_by_categories(
        total_budget=total_budget,
        hotel_preference=hotel_tier,
        travel_type=travel_type,
    )
    allocations = allocation_info["allocations"]

    # Basic vs Pro result limits (never inventing extra API results for Pro)
    hotel_limit = 8 if is_pro else 4
    flight_limit = 6 if is_pro else 3
    activity_limit = 8 if is_pro else 4
    place_limit = 10 if is_pro else 5

    hotels_res = hotels_provider.search_hotels(
        destination=destination,
        check_in=start_date,
        check_out=end_date,
        travelers=travelers,
        hotel_tier=hotel_tier,
        currency=currency,
        max_results=hotel_limit,
    )
    flights_res = flights_provider.search_flights(
        origin=origin,
        destination=destination,
        departure_date=start_date,
        return_date=end_date,
        passengers=travelers,
        currency=currency,
        max_results=flight_limit,
    )
    activities_res = activities_provider.search_activities(
        destination=destination,
        travelers=travelers,
        currency=currency,
        max_results=activity_limit,
    )
    attractions_res = attractions_provider.search_attractions(
        destination=destination,
        max_results=place_limit,
    )
    restaurants_res = restaurants_provider.search_restaurants(
        destination=destination,
        max_results=place_limit,
    )
    local_transport_res = transport_provider.get_local_transport_options(
        origin=origin,
        destination=destination,
        total_days=total_days,
        currency=currency,
    )
    trains_res = trains_provider.get_train_links(origin, destination, start_date)
    buses_res = buses_provider.get_bus_links(origin, destination, start_date)
    currency_res = currency_provider.convert_currency(total_budget, currency, "USD" if currency == "INR" else "INR")

    # Respect user's budget & hotel tier when picking defaults (Pro never auto-picks luxury over budget)
    hotel_candidates = [h for h in hotels_res["results"] if h.get("price") is not None]
    affordable_hotels = [h for h in hotel_candidates if h["price"] <= allocations["Accommodation"]]
    default_hotel = (
        affordable_hotels[0]
        if affordable_hotels
        else (hotel_candidates[0] if hotel_candidates else None)
    )

    flight_candidates = [f for f in flights_res["results"] if f.get("price") is not None]
    default_flight = flight_candidates[0] if flight_candidates else None

    activity_candidates = [a for a in activities_res["results"] if a.get("price") is not None]

    budget_warnings = []
    if default_hotel and default_hotel["price"] > allocations["Accommodation"]:
        budget_warnings.append(
            f"Lowest hotel option ({default_hotel['name']}: {default_hotel['currency']} {default_hotel['price']}) "
            f"exceeds Accommodation allocation ({currency} {allocations['Accommodation']})."
        )

    optimization_tips = []
    if is_pro:
        if budget_warnings:
            optimization_tips.append(
                "Consider switching Hotel Tier to 'Budget' or adjusting Accommodation allocation to stay within your total budget."
            )
        if allocations.get("Emergency reserve", 0) < round_money(total_budget * 0.08):
            optimization_tips.append(
                "Pro Tip: Keeping at least 8–10% in Emergency reserve helps absorb last-minute transit changes."
            )
        else:
            optimization_tips.append(
                "Pro Tip: Compare live/test flight offers with IRCTC trains or redBus routes before locking in transport."
            )

    return {
        "userPlan": user_plan,
        "tripSummary": {
            "origin": origin,
            "destination": destination,
            "startDate": start_date,
            "endDate": end_date,
            "totalDays": total_days,
            "nights": nights,
            "travelers": travelers,
            "totalBudget": round_money(total_budget),
            "currency": currency,
        },
        "allocations": allocations,
        "plannedTotal": allocation_info["plannedTotal"],
        "remainingBudget": allocation_info["remainingBudget"],
        "budgetWarnings": budget_warnings,
        "optimizationTips": optimization_tips,
        "providers": {
            "hotels": hotels_res,
            "flights": flights_res,
            "activities": activities_res,
            "attractions": attractions_res,
            "restaurants": restaurants_res,
            "local_transport": local_transport_res,
            "trains": trains_res,
            "buses": buses_res,
            "currency": currency_res,
        },
        "defaultSelection": {
            "hotel": default_hotel,
            "flight": default_flight,
            "activities": activity_candidates[:2],
        },
    }

"""Smart Travel Planner & Recommendation Service.

Integrates live Amadeus Self-Service APIs (Hotels, Flights, Activities) when
configured, while keeping clearly labelled sample/estimated fallbacks when
credentials are absent or an external provider fails.
"""

from datetime import datetime, timezone
from typing import Dict, List

from app.services import amadeus_service, places_service
from app.utils.calculations import allocate_budget_by_categories, calculate_remaining_budget, round_money
from app.utils.validators import compute_trip_days


SAMPLE_HOTELS = [
    {
        "id": "hotel_budget_1",
        "name": "Palm Grove Hostel & Stay",
        "tier": "budget",
        "planRequired": "Basic",
        "estimatedPricePerNight": 1400,
        "location": "Central City / Beach Road",
        "facilities": ["Free Wi-Fi", "AC", "24h Check-in"],
        "image": "https://images.unsplash.com/photo-1566073771259-6a8506099945?w=600&q=80",
        "bookingUrl": "https://www.openstreetmap.org/",
        "priceType": "estimated",
        "provider": "Sample Estimate",
        "availabilityStatus": "Estimated (Not Live)",
        "isSampleEstimate": True,
    },
    {
        "id": "hotel_std_1",
        "name": "Azure Horizon Comfort Inn",
        "tier": "standard",
        "planRequired": "Basic",
        "estimatedPricePerNight": 2200,
        "location": "Main Boulevard",
        "facilities": ["Free Wi-Fi", "Breakfast Included", "Pool", "AC"],
        "image": "https://images.unsplash.com/photo-1551882547-ff40c63fe5fa?w=600&q=80",
        "bookingUrl": "https://www.openstreetmap.org/",
        "priceType": "estimated",
        "provider": "Sample Estimate",
        "availabilityStatus": "Estimated (Not Live)",
        "isSampleEstimate": True,
    },
    {
        "id": "hotel_std_2",
        "name": "Coastal Breeze Residency",
        "tier": "standard",
        "planRequired": "Basic",
        "estimatedPricePerNight": 2800,
        "location": "Waterfront District",
        "facilities": ["Sea View", "Wi-Fi", "Parking", "Restaurant"],
        "image": "https://images.unsplash.com/photo-1582719508461-905c673771fd?w=600&q=80",
        "bookingUrl": "https://www.openstreetmap.org/",
        "priceType": "estimated",
        "provider": "Sample Estimate",
        "availabilityStatus": "Estimated (Not Live)",
        "isSampleEstimate": True,
    },
    {
        "id": "hotel_prem_1",
        "name": "Grand Meridian Resort & Spa",
        "tier": "premium",
        "planRequired": "Pro",
        "estimatedPricePerNight": 5500,
        "location": "Private Cove / Luxury Enclave",
        "facilities": ["Spa", "Infinity Pool", "Private Beach", "Fine Dining"],
        "image": "https://images.unsplash.com/photo-1542314831-068cd1dbfeeb?w=600&q=80",
        "bookingUrl": "https://www.openstreetmap.org/",
        "priceType": "estimated",
        "provider": "Sample Estimate",
        "availabilityStatus": "Estimated (Not Live)",
        "isSampleEstimate": True,
    },
    {
        "id": "hotel_budget_2",
        "name": "Backpacker Haven & Café",
        "tier": "budget",
        "planRequired": "Basic",
        "estimatedPricePerNight": 1150,
        "location": "Old Market Street",
        "facilities": ["Wi-Fi", "Lockers", "Shared Lounge"],
        "image": "https://images.unsplash.com/photo-1520250497591-112f2f40a3f4?w=600&q=80",
        "bookingUrl": "https://www.openstreetmap.org/",
        "priceType": "estimated",
        "provider": "Sample Estimate",
        "availabilityStatus": "Estimated (Not Live)",
        "isSampleEstimate": True,
    },
    {
        "id": "hotel_std_3",
        "name": "Heritage Courtyard Inn",
        "tier": "standard",
        "planRequired": "Basic",
        "estimatedPricePerNight": 2500,
        "location": "Cultural District",
        "facilities": ["AC", "Wi-Fi", "Breakfast", "Airport Shuttle"],
        "image": "https://images.unsplash.com/photo-1571896349842-33c89424de2d?w=600&q=80",
        "bookingUrl": "https://www.openstreetmap.org/",
        "priceType": "estimated",
        "provider": "Sample Estimate",
        "availabilityStatus": "Estimated (Not Live)",
        "isSampleEstimate": True,
    },
]

SAMPLE_TRANSPORT = [
    {
        "id": "trans_bus_1",
        "mode": "Bus",
        "provider": "Express AC Sleeper (Sample)",
        "estimatedFarePerPerson": 850,
        "duration": "9h 30m (Est.)",
        "bookingUrl": "https://www.openstreetmap.org/",
        "priceType": "estimated",
        "availabilityStatus": "Estimated (Not Live)",
        "isSampleEstimate": True,
    },
    {
        "id": "trans_train_1",
        "mode": "Train",
        "provider": "Intercity Express 3AC (Sample)",
        "estimatedFarePerPerson": 1250,
        "duration": "7h 45m (Est.)",
        "bookingUrl": "https://www.openstreetmap.org/",
        "priceType": "estimated",
        "availabilityStatus": "Estimated (Not Live)",
        "isSampleEstimate": True,
    },
    {
        "id": "trans_flight_1",
        "mode": "Flight",
        "provider": "Domestic Economy Saver (Sample)",
        "estimatedFarePerPerson": 3800,
        "duration": "1h 30m (Est.)",
        "bookingUrl": "https://www.openstreetmap.org/",
        "priceType": "estimated",
        "availabilityStatus": "Estimated (Not Live)",
        "isSampleEstimate": True,
    },
]

SAMPLE_RESTAURANTS = [
    {
        "id": "rest_1",
        "name": "Spice Route Kitchen",
        "cuisine": "Local & Regional",
        "planRequired": "Basic",
        "estimatedMealCost": 450,
        "location": "Old Town Square",
        "image": "https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?w=600&q=80",
        "mapUrl": "https://www.openstreetmap.org/",
        "priceType": "estimated",
        "provider": "Estimated Dining",
        "isSampleEstimate": True,
    },
    {
        "id": "rest_2",
        "name": "Green Leaf Vegetarian Bistro",
        "cuisine": "Vegetarian",
        "planRequired": "Basic",
        "estimatedMealCost": 350,
        "location": "Market Lane",
        "image": "https://images.unsplash.com/photo-1555396273-367ea4eb4db5?w=600&q=80",
        "mapUrl": "https://www.openstreetmap.org/",
        "priceType": "estimated",
        "provider": "Estimated Dining",
        "isSampleEstimate": True,
    },
    {
        "id": "rest_3",
        "name": "Harborfront Grill & Seafood",
        "cuisine": "Coastal & Grill",
        "planRequired": "Basic",
        "estimatedMealCost": 750,
        "location": "Pier Promenade",
        "image": "https://images.unsplash.com/photo-1552566626-52f8b828add9?w=600&q=80",
        "mapUrl": "https://www.openstreetmap.org/",
        "priceType": "estimated",
        "provider": "Estimated Dining",
        "isSampleEstimate": True,
    },
    {
        "id": "rest_4",
        "name": "Saffron Atelier Fine Dining",
        "cuisine": "Chef Tasting / Fine Dining",
        "planRequired": "Pro",
        "estimatedMealCost": 1800,
        "location": "Heritage Quarter",
        "image": "https://images.unsplash.com/photo-1414235077428-338989a2e8c0?w=600&q=80",
        "mapUrl": "https://www.openstreetmap.org/",
        "priceType": "estimated",
        "provider": "Estimated Dining",
        "isSampleEstimate": True,
    },
    {
        "id": "rest_5",
        "name": "Sunset Courtyard Café",
        "cuisine": "Café & Bakery",
        "planRequired": "Basic",
        "estimatedMealCost": 400,
        "location": "Arts Avenue",
        "image": "https://images.unsplash.com/photo-1554118811-1e0d58224f24?w=600&q=80",
        "mapUrl": "https://www.openstreetmap.org/",
        "priceType": "estimated",
        "provider": "Estimated Dining",
        "isSampleEstimate": True,
    },
    {
        "id": "rest_6",
        "name": "Riverside Dhaba & Grill",
        "cuisine": "North Indian & Tandoor",
        "planRequired": "Basic",
        "estimatedMealCost": 520,
        "location": "Riverside Road",
        "image": "https://images.unsplash.com/photo-1504674900247-0877df9cc836?w=600&q=80",
        "mapUrl": "https://www.openstreetmap.org/",
        "priceType": "estimated",
        "provider": "Estimated Dining",
        "isSampleEstimate": True,
    },
]

SAMPLE_ACTIVITIES = [
    {
        "id": "act_1",
        "name": "Sunset Beach & Promenade Walk",
        "category": "Beaches",
        "estimatedCost": 200,
        "priceType": "estimated",
        "provider": "Sample Estimate",
        "availabilityStatus": "Estimated (Not Live)",
        "isSampleEstimate": True,
    },
    {
        "id": "act_2",
        "name": "Historic Fort & Heritage Museum",
        "category": "Historical places",
        "estimatedCost": 350,
        "priceType": "estimated",
        "provider": "Sample Estimate",
        "availabilityStatus": "Estimated (Not Live)",
        "isSampleEstimate": True,
    },
    {
        "id": "act_3",
        "name": "Water Sports & Kayaking Session",
        "category": "Water sports",
        "estimatedCost": 1500,
        "priceType": "estimated",
        "provider": "Sample Estimate",
        "availabilityStatus": "Estimated (Not Live)",
        "isSampleEstimate": True,
    },
    {
        "id": "act_4",
        "name": "Local Artisan & Cultural Market",
        "category": "Cultural experiences",
        "estimatedCost": 600,
        "priceType": "estimated",
        "provider": "Sample Estimate",
        "availabilityStatus": "Estimated (Not Live)",
        "isSampleEstimate": True,
    },
    {
        "id": "act_5",
        "name": "Scenic Waterfall & Nature Trail",
        "category": "Nature and waterfalls",
        "estimatedCost": 800,
        "priceType": "estimated",
        "provider": "Sample Estimate",
        "availabilityStatus": "Estimated (Not Live)",
        "isSampleEstimate": True,
    },
    {
        "id": "act_6",
        "name": "Evening River / Bay Cruise",
        "category": "Cruises",
        "estimatedCost": 950,
        "priceType": "estimated",
        "provider": "Sample Estimate",
        "availabilityStatus": "Estimated (Not Live)",
        "isSampleEstimate": True,
    },
]


def _estimate_local_transport(origin: str, destination: str, total_days: int) -> dict:
    """Estimate local transport using destination profile, route distance, and explicit fare assumptions."""
    dest_lower = (destination or "").lower()
    metro_cities = {"mumbai", "delhi", "new delhi", "bengaluru", "bangalore", "hyderabad", "chennai", "kolkata", "paris", "london", "tokyo"}
    hill_or_island = {"goa", "manali", "kerala", "shimla", "leh", "ooty", "andaman"}

    if any(c in dest_lower for c in metro_cities):
        estimated_daily_km = 22.0
        rate_per_km = 22.0
        city_profile = "Metro / Tier-1 city"
    elif any(c in dest_lower for c in hill_or_island):
        estimated_daily_km = 25.0
        rate_per_km = 16.0
        city_profile = "Leisure / coastal / hill destination"
    else:
        estimated_daily_km = 15.0
        rate_per_km = 15.0
        city_profile = "Standard city / regional destination"

    local_cost = round_money(total_days * estimated_daily_km * rate_per_km)
    assumptions = (
        f"{city_profile}: assumes ~{int(estimated_daily_km)} km/day local commute "
        f"at ₹{int(rate_per_km)}/km in {destination}."
    )

    intercity_km = None
    try:
        o_geo = places_service.geocode_destination(origin)
        d_geo = places_service.geocode_destination(destination)
        intercity_km = places_service.haversine_km(
            o_geo["lat"], o_geo["lon"], d_geo["lat"], d_geo["lon"]
        )
    except Exception:
        intercity_km = None

    return {
        "estimatedLocalCost": local_cost,
        "estimatedDailyKm": estimated_daily_km,
        "ratePerKmInr": rate_per_km,
        "intercityDistanceKm": intercity_km,
        "assumptions": assumptions,
        "priceType": "estimated",
    }


def generate_smart_plan(request_data: dict, user_plan: str = "Basic") -> dict:
    """Generate Smart Travel Planner budget & recommendations using live Amadeus APIs when configured."""
    trip_type = request_data.get("tripType") or ("round_trip" if request_data.get("endDate") else "one_way")
    effective_end = None if trip_type == "one_way" else request_data.get("endDate")
    total_days, _ = compute_trip_days(request_data["startDate"], effective_end)
    nights = max(1, total_days - 1) if trip_type == "round_trip" else 1
    travelers = int(request_data["travelers"])
    total_budget = float(request_data["totalBudget"])
    currency = (request_data.get("currency") or "INR").upper()
    hotel_pref = request_data.get("hotelPreference", "standard")
    travel_type = request_data.get("travelType", "leisure")
    include_flights = bool(request_data.get("includeFlights", False))
    destination = request_data["destination"]
    origin = request_data["origin"]

    allocation_info = allocate_budget_by_categories(
        total_budget=total_budget,
        hotel_preference=hotel_pref,
        travel_type=travel_type,
        trip_type=trip_type,
    )
    allocations = allocation_info["allocations"]

    amadeus_ready = amadeus_service.is_amadeus_configured()
    live_errors: List[str] = []
    now_iso = datetime.now(timezone.utc).isoformat()
    local_transport = _estimate_local_transport(origin, destination, total_days)
    dist_km = local_transport.get("intercityDistanceKm") or 450.0

    # 1. Hotels (Live Amadeus if configured, otherwise clearly labelled sample estimates)
    hotels: List[dict] = []
    if amadeus_ready:
        try:
            max_h = 10 if user_plan == "Pro" else 5
            live_hotels = amadeus_service.search_hotels(
                destination=destination,
                check_in_date=request_data["startDate"],
                check_out_date=request_data["endDate"],
                adults=travelers,
                target_currency=currency,
                max_hotels=max_h,
            )
            for lh in live_hotels:
                cost = lh.get("convertedAmount")
                if cost is None and lh.get("originalCurrency") == currency:
                    cost = lh.get("originalAmount")
                hotels.append(
                    {
                        **lh,
                        "tier": "live",
                        "nights": nights,
                        "facilities": [],
                        "estimatedTotalCost": round_money(cost) if cost is not None else 0.0,
                        "withinHotelBudget": (
                            cost is not None and cost <= allocations["Accommodation"]
                        ),
                        "lockedForBasic": False,
                        "isSampleEstimate": False,
                    }
                )
        except Exception as exc:
            live_errors.append(f"Hotels: {exc}")

    if not hotels:
        for h in SAMPLE_HOTELS:
            locked = h["planRequired"] == "Pro" and user_plan != "Pro"
            est_total = round_money(h["estimatedPricePerNight"] * nights)
            hotels.append(
                {
                    **h,
                    "name": f"{h['name']} ({destination})",
                    "location": f"{h['location']}, {destination}",
                    "nights": nights,
                    "estimatedTotalCost": est_total,
                    "originalAmount": est_total,
                    "originalCurrency": currency,
                    "convertedAmount": est_total,
                    "convertedCurrency": currency,
                    "lastChecked": now_iso,
                    "withinHotelBudget": est_total <= allocations["Accommodation"],
                    "lockedForBasic": locked,
                }
            )
        # Prioritize hotels matching the selected hotelPreference tier
        hotels.sort(key=lambda item: (0 if item.get("tier") == hotel_pref else 1, item.get("estimatedTotalCost", 0)))

    # 2. Outbound & Return Transport / Flights
    transport: List[dict] = []
    return_transport: List[dict] = []
    if amadeus_ready and include_flights:
        try:
            max_f = 5 if user_plan == "Pro" else 3
            live_flights = amadeus_service.search_flights(
                origin=origin,
                destination=destination,
                departure_date=request_data["startDate"],
                return_date=effective_end,
                adults=travelers,
                target_currency=currency,
                max_results=max_f,
            )
            for lf in live_flights:
                cost = lf.get("convertedAmount")
                if cost is None and lf.get("originalCurrency") == currency:
                    cost = lf.get("originalAmount")
                transport.append(
                    {
                        **lf,
                        "direction": "outbound",
                        "travelers": travelers,
                        "estimatedTotalCost": round_money(cost) if cost is not None else 0.0,
                        "withinTransportBudget": (
                            cost is not None and cost <= allocations["Transportation"]
                        ),
                        "isSampleEstimate": False,
                    }
                )
        except Exception as exc:
            live_errors.append(f"Flights: {exc}")

    for t in SAMPLE_TRANSPORT:
        if include_flights and t["mode"] == "Flight" and any(x.get("mode") == "Flight" and not x.get("isSampleEstimate") for x in transport):
            continue
        if t["mode"] == "Bus":
            per_person = max(450.0, round_money(dist_km * 1.9))
            est_dur = f"{max(2, int(dist_km / 48))}h {int((dist_km % 48) * 1.2)}m (Est.)"
        elif t["mode"] == "Train":
            per_person = max(600.0, round_money(dist_km * 1.5))
            est_dur = f"{max(2, int(dist_km / 62))}h {int((dist_km % 62) * 0.9)}m (Est.)"
        else:
            per_person = max(2800.0, round_money(1800.0 + dist_km * 4.2))
            est_dur = f"{max(1, int(dist_km / 650))}h {min(55, max(15, int((dist_km % 650) / 11)))}m (Est.)"

        est_total = round_money(per_person * travelers)
        transport.append(
            {
                **t,
                "direction": "outbound",
                "route": f"{origin} → {destination} ({round_money(dist_km)} km)",
                "duration": est_dur,
                "travelers": travelers,
                "estimatedTotalCost": est_total,
                "originalAmount": est_total,
                "originalCurrency": currency,
                "convertedAmount": est_total,
                "convertedCurrency": currency,
                "lastChecked": now_iso,
                "withinTransportBudget": est_total <= allocations["Transportation"],
            }
        )
        if trip_type == "round_trip":
            return_transport.append(
                {
                    **t,
                    "id": f"return_{t['id']}",
                    "direction": "return",
                    "route": f"{destination} → {origin} ({round_money(dist_km)} km)",
                    "duration": est_dur,
                    "travelers": travelers,
                    "estimatedTotalCost": est_total,
                    "originalAmount": est_total,
                    "originalCurrency": currency,
                    "convertedAmount": est_total,
                    "convertedCurrency": currency,
                    "lastChecked": now_iso,
                    "withinTransportBudget": (est_total * 2) <= allocations["Transportation"],
                }
            )

    if travel_type == "business":
        transport.sort(key=lambda item: (0 if item.get("mode") == "Flight" else 1, item.get("estimatedTotalCost", 0)))
        return_transport.sort(key=lambda item: (0 if item.get("mode") == "Flight" else 1, item.get("estimatedTotalCost", 0)))

    # 3. Restaurants (separately estimated, tailored by travelType & hotelPreference)
    restaurants = []
    for r in SAMPLE_RESTAURANTS:
        locked = r["planRequired"] == "Pro" and user_plan != "Pro"
        tier_mult = 1.25 if (hotel_pref == "premium" or travel_type == "business") else (0.85 if hotel_pref == "budget" else 1.0)
        meal_total = round_money(r["estimatedMealCost"] * tier_mult * travelers)
        restaurants.append(
            {
                **r,
                "location": f"{r['location']}, {destination}",
                "estimatedGroupMealCost": meal_total,
                "originalAmount": meal_total,
                "originalCurrency": currency,
                "convertedAmount": meal_total,
                "convertedCurrency": currency,
                "lastChecked": now_iso,
                "lockedForBasic": locked,
            }
        )
    if travel_type == "family":
        restaurants.sort(key=lambda r: (0 if "Vegetarian" in r["cuisine"] or "Local" in r["cuisine"] else 1, r["estimatedGroupMealCost"]))

    # 4. Activities (Live Amadeus if configured, otherwise clearly labelled sample estimates)
    activities: List[dict] = []
    if amadeus_ready:
        try:
            max_a = 8 if user_plan == "Pro" else 4
            live_acts = amadeus_service.search_activities(
                destination=destination,
                radius_km=10,
                target_currency=currency,
                max_results=max_a,
            )
            for la in live_acts:
                cost = la.get("convertedAmount")
                if cost is None and la.get("originalCurrency") == currency:
                    cost = la.get("originalAmount")
                group_cost = round_money(cost * travelers) if cost is not None else 0.0
                activities.append(
                    {
                        **la,
                        "destination": destination,
                        "estimatedGroupCost": group_cost,
                        "isSampleEstimate": False,
                    }
                )
        except Exception as exc:
            live_errors.append(f"Activities: {exc}")

    if not activities:
        for a in SAMPLE_ACTIVITIES:
            group_cost = round_money(a["estimatedCost"] * travelers)
            activities.append(
                {
                    **a,
                    "name": f"{a['name']} — {destination}",
                    "destination": destination,
                    "estimatedGroupCost": group_cost,
                    "originalAmount": group_cost,
                    "originalCurrency": currency,
                    "convertedAmount": group_cost,
                    "convertedCurrency": currency,
                    "lastChecked": now_iso,
                    "isSampleEstimate": True,
                }
            )
        if travel_type == "adventure":
            activities.sort(key=lambda a: 0 if "Adventure" in a["category"] else 1)
        elif travel_type == "family":
            activities.sort(key=lambda a: 0 if a["category"] in {"Historical places", "Beaches", "Shopping locations"} else 1)

    # 5. Pick affordable defaults and detect budget insufficiency
    unlocked_available_hotels = [
        h for h in hotels
        if not h.get("lockedForBasic") and h.get("priceType") != "unavailable"
    ]
    affordable_hotels = [h for h in unlocked_available_hotels if h.get("withinHotelBudget")]
    default_hotel = (
        affordable_hotels[0]
        if affordable_hotels
        else (unlocked_available_hotels[0] if unlocked_available_hotels else None)
    )
    default_transport = next(
        (t for t in transport if t.get("withinTransportBudget")),
        transport[0] if transport else None,
    )
    default_return_transport = (
        next(
            (t for t in return_transport if t.get("withinTransportBudget")),
            return_transport[0] if return_transport else None,
        )
        if trip_type == "round_trip"
        else None
    )

    budget_warnings: List[str] = []
    if default_hotel and not default_hotel.get("withinHotelBudget"):
        budget_warnings.append(
            f"Lowest available hotel ({default_hotel['name']}: {currency} {default_hotel['estimatedTotalCost']}) "
            f"exceeds Accommodation allocation ({currency} {allocations['Accommodation']})."
        )
    combined_transport_cost = round_money(
        (default_transport["estimatedTotalCost"] if default_transport else 0)
        + (default_return_transport["estimatedTotalCost"] if default_return_transport else 0)
    )
    if default_transport and combined_transport_cost > allocations["Transportation"]:
        budget_warnings.append(
            f"Selected transport ({currency} {combined_transport_cost}) "
            f"exceeds Transportation allocation ({currency} {allocations['Transportation']})."
        )

    if not amadeus_ready:
        live_status = "unconfigured"
        disclaimer = (
            "Amadeus live pricing credentials are not configured in backend/.env. "
            "Showing clearly labelled sample estimates."
        )
    elif live_errors:
        live_status = "partial_fallback"
        disclaimer = (
            "Some live Amadeus calls failed (" + "; ".join(live_errors) + "). "
            "Unavailable categories show clearly labelled sample estimates."
        )
    else:
        live_status = "live"
        disclaimer = (
            "Live hotel, flight, and activity prices retrieved from Amadeus Self-Service APIs. "
            "Restaurant and local transport figures remain clearly labelled estimates."
        )

    return {
        "disclaimer": disclaimer,
        "liveProviderStatus": live_status,
        "liveProviderErrors": live_errors,
        "userPlan": user_plan,
        "tripSummary": {
            "tripType": trip_type,
            "origin": origin,
            "destination": destination,
            "startDate": request_data["startDate"],
            "endDate": effective_end,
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
        "localTransportEstimate": local_transport,
        "recommendations": {
            "hotels": hotels,
            "transport": transport,
            "outboundTransport": transport,
            "returnTransport": return_transport,
            "restaurants": restaurants,
            "activities": activities,
        },
        "defaultSelection": {
            "hotel": default_hotel,
            "transport": default_transport,
            "outboundTransport": default_transport,
            "returnTransport": default_return_transport,
            "restaurants": [r for r in restaurants if not r.get("lockedForBasic")][:2],
            "activities": [a for a in activities if a.get("priceType") != "unavailable"][:2],
        },
    }


def recalculate_plan_budget(
    total_budget: float,
    selected_hotel_cost: float,
    selected_transport_cost: float | None = None,
    selected_restaurants_cost: float = 0.0,
    selected_activities_cost: float = 0.0,
    custom_expenses_cost: float = 0.0,
    category_allocations: Dict[str, float] | None = None,
    selected_outbound_transport_cost: float = 0.0,
    selected_return_transport_cost: float = 0.0,
    trip_type: str = "round_trip",
) -> dict:
    """Recalculate remaining budget and category warnings for One-Way or Round Trip plans."""
    effective_return = 0.0 if trip_type == "one_way" else float(selected_return_transport_cost or 0.0)
    if selected_outbound_transport_cost > 0 or effective_return > 0:
        transport_total = round_money(float(selected_outbound_transport_cost or 0.0) + effective_return)
    else:
        transport_total = round_money(float(selected_transport_cost or 0.0))

    total_selected = round_money(
        selected_hotel_cost
        + transport_total
        + selected_restaurants_cost
        + selected_activities_cost
        + custom_expenses_cost
    )
    remaining = calculate_remaining_budget(total_budget, total_selected)
    warnings: List[str] = []

    if remaining < 0:
        warnings.append(
            f"Selected plan ({total_selected}) exceeds total budget ({round_money(total_budget)}) by {abs(remaining)}."
        )

    if category_allocations:
        if selected_hotel_cost > category_allocations.get("Accommodation", float("inf")):
            warnings.append("Selected hotel exceeds Accommodation category allocation.")
        if transport_total > category_allocations.get("Transportation", float("inf")):
            warnings.append("Selected transport exceeds Transportation category allocation.")
        if selected_restaurants_cost > category_allocations.get("Food", float("inf")):
            warnings.append("Selected restaurants exceed Food category allocation.")
        if selected_activities_cost > category_allocations.get("Activities", float("inf")):
            warnings.append("Selected activities exceed Activities category allocation.")

    return {
        "tripType": trip_type,
        "totalBudget": round_money(total_budget),
        "transportTotal": transport_total,
        "totalSelectedCost": total_selected,
        "remainingBudget": remaining,
        "warnings": warnings,
    }

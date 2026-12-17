"""Travel recommendation orchestration combining Google Gemini AI, OSRM routes, and budget rules."""

from datetime import datetime, timezone
from typing import Dict, List
from urllib.parse import quote_plus

from app.services import gemini_service, recommendation_service
from app.utils.calculations import round_money
from app.utils.validators import compute_trip_days


PRICE_NOTE = (
    "Prices are estimates and may change. Confirm with the hotel, restaurant or "
    "booking provider before making a reservation."
)


def build_google_maps_search_url(name: str, location: str) -> str:
    """Build a dynamic URL-encoded Google Maps search URL for a place."""
    query = f"{name}, {location}".strip(", ")
    return f"https://www.google.com/maps/search/?api=1&query={quote_plus(query)}"


def build_transport_search_links(
    origin: str,
    destination: str,
    start_date: str,
    end_date: str,
    travelers: int,
) -> Dict[str, str]:
    """Build external search/booking links for Flights, Trains (IRCTC), and Buses (redBus)."""
    flights_q = quote_plus(f"Flights to {destination} from {origin} on {start_date}")
    flights_url = f"https://www.google.com/travel/flights?q={flights_q}"

    origin_slug = quote_plus(origin.strip().lower().replace(" ", "-"))
    dest_slug = quote_plus(destination.strip().lower().replace(" ", "-"))
    buses_url = f"https://www.redbus.in/bus-tickets/{origin_slug}-to-{dest_slug}?onward={start_date}"

    trains_url = "https://www.irctc.co.in/nget/train-search"
    return {
        "Flight": flights_url,
        "Train": trains_url,
        "Bus": buses_url,
    }


def _enrich_fallback_plan(fallback_plan: dict, request_data: dict) -> dict:
    """Attach Google Maps URLs and external Flight/Train/Bus search links to fallback results."""
    trip_type = request_data.get("tripType") or ("round_trip" if request_data.get("endDate") else "one_way")
    origin = request_data["origin"]
    destination = request_data["destination"]
    start_date = request_data["startDate"]
    end_date = None if trip_type == "one_way" else request_data.get("endDate")
    travelers = int(request_data["travelers"])
    links = build_transport_search_links(origin, destination, start_date, end_date or start_date, travelers)
    return_links = (
        build_transport_search_links(destination, origin, end_date, end_date, travelers)
        if trip_type == "round_trip" and end_date
        else None
    )

    recs = fallback_plan.get("recommendations") or {}
    for h in recs.get("hotels") or []:
        h["googleMapsUrl"] = build_google_maps_search_url(h["name"], h.get("location") or destination)
        h["priceStatus"] = "AI ESTIMATE"
        h["approxPricePerNight"] = h.get("estimatedPricePerNight")
    for r in recs.get("restaurants") or []:
        r["googleMapsUrl"] = build_google_maps_search_url(r["name"], r.get("location") or destination)
        r["priceStatus"] = "AI ESTIMATE"
        r["approxCostPerPerson"] = r.get("estimatedMealCost")
    for a in recs.get("activities") or []:
        a["googleMapsUrl"] = build_google_maps_search_url(a["name"], a.get("location") or destination)
        a["priceStatus"] = "AI ESTIMATE"
        a["approxCostPerPerson"] = a.get("estimatedCost")
    for t in recs.get("outboundTransport") or recs.get("transport") or []:
        mode = t.get("mode", "Bus")
        t["bookingUrl"] = links.get(mode, links["Bus"])
        t["searchButtonLabel"] = (
            "Search Flights" if "flight" in mode.lower()
            else ("Search Trains" if "train" in mode.lower() else "Search Buses")
        )
        t["priceStatus"] = "AI ESTIMATE"
    for t in recs.get("returnTransport") or []:
        mode = t.get("mode", "Bus")
        r_links = return_links or links
        t["bookingUrl"] = r_links.get(mode, r_links["Bus"])
        t["searchButtonLabel"] = (
            "Search Flights" if "flight" in mode.lower()
            else ("Search Trains" if "train" in mode.lower() else "Search Buses")
        )
        t["priceStatus"] = "AI ESTIMATE"

    fallback_plan["transportSearchLinks"] = links
    fallback_plan["returnTransportSearchLinks"] = return_links
    return fallback_plan


def _build_directional_transport(
    raw_options: list,
    from_city: str,
    to_city: str,
    links: dict,
    travelers: int,
    dist_km: float,
    direction: str,
    now_iso: str,
) -> list:
    """Normalize Gemini directional transport options and ensure Flight/Train/Bus search options exist."""
    items = []
    seen_modes = set()
    for i, t in enumerate(raw_options or []):
        mode = t["mode"]
        mode_lower = mode.lower()
        if "flight" in mode_lower:
            ext_url = links["Flight"]
            btn_label = "Search Flights"
            seen_modes.add("flight")
        elif "train" in mode_lower:
            ext_url = links["Train"]
            btn_label = "Search Trains"
            seen_modes.add("train")
        else:
            ext_url = links["Bus"]
            btn_label = "Search Buses"
            seen_modes.add("bus")

        items.append(
            {
                "id": f"gem_{direction}_trans_{i}",
                "direction": direction,
                "mode": mode,
                "provider": "Google Gemini AI Estimate",
                "route": f"{from_city} → {to_city}"
                + (f" ({t['distanceInfo']})" if t.get("distanceInfo") else ""),
                "duration": t.get("durationInfo") or "Estimated",
                "travelers": travelers,
                "estimatedTotalCost": round_money(t.get("estimatedCost") or 0),
                "description": t.get("description", ""),
                "bookingUrl": ext_url,
                "searchButtonLabel": btn_label,
                "priceStatus": t.get("priceStatus", "AI ESTIMATE"),
                "priceType": "estimated",
                "lastChecked": now_iso,
            }
        )

    for missing_mode, est_cost, ext_url, btn_label in [
        ("Flight", round_money(max(2800.0, 1800.0 + dist_km * 4.2) * travelers), links["Flight"], "Search Flights"),
        ("Train", round_money(max(600.0, dist_km * 1.5) * travelers), links["Train"], "Search Trains"),
        ("Bus", round_money(max(450.0, dist_km * 1.9) * travelers), links["Bus"], "Search Buses"),
    ]:
        if missing_mode.lower() not in seen_modes:
            items.append(
                {
                    "id": f"gem_{direction}_trans_ext_{missing_mode.lower()}",
                    "direction": direction,
                    "mode": missing_mode,
                    "provider": "Route Estimate + External Search",
                    "route": f"{from_city} → {to_city} ({round_money(dist_km)} km)",
                    "duration": "Check provider schedule",
                    "travelers": travelers,
                    "estimatedTotalCost": est_cost,
                    "description": f"General {missing_mode.lower()} route estimate. Check live schedules externally.",
                    "bookingUrl": ext_url,
                    "searchButtonLabel": btn_label,
                    "priceStatus": "AI ESTIMATE",
                    "priceType": "estimated",
                    "lastChecked": now_iso,
                }
            )
    return items


async def generate_ai_smart_plan(request_data: dict, user_plan: str = "Basic") -> dict:
    """Generate Smart Travel Plan powered by Google Gemini API with OSRM route info & safe fallback."""
    trip_type = request_data.get("tripType") or ("round_trip" if request_data.get("endDate") else "one_way")
    effective_end = None if trip_type == "one_way" else request_data.get("endDate")
    total_days, _ = compute_trip_days(request_data["startDate"], effective_end)
    nights = max(1, total_days - 1) if trip_type == "round_trip" else 1
    currency = (request_data.get("currency") or "INR").upper()
    total_budget = float(request_data["totalBudget"])
    travelers = int(request_data["travelers"])
    bypass_cache = bool(request_data.get("refreshLivePrices", False))
    destination = request_data["destination"]
    origin = request_data["origin"]

    local_transport = recommendation_service._estimate_local_transport(
        origin, destination, total_days
    )
    transport_links = build_transport_search_links(
        origin, destination, request_data["startDate"], effective_end or request_data["startDate"], travelers
    )
    return_transport_links = (
        build_transport_search_links(
            destination, origin, effective_end, effective_end, travelers
        )
        if trip_type == "round_trip" and effective_end
        else None
    )

    if gemini_service.is_gemini_configured():
        try:
            gem = await gemini_service.generate_gemini_travel_plan(
                request_data=request_data,
                user_plan=user_plan,
                total_days=total_days,
                nights=nights,
                bypass_cache=bypass_cache,
            )
            gdata = gem["data"]
            bb = gdata["budgetBreakdown"]
            allocations = {
                "Accommodation": round_money(bb["Accommodation"]),
                "Transportation": round_money(bb["Transportation"]),
                "Food": round_money(bb["Food"]),
                "Activities": round_money(bb["Activities"]),
                "Shopping": round_money(bb["Shopping"]),
                "Local transport": round_money(bb["LocalTransport"]),
                "Emergency reserve": round_money(bb["EmergencyReserve"]),
            }
            planned_total = round_money(sum(allocations.values()))
            remaining = round_money(total_budget - planned_total)

            budget_warnings: List[str] = []
            if remaining < 0:
                budget_warnings.append(
                    f"AI-estimated budget breakdown ({currency} {planned_total}) exceeds your total budget "
                    f"({currency} {round_money(total_budget)}) by {currency} {abs(remaining)}."
                )

            now_iso = datetime.now(timezone.utc).isoformat()
            hotels = [
                {
                    "id": f"gem_hotel_{i}",
                    "name": h["name"],
                    "location": h["location"],
                    "tier": h["category"],
                    "nights": nights,
                    "facilities": h.get("facilities") or [],
                    "whyRecommended": h.get("whyRecommended", ""),
                    "estimatedTotalCost": round_money(h.get("totalEstimatedCost") or 0),
                    "approxPricePerNight": h.get("approxPricePerNight"),
                    "bookingUrl": h.get("websiteUrl"),
                    "googleMapsUrl": build_google_maps_search_url(h["name"], h.get("location") or destination),
                    "priceStatus": h.get("priceStatus", "AI ESTIMATE"),
                    "priceType": "live" if h.get("priceStatus") == "VERIFIED SOURCE" else "estimated",
                    "provider": "Google Gemini AI",
                    "availabilityStatus": h.get("priceStatus", "AI ESTIMATE"),
                    "lastChecked": now_iso,
                    "lockedForBasic": False,
                }
                for i, h in enumerate(gdata.get("hotels") or [])
            ]

            restaurants = [
                {
                    "id": f"gem_rest_{i}",
                    "name": r["name"],
                    "cuisine": r["cuisine"],
                    "location": r["location"],
                    "estimatedGroupMealCost": round_money(r.get("estimatedTotalCost") or 0),
                    "approxCostPerPerson": r.get("approxCostPerPerson"),
                    "recommendedDishes": r.get("recommendedDishes") or [],
                    "whyRecommended": r.get("whyRecommended", ""),
                    "mapUrl": r.get("websiteUrl"),
                    "googleMapsUrl": build_google_maps_search_url(r["name"], r.get("location") or destination),
                    "priceStatus": r.get("priceStatus", "AI ESTIMATE"),
                    "priceType": "live" if r.get("priceStatus") == "VERIFIED SOURCE" else "estimated",
                    "provider": "Google Gemini AI",
                    "lastChecked": now_iso,
                    "lockedForBasic": False,
                }
                for i, r in enumerate(gdata.get("restaurants") or [])
            ]

            activities = [
                {
                    "id": f"gem_act_{i}",
                    "name": a["name"],
                    "category": a.get("suitability") or "Activity",
                    "description": a.get("description", ""),
                    "duration": a.get("duration", ""),
                    "location": a.get("location") or destination,
                    "approxCostPerPerson": a.get("approxCostPerPerson"),
                    "estimatedGroupCost": round_money((a.get("approxCostPerPerson") or 0) * travelers),
                    "googleMapsUrl": build_google_maps_search_url(a["name"], a.get("location") or destination),
                    "priceStatus": a.get("priceStatus", "AI ESTIMATE"),
                    "priceType": "live" if a.get("priceStatus") == "VERIFIED SOURCE" else "estimated",
                    "provider": "Google Gemini AI",
                    "lastChecked": now_iso,
                }
                for i, a in enumerate(gdata.get("activities") or [])
            ]

            dist_km = local_transport.get("intercityDistanceKm") or 450.0
            transport = _build_directional_transport(
                raw_options=gdata.get("transportOptions") or [],
                from_city=origin,
                to_city=destination,
                links=transport_links,
                travelers=travelers,
                dist_km=dist_km,
                direction="outbound",
                now_iso=now_iso,
            )
            return_transport = (
                _build_directional_transport(
                    raw_options=gdata.get("returnTransportOptions") or [],
                    from_city=destination,
                    to_city=origin,
                    links=return_transport_links or transport_links,
                    travelers=travelers,
                    dist_km=dist_km,
                    direction="return",
                    now_iso=now_iso,
                )
                if trip_type == "round_trip"
                else []
            )

            attractions = [
                {
                    **att,
                    "googleMapsUrl": build_google_maps_search_url(
                        att.get("name", destination), att.get("location") or destination
                    ),
                }
                for att in (gdata.get("attractions") or [])
            ]

            return {
                "geminiStatus": "LIVE_GEMINI",
                "geminiModel": gem["model"],
                "googleSearchGrounded": gem["googleSearchGrounded"],
                "googleMapsGrounded": gem["googleMapsGrounded"],
                "groundingSources": gem["groundingSources"],
                "transportSearchLinks": transport_links,
                "returnTransportSearchLinks": return_transport_links,
                "priceNote": PRICE_NOTE,
                "disclaimer": (
                    f"Generated by Google Gemini ({gem['model']}). "
                    + ("Google Search grounding enabled. " if gem["googleSearchGrounded"] else "")
                    + ("Google Maps grounding enabled. " if gem["googleMapsGrounded"] else "")
                    + PRICE_NOTE
                ),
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
                "plannedTotal": planned_total,
                "remainingBudget": remaining,
                "budgetWarnings": budget_warnings,
                "localTransportEstimate": local_transport,
                "attractions": attractions,
                "itinerary": gdata.get("itinerary") or [],
                "optimizationTips": gdata.get("optimizationTips") or [],
                "alternativeItineraryNote": gdata.get("alternativeItineraryNote"),
                "recommendations": {
                    "hotels": hotels,
                    "transport": transport,
                    "outboundTransport": transport,
                    "returnTransport": return_transport,
                    "restaurants": restaurants,
                    "activities": activities,
                },
                "defaultSelection": {
                    "hotel": hotels[0] if hotels else None,
                    "transport": transport[0] if transport else None,
                    "outboundTransport": transport[0] if transport else None,
                    "returnTransport": return_transport[0] if return_transport else None,
                    "restaurants": [r for r in restaurants if not r.get("lockedForBasic")][:2],
                    "activities": [a for a in activities if a.get("priceType") != "unavailable"][:2],
                },
            }
        except Exception as exc:
            fallback_reason = str(exc)
            gemini_status = "ERROR_FALLBACK"
    else:
        fallback_reason = "GEMINI_API_KEY is not configured in backend/.env."
        gemini_status = "UNCONFIGURED"

    fallback_plan = recommendation_service.generate_smart_plan(request_data, user_plan=user_plan)
    fallback_plan = _enrich_fallback_plan(fallback_plan, request_data)
    fallback_plan.update(
        {
            "geminiStatus": gemini_status,
            "geminiError": fallback_reason,
            "geminiModel": gemini_service.get_gemini_model(),
            "googleSearchGrounded": False,
            "googleMapsGrounded": False,
            "groundingSources": [],
            "priceNote": PRICE_NOTE,
            "attractions": [],
            "itinerary": [],
            "optimizationTips": [],
            "disclaimer": f"{fallback_reason} Showing clearly labelled fallback estimates. {PRICE_NOTE}",
        }
    )
    return fallback_plan

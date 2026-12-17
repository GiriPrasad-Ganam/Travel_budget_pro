"""Trip CRUD service backed by Cloud Firestore supporting One-Way and Round Trips."""

from datetime import datetime, timezone
from typing import List, Optional

from app.schemas.trip_schema import TripCreate, TripUpdate
from app.utils.calculations import allocate_budget_by_categories, round_money
from app.utils.validators import compute_trip_status, validate_trip_dates


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_trip_doc(doc_id: str, data: dict) -> dict:
    """Ensure consistent tripType / departure_date / return_date fields for legacy & new trips."""
    out = dict(data or {})
    out["id"] = doc_id
    trip_type = out.get("tripType") or out.get("trip_type")
    if trip_type not in {"one_way", "round_trip"}:
        trip_type = "round_trip" if out.get("endDate") or out.get("return_date") else "one_way"

    start_date = out.get("startDate") or out.get("departure_date") or ""
    end_date = None if trip_type == "one_way" else (out.get("endDate") or out.get("return_date"))

    out["tripType"] = trip_type
    out["trip_type"] = trip_type
    out["startDate"] = start_date
    out["endDate"] = end_date
    out["departure_date"] = start_date
    out["return_date"] = end_date
    out.setdefault("originLat", None)
    out.setdefault("originLon", None)
    out.setdefault("originDetails", None)
    out.setdefault("destinationLat", None)
    out.setdefault("destinationLon", None)
    out.setdefault("destinationDetails", None)
    return out


def create_trip(db, user_id: str, payload: TripCreate) -> dict:
    """Create a new trip document in Firestore for the authenticated user."""
    trip_type = payload.tripType or "round_trip"
    effective_end = None if trip_type == "one_way" else payload.endDate
    validate_trip_dates(trip_type, payload.startDate, effective_end)

    status_val = payload.status or compute_trip_status(payload.startDate, effective_end)
    allocations = payload.categoryAllocations
    if not allocations:
        allocations = allocate_budget_by_categories(
            payload.totalBudget, trip_type=trip_type
        )["allocations"]

    origin_details = payload.originDetails.model_dump() if payload.originDetails else None
    dest_details = payload.destinationDetails.model_dump() if payload.destinationDetails else None
    origin_lat = payload.originLat if payload.originLat is not None else (origin_details["lat"] if origin_details else None)
    origin_lon = payload.originLon if payload.originLon is not None else (origin_details["lon"] if origin_details else None)
    dest_lat = payload.destinationLat if payload.destinationLat is not None else (dest_details["lat"] if dest_details else None)
    dest_lon = payload.destinationLon if payload.destinationLon is not None else (dest_details["lon"] if dest_details else None)

    now = _now_iso()
    doc_data = {
        "userId": user_id,
        "tripType": trip_type,
        "trip_type": trip_type,
        "tripName": payload.tripName.strip(),
        "origin": payload.origin.strip(),
        "destination": payload.destination.strip(),
        "originLat": origin_lat,
        "originLon": origin_lon,
        "originDetails": origin_details,
        "destinationLat": dest_lat,
        "destinationLon": dest_lon,
        "destinationDetails": dest_details,
        "startDate": payload.startDate,
        "endDate": effective_end,
        "departure_date": payload.startDate,
        "return_date": effective_end,
        "travelers": payload.travelers,
        "totalBudget": round_money(payload.totalBudget),
        "currency": payload.currency.upper(),
        "description": (payload.description or "").strip(),
        "status": status_val,
        "categoryAllocations": allocations,
        "selectedPlan": payload.selectedPlan,
        "createdAt": now,
        "updatedAt": now,
    }
    _, doc_ref = db.collection("trips").add(doc_data)
    doc_data["id"] = doc_ref.id
    return doc_data


def list_trips(
    db,
    user_id: str,
    status_filter: Optional[str] = None,
    search: Optional[str] = None,
) -> List[dict]:
    """List all trips belonging to user_id, with optional status and search filters."""
    docs = db.collection("trips").where("userId", "==", user_id).stream()
    results = []
    search_lower = search.lower().strip() if search else None

    for doc in docs:
        data = _normalize_trip_doc(doc.id, doc.to_dict() or {})
        if status_filter and status_filter != "All" and data.get("status") != status_filter:
            continue
        if search_lower:
            haystack = (
                f"{data.get('tripName', '')} {data.get('destination', '')} "
                f"{data.get('origin', '')} {data.get('tripType', '')}"
            ).lower()
            if search_lower not in haystack:
                continue
        results.append(data)

    results.sort(key=lambda x: x.get("startDate", ""), reverse=True)
    return results


def get_trip(db, user_id: str, trip_id: str) -> Optional[dict]:
    """Fetch a single trip and enforce user ownership."""
    doc_ref = db.collection("trips").document(trip_id)
    snap = doc_ref.get()
    if not snap.exists:
        return None
    raw = snap.to_dict() or {}
    if raw.get("userId") != user_id:
        return None
    return _normalize_trip_doc(snap.id, raw)


def update_trip(db, user_id: str, trip_id: str, payload: TripUpdate) -> Optional[dict]:
    """Update an existing trip owned by user_id, handling One-Way <-> Round Trip transitions."""
    existing = get_trip(db, user_id, trip_id)
    if not existing:
        return None

    updates = payload.model_dump(exclude_unset=True)
    next_origin = (updates.get("origin") or existing.get("origin") or "").strip()
    next_dest = (updates.get("destination") or existing.get("destination") or "").strip()
    if next_origin and next_dest and next_origin.lower() == next_dest.lower():
        raise ValueError("Origin and destination cannot be the same location.")

    if "origin" in updates and "originDetails" not in updates and "originLat" not in updates:
        if next_origin != existing.get("origin"):
            updates["originLat"] = None
            updates["originLon"] = None
            updates["originDetails"] = None
    if "destination" in updates and "destinationDetails" not in updates and "destinationLat" not in updates:
        if next_dest != existing.get("destination"):
            updates["destinationLat"] = None
            updates["destinationLon"] = None
            updates["destinationDetails"] = None

    next_type = updates.get("tripType") or existing.get("tripType") or "round_trip"
    start = updates.get("startDate", existing["startDate"])

    if next_type == "one_way":
        end = None
        validate_trip_dates("one_way", start, None)
        updates["endDate"] = None
        updates["return_date"] = None
        # Remove return journey recommendation if switching Round Trip -> One-Way without deleting expenses
        current_plan = updates.get("selectedPlan") or existing.get("selectedPlan")
        if isinstance(current_plan, dict) and "returnTransport" in current_plan:
            cleaned_plan = dict(current_plan)
            cleaned_plan["returnTransport"] = None
            updates["selectedPlan"] = cleaned_plan
    else:
        end = updates["endDate"] if "endDate" in updates else existing.get("endDate")
        validate_trip_dates("round_trip", start, end)
        updates["endDate"] = end
        updates["return_date"] = end

    updates["tripType"] = next_type
    updates["trip_type"] = next_type
    updates["departure_date"] = start

    if "totalBudget" in updates and updates["totalBudget"] is not None:
        updates["totalBudget"] = round_money(updates["totalBudget"])
    if "currency" in updates and updates["currency"]:
        updates["currency"] = updates["currency"].upper()
    if "status" not in updates and (
        "startDate" in updates or "endDate" in updates or "tripType" in updates
    ):
        updates["status"] = compute_trip_status(start, end)

    updates["updatedAt"] = _now_iso()
    db.collection("trips").document(trip_id).update(updates)
    existing.update(updates)
    return _normalize_trip_doc(trip_id, existing)


def delete_trip(db, user_id: str, trip_id: str) -> bool:
    """Delete a trip and its associated expenses owned by user_id."""
    existing = get_trip(db, user_id, trip_id)
    if not existing:
        return False

    expense_docs = (
        db.collection("expenses")
        .where("userId", "==", user_id)
        .where("tripId", "==", trip_id)
        .stream()
    )
    for exp_doc in expense_docs:
        exp_doc.reference.delete()

    db.collection("trips").document(trip_id).delete()
    return True

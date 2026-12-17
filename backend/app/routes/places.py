"""Nearby Places Explorer, OSRM Routing, and Saved Trip Places routes."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import get_current_user, get_db
from app.schemas.places_schema import PlaceCategory, RouteMode, SavedPlaceCreate
from app.services import places_service

router = APIRouter(tags=["Nearby Places & Navigation"])


@router.get("/api/places/autocomplete")
def autocomplete_place(
    query: str = Query(min_length=2, max_length=120),
    limit: int = Query(default=5, ge=1, le=10),
    user: dict = Depends(get_current_user),
):
    """Return location suggestions for Origin and Destination autocomplete."""
    return places_service.autocomplete_locations(query, limit=limit)


@router.get("/api/places/geocode")
def geocode_place(
    query: str = Query(min_length=2, max_length=120),
    user: dict = Depends(get_current_user),
):
    """Geocode a destination name into coordinates."""
    try:
        return places_service.geocode_destination(query)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.get("/api/places/nearby")
def get_nearby_places(
    category: PlaceCategory = Query(default="all"),
    radius: int = Query(default=5000, ge=500, le=25000),
    lat: Optional[float] = Query(default=None, ge=-90, le=90),
    lon: Optional[float] = Query(default=None, ge=-180, le=180),
    destination: Optional[str] = Query(default=None),
    user: dict = Depends(get_current_user),
):
    """Search nearby OpenStreetMap places via Overpass API."""
    ref_name = destination or "Selected Location"
    if lat is None or lon is None:
        if not destination:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Provide either lat/lon coordinates or a destination name.",
            )
        try:
            geo = places_service.geocode_destination(destination)
            lat, lon = geo["lat"], geo["lon"]
            ref_name = geo["displayName"]
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    try:
        places = places_service.search_nearby_places(
            lat=lat,
            lon=lon,
            category=category,
            radius_m=radius,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    return {
        "reference": {"lat": lat, "lon": lon, "name": ref_name},
        "category": category,
        "radiusMeters": radius,
        "count": len(places),
        "places": places,
    }


@router.get("/api/places/route")
def get_route(
    originLat: float = Query(ge=-90, le=90),
    originLon: float = Query(ge=-180, le=180),
    destLat: float = Query(ge=-90, le=90),
    destLon: float = Query(ge=-180, le=180),
    mode: RouteMode = Query(default="driving"),
    user: dict = Depends(get_current_user),
):
    """Calculate driving or walking route using OSRM."""
    try:
        return places_service.calculate_osrm_route(
            origin_lat=originLat,
            origin_lon=originLon,
            dest_lat=destLat,
            dest_lon=destLon,
            mode=mode,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.get("/api/trips/{trip_id}/saved-places")
def list_trip_saved_places(
    trip_id: str,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """List saved places for a trip."""
    places = places_service.list_saved_places(db, user["uid"], trip_id)
    if places is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    return places


@router.post("/api/trips/{trip_id}/saved-places", status_code=status.HTTP_201_CREATED)
def add_saved_place_to_trip(
    trip_id: str,
    payload: SavedPlaceCreate,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Save a place to a trip, preventing duplicates."""
    try:
        saved = places_service.save_place_to_trip(db, user["uid"], trip_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if saved is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
    return saved


@router.delete("/api/trips/{trip_id}/saved-places/{place_id}")
def remove_saved_place_from_trip(
    trip_id: str,
    place_id: str,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Remove a saved place from a trip."""
    removed = places_service.delete_saved_place(db, user["uid"], trip_id, place_id)
    if not removed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved place not found.")
    return {"message": "Saved place removed.", "id": place_id}

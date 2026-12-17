"""Location autocomplete search endpoints backed by replaceable geocoding providers."""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import get_current_user
from app.providers.locations import get_location_provider

router = APIRouter(prefix="/api/locations", tags=["Locations"])


@router.get("/search")
def search_locations(
    q: str = Query(..., min_length=2, max_length=120, description="Partial city, airport, station, or place name"),
    limit: int = Query(default=7, ge=1, le=10),
    user: dict = Depends(get_current_user),
):
    """Search real-world locations dynamically via the configured geocoding provider."""
    provider = get_location_provider()
    try:
        results = provider.search(q, limit=limit)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return {
        "query": q.strip(),
        "provider": provider.provider_name,
        "count": len(results),
        "results": results,
    }

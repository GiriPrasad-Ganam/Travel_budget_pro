"""Pydantic schemas for Nearby Places Explorer, Routing, and Saved Trip Places."""

from typing import Literal, Optional
from pydantic import BaseModel, Field


PlaceCategory = Literal["all", "hotels", "restaurants", "transport", "attractions"]
RouteMode = Literal["driving", "walking"]


class SavedPlaceCreate(BaseModel):
    externalId: Optional[str] = Field(default=None, max_length=120)
    placeName: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=60)
    address: str = Field(default="Address not listed in OpenStreetMap", max_length=400)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    estimatedPrice: Optional[float] = Field(default=None, ge=0)
    mapUrl: Optional[str] = Field(default=None, max_length=500)

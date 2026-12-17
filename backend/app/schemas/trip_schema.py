"""Pydantic schemas for Trip CRUD operations supporting One-Way and Round Trip."""

from typing import Dict, Literal, Optional
from pydantic import BaseModel, Field, model_validator

from app.utils.validators import validate_trip_dates


TripStatus = Literal["Upcoming", "Ongoing", "Completed"]
TripJourneyType = Literal["one_way", "round_trip"]


class LocationSelection(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    city: Optional[str] = Field(default="", max_length=120)
    state: Optional[str] = Field(default="", max_length=120)
    country: Optional[str] = Field(default="", max_length=120)
    formattedAddress: Optional[str] = Field(default="", max_length=400)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    provider: Optional[str] = Field(default="photon", max_length=60)
    locationId: Optional[str] = Field(default=None, max_length=120)


def _check_distinct_locations(
    origin: Optional[str],
    destination: Optional[str],
    origin_details: Optional[LocationSelection],
    destination_details: Optional[LocationSelection],
    origin_lat: Optional[float],
    origin_lon: Optional[float],
    dest_lat: Optional[float],
    dest_lon: Optional[float],
) -> None:
    if origin and destination and origin.strip().lower() == destination.strip().lower():
        raise ValueError("Origin and destination cannot be the same location.")
    if (
        origin_details
        and destination_details
        and origin_details.locationId
        and origin_details.locationId == destination_details.locationId
    ):
        raise ValueError("Origin and destination cannot be the same location.")
    if (
        origin_lat is not None
        and origin_lon is not None
        and dest_lat is not None
        and dest_lon is not None
        and abs(origin_lat - dest_lat) < 1e-4
        and abs(origin_lon - dest_lon) < 1e-4
    ):
        raise ValueError("Origin and destination cannot be the same location.")


class TripCreate(BaseModel):
    tripType: TripJourneyType = "round_trip"
    tripName: str = Field(min_length=2, max_length=120)
    origin: str = Field(min_length=2, max_length=120)
    destination: str = Field(min_length=2, max_length=120)
    originLat: Optional[float] = Field(default=None, ge=-90, le=90)
    originLon: Optional[float] = Field(default=None, ge=-180, le=180)
    originDetails: Optional[LocationSelection] = None
    destinationLat: Optional[float] = Field(default=None, ge=-90, le=90)
    destinationLon: Optional[float] = Field(default=None, ge=-180, le=180)
    destinationDetails: Optional[LocationSelection] = None
    startDate: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    endDate: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    travelers: int = Field(gt=0, le=100)
    totalBudget: float = Field(gt=0)
    currency: str = Field(default="INR", min_length=3, max_length=6)
    description: Optional[str] = Field(default="", max_length=1000)
    status: Optional[TripStatus] = None
    categoryAllocations: Optional[Dict[str, float]] = None
    selectedPlan: Optional[dict] = None

    @model_validator(mode="after")
    def check_dates(self):
        if self.originDetails:
            if self.originLat is None:
                self.originLat = self.originDetails.lat
            if self.originLon is None:
                self.originLon = self.originDetails.lon
        if self.destinationDetails:
            if self.destinationLat is None:
                self.destinationLat = self.destinationDetails.lat
            if self.destinationLon is None:
                self.destinationLon = self.destinationDetails.lon

        _check_distinct_locations(
            self.origin,
            self.destination,
            self.originDetails,
            self.destinationDetails,
            self.originLat,
            self.originLon,
            self.destinationLat,
            self.destinationLon,
        )

        if self.tripType == "one_way":
            validate_trip_dates("one_way", self.startDate, None)
            self.endDate = None
        else:
            validate_trip_dates("round_trip", self.startDate, self.endDate)
        return self


class TripUpdate(BaseModel):
    tripType: Optional[TripJourneyType] = None
    tripName: Optional[str] = Field(default=None, min_length=2, max_length=120)
    origin: Optional[str] = Field(default=None, min_length=2, max_length=120)
    destination: Optional[str] = Field(default=None, min_length=2, max_length=120)
    originLat: Optional[float] = Field(default=None, ge=-90, le=90)
    originLon: Optional[float] = Field(default=None, ge=-180, le=180)
    originDetails: Optional[LocationSelection] = None
    destinationLat: Optional[float] = Field(default=None, ge=-90, le=90)
    destinationLon: Optional[float] = Field(default=None, ge=-180, le=180)
    destinationDetails: Optional[LocationSelection] = None
    startDate: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    endDate: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    travelers: Optional[int] = Field(default=None, gt=0, le=100)
    totalBudget: Optional[float] = Field(default=None, gt=0)
    currency: Optional[str] = Field(default=None, min_length=3, max_length=6)
    description: Optional[str] = Field(default=None, max_length=1000)
    status: Optional[TripStatus] = None
    categoryAllocations: Optional[Dict[str, float]] = None
    selectedPlan: Optional[dict] = None

    @model_validator(mode="after")
    def check_dates_if_supplied(self):
        if self.originDetails:
            if self.originLat is None:
                self.originLat = self.originDetails.lat
            if self.originLon is None:
                self.originLon = self.originDetails.lon
        if self.destinationDetails:
            if self.destinationLat is None:
                self.destinationLat = self.destinationDetails.lat
            if self.destinationLon is None:
                self.destinationLon = self.destinationDetails.lon

        _check_distinct_locations(
            self.origin,
            self.destination,
            self.originDetails,
            self.destinationDetails,
            self.originLat,
            self.originLon,
            self.destinationLat,
            self.destinationLon,
        )

        if self.tripType == "one_way":
            self.endDate = None
        if self.startDate and self.endDate:
            target_type = self.tripType or "round_trip"
            validate_trip_dates(target_type, self.startDate, self.endDate)
        return self


class TripResponse(BaseModel):
    id: str
    userId: str
    tripType: TripJourneyType = "round_trip"
    trip_type: TripJourneyType = "round_trip"
    tripName: str
    origin: str
    destination: str
    originLat: Optional[float] = None
    originLon: Optional[float] = None
    originDetails: Optional[dict] = None
    destinationLat: Optional[float] = None
    destinationLon: Optional[float] = None
    destinationDetails: Optional[dict] = None
    startDate: str
    endDate: Optional[str] = None
    departure_date: Optional[str] = None
    return_date: Optional[str] = None
    travelers: int
    totalBudget: float
    currency: str
    description: str = ""
    status: TripStatus
    categoryAllocations: Dict[str, float] = Field(default_factory=dict)
    selectedPlan: Optional[dict] = None
    createdAt: Optional[str] = None
    updatedAt: Optional[str] = None

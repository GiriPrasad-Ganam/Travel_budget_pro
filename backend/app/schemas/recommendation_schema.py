"""Pydantic schemas for Smart Travel Planner and Recommendations."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, model_validator

from app.utils.validators import validate_trip_dates


class SmartPlanRequest(BaseModel):
    tripType: Literal["one_way", "round_trip"] = "round_trip"
    origin: str = Field(min_length=2, max_length=120)
    destination: str = Field(min_length=2, max_length=120)
    startDate: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    endDate: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    travelers: int = Field(gt=0, le=100)
    totalBudget: float = Field(gt=0)
    currency: str = Field(default="INR", min_length=3, max_length=6)
    travelType: Literal["leisure", "adventure", "family", "business"] = "leisure"
    hotelPreference: Literal["budget", "standard", "premium"] = "standard"
    foodPreference: Literal["any", "vegetarian", "local", "fine_dining"] = "any"
    includeFlights: bool = False
    refreshLivePrices: bool = False
    language: Literal["en", "te", "hi"] = "en"

    @model_validator(mode="after")
    def check_dates(self):
        if self.tripType == "one_way":
            validate_trip_dates("one_way", self.startDate, None)
            self.endDate = None
        else:
            validate_trip_dates("round_trip", self.startDate, self.endDate)
        return self


class PlanRecalculateRequest(BaseModel):
    tripType: Literal["one_way", "round_trip"] = "round_trip"
    totalBudget: float = Field(gt=0)
    selectedHotelCost: float = Field(default=0, ge=0)
    selectedTransportCost: Optional[float] = Field(default=None, ge=0)
    selectedOutboundTransportCost: float = Field(default=0, ge=0)
    selectedReturnTransportCost: float = Field(default=0, ge=0)
    selectedRestaurantsCost: float = Field(default=0, ge=0)
    selectedActivitiesCost: float = Field(default=0, ge=0)
    customExpensesCost: float = Field(default=0, ge=0)
    categoryAllocations: Optional[Dict[str, float]] = None


class SaveCustomizedPlanRequest(BaseModel):
    tripType: Literal["one_way", "round_trip"] = "round_trip"
    tripName: Optional[str] = None
    origin: str = Field(min_length=2, max_length=120)
    destination: str = Field(min_length=2, max_length=120)
    startDate: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    endDate: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    travelers: int = Field(gt=0, le=100)
    totalBudget: float = Field(gt=0)
    currency: str = Field(default="INR", min_length=3, max_length=6)
    categoryAllocations: Dict[str, float]
    selectedHotel: Optional[dict] = None
    selectedTransport: Optional[dict] = None
    selectedOutboundTransport: Optional[dict] = None
    selectedReturnTransport: Optional[dict] = None
    selectedRestaurants: List[dict] = Field(default_factory=list)
    selectedActivities: List[dict] = Field(default_factory=list)
    customExpenses: List[dict] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_dates(self):
        if self.tripType == "one_way":
            validate_trip_dates("one_way", self.startDate, None)
            self.endDate = None
            self.selectedReturnTransport = None
        else:
            validate_trip_dates("round_trip", self.startDate, self.endDate)
        return self

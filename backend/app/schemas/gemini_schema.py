"""Pydantic schemas for structured Google Gemini travel plan responses."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field


PriceStatusLabel = Literal["AI ESTIMATE", "VERIFIED SOURCE", "LIVE API", "NOT AVAILABLE"]


class GeminiHotelItem(BaseModel):
    name: str
    location: str
    category: str
    approxPricePerNight: Optional[float] = None
    totalEstimatedCost: Optional[float] = None
    facilities: List[str] = Field(default_factory=list)
    whyRecommended: str = ""
    websiteUrl: Optional[str] = None
    priceStatus: PriceStatusLabel = "AI ESTIMATE"


class GeminiRestaurantItem(BaseModel):
    name: str
    cuisine: str
    location: str
    approxCostPerPerson: Optional[float] = None
    estimatedTotalCost: Optional[float] = None
    recommendedDishes: List[str] = Field(default_factory=list)
    whyRecommended: str = ""
    websiteUrl: Optional[str] = None
    priceStatus: PriceStatusLabel = "AI ESTIMATE"


class GeminiAttractionItem(BaseModel):
    name: str
    description: str
    location: str
    entryFee: Optional[str] = None
    estimatedDuration: str = ""
    whyWorthVisiting: str = ""
    priceStatus: PriceStatusLabel = "AI ESTIMATE"


class GeminiActivityItem(BaseModel):
    name: str
    description: str
    approxCostPerPerson: Optional[float] = None
    duration: str = ""
    location: str = ""
    suitability: str = ""
    priceStatus: PriceStatusLabel = "AI ESTIMATE"


class GeminiTransportOption(BaseModel):
    mode: str
    description: str
    estimatedCost: Optional[float] = None
    distanceInfo: Optional[str] = None
    durationInfo: Optional[str] = None
    priceStatus: PriceStatusLabel = "AI ESTIMATE"


class GeminiItineraryDay(BaseModel):
    dayNumber: int
    date: str = ""
    morning: str
    afternoon: str
    evening: str
    recommendedRestaurants: List[str] = Field(default_factory=list)
    suggestedTransport: str = ""
    estimatedDailyExpense: float = 0.0


class GeminiBudgetBreakdown(BaseModel):
    Accommodation: float = Field(ge=0)
    Food: float = Field(ge=0)
    Transportation: float = Field(ge=0)
    LocalTransport: float = Field(ge=0)
    Activities: float = Field(ge=0)
    Shopping: float = Field(ge=0)
    EmergencyReserve: float = Field(ge=0)


class GeminiTravelPlanOutput(BaseModel):
    hotels: List[GeminiHotelItem] = Field(default_factory=list)
    restaurants: List[GeminiRestaurantItem] = Field(default_factory=list)
    attractions: List[GeminiAttractionItem] = Field(default_factory=list)
    activities: List[GeminiActivityItem] = Field(default_factory=list)
    transportOptions: List[GeminiTransportOption] = Field(default_factory=list)
    returnTransportOptions: List[GeminiTransportOption] = Field(default_factory=list)
    itinerary: List[GeminiItineraryDay] = Field(default_factory=list)
    budgetBreakdown: GeminiBudgetBreakdown
    optimizationTips: List[str] = Field(default_factory=list)
    alternativeItineraryNote: Optional[str] = None

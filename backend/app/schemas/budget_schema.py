"""Pydantic schemas for Budget management and prediction."""

from typing import Dict, Optional
from pydantic import BaseModel, Field, model_validator


class BudgetAllocationsUpdate(BaseModel):
    allocations: Dict[str, float] = Field(min_length=1)


class NotificationPreferencesUpdate(BaseModel):
    budgetInfo: bool = True
    budgetWarning: bool = True
    criticalOverspending: bool = True
    tripReminders: bool = True


class AlertThresholdsUpdate(BaseModel):
    warning_50: float = Field(default=50.0, ge=1, le=100)
    warning_75: float = Field(default=75.0, ge=1, le=100)
    critical_90: float = Field(default=90.0, ge=1, le=100)
    exceeded_100: float = Field(default=100.0, ge=1, le=200)
    preferredCurrency: Optional[str] = Field(default=None, min_length=3, max_length=6)
    notificationPreferences: Optional[NotificationPreferencesUpdate] = None

    @model_validator(mode="after")
    def validate_ascending_thresholds(self):
        if not (
            self.warning_50 < self.warning_75 < self.critical_90 < self.exceeded_100
        ):
            raise ValueError(
                "Thresholds must be in strictly ascending order: "
                "Info < Warning < Critical < Budget Exceeded."
            )
        return self

"""Pydantic schemas for Group Expense and Settlement Management."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, model_validator


class GroupCreate(BaseModel):
    groupName: str = Field(min_length=2, max_length=120)
    description: Optional[str] = Field(default="", max_length=500)
    tripId: Optional[str] = None
    members: List[str] = Field(min_length=2, max_length=50)
    currency: str = Field(default="INR", min_length=3, max_length=6)


class GroupUpdate(BaseModel):
    groupName: Optional[str] = Field(default=None, min_length=2, max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)
    members: Optional[List[str]] = Field(default=None, min_length=2, max_length=50)
    currency: Optional[str] = Field(default=None, min_length=3, max_length=6)
    transferUnsettledTo: Optional[Dict[str, str]] = None


class GroupMemberAdd(BaseModel):
    memberName: str = Field(min_length=1, max_length=100)


class GroupExpenseCreate(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    amount: float = Field(gt=0)
    paidBy: str = Field(min_length=1, max_length=100)
    participants: List[str] = Field(min_length=1)
    splitType: Literal["equal", "custom", "percentage", "shares"] = "equal"
    customShares: Optional[Dict[str, float]] = None
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    category: str = Field(default="Other", max_length=60)


class SettlementCreate(BaseModel):
    fromMember: str = Field(min_length=1, max_length=100)
    toMember: str = Field(min_length=1, max_length=100)
    amount: float = Field(gt=0)
    notes: Optional[str] = Field(default="", max_length=300)
    source: Literal["manual", "suggested"] = "manual"

    @model_validator(mode="after")
    def validate_distinct_members(self):
        if self.fromMember.strip().lower() == self.toMember.strip().lower():
            raise ValueError("Payer and receiver must be different group members.")
        return self


class SettlementUpdate(BaseModel):
    fromMember: Optional[str] = Field(default=None, min_length=1, max_length=100)
    toMember: Optional[str] = Field(default=None, min_length=1, max_length=100)
    amount: Optional[float] = Field(default=None, gt=0)
    notes: Optional[str] = Field(default=None, max_length=300)

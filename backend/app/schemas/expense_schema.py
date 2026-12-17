"""Pydantic schemas for Expense CRUD operations."""

from typing import Literal, Optional
from pydantic import BaseModel, Field

from app.utils.validators import parse_iso_date


ExpenseCategory = Literal[
    "Accommodation",
    "Transportation",
    "Food",
    "Shopping",
    "Activities",
    "Local transport",
    "Other",
]


class ExpenseCreate(BaseModel):
    tripId: str = Field(min_length=1)
    title: str = Field(min_length=1, max_length=150)
    amount: float = Field(gt=0)
    category: ExpenseCategory = "Other"
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    description: Optional[str] = Field(default="", max_length=500)
    paymentMethod: Optional[str] = Field(default="Card", max_length=50)
    receiptUrl: Optional[str] = Field(default=None, max_length=1000)
    paidBy: Optional[str] = Field(default="Self", max_length=100)

    def model_post_init(self, __context) -> None:
        parse_iso_date(self.date)


class ExpenseUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=150)
    amount: Optional[float] = Field(default=None, gt=0)
    category: Optional[ExpenseCategory] = None
    date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    description: Optional[str] = Field(default=None, max_length=500)
    paymentMethod: Optional[str] = Field(default=None, max_length=50)
    receiptUrl: Optional[str] = Field(default=None, max_length=1000)
    paidBy: Optional[str] = Field(default=None, max_length=100)

    def model_post_init(self, __context) -> None:
        if self.date is not None:
            parse_iso_date(self.date)

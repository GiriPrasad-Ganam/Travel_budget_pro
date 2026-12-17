"""Pydantic schemas for Gemini Vision receipt scanning and extraction."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field


ExpenseCategoryLiteral = Literal[
    "Accommodation",
    "Transportation",
    "Food",
    "Shopping",
    "Activities",
    "Local transport",
    "Other",
]


class ReceiptLineItem(BaseModel):
    name: str = Field(default="")
    quantity: Optional[float] = Field(default=1.0)
    price: Optional[float] = Field(default=None)


class ReceiptExtractionResult(BaseModel):
    merchantName: Optional[str] = None
    receiptNumber: Optional[str] = None
    receiptDate: Optional[str] = None
    receiptTime: Optional[str] = None
    items: List[ReceiptLineItem] = Field(default_factory=list)
    subtotal: Optional[float] = None
    tax: Optional[float] = None
    discount: Optional[float] = None
    totalAmount: Optional[float] = None
    currency: Optional[str] = None
    suggestedCategory: ExpenseCategoryLiteral = "Other"
    paymentMethod: Optional[str] = None
    uncertainFields: List[str] = Field(default_factory=list)

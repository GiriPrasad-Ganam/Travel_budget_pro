"""TravelBudget Pro FastAPI Application Entry Point."""

import os
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.firebase_config import is_firebase_configured
from app.routes import (
    analytics,
    auth,
    budget,
    expenses,
    groups,
    locations,
    places,
    pricing,
    receipts,
    recommendations,
    trips,
)

load_dotenv()

app = FastAPI(
    title="TravelBudget Pro API",
    description="Smart Travel Planning and Expense Management Platform Backend",
    version="1.0.0",
)

DEFAULT_ALLOWED_ORIGINS = (
    "http://localhost:5173,"
    "http://127.0.0.1:5173,"
    "https://travel-budget-pro.vercel.app,"
    "https://travelbudget-pro-8c5f0.web.app,"
    "https://travelbudget-pro-8c5f0.firebaseapp.com"
)
raw_origins = os.getenv("ALLOWED_ORIGINS", DEFAULT_ALLOWED_ORIGINS)
allowed_origins = [origin.strip().rstrip("/") for origin in raw_origins.split(",") if origin.strip()]
for default_origin in (
    "https://travel-budget-pro.vercel.app",
    "https://travelbudget-pro-8c5f0.web.app",
    "https://travelbudget-pro-8c5f0.firebaseapp.com",
):
    if default_origin not in allowed_origins:
        allowed_origins.append(default_origin)
frontend_url = os.getenv("FRONTEND_URL", "").strip().rstrip("/")
if frontend_url and frontend_url not in allowed_origins:
    allowed_origins.append(frontend_url)
allowed_origin_regex = os.getenv("ALLOWED_ORIGIN_REGEX", "").strip() or None

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=allowed_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(trips.router)
app.include_router(expenses.router)
app.include_router(budget.router)
app.include_router(recommendations.router)
app.include_router(groups.router)
app.include_router(locations.router)
app.include_router(places.router)
app.include_router(pricing.router)
app.include_router(receipts.router)
app.include_router(analytics.router)


@app.get("/")
def root():
    """Root health & status endpoint."""
    return {
        "application": "TravelBudget Pro API",
        "status": "running",
        "docs": "/docs",
        "firebaseConfigured": is_firebase_configured(),
    }


@app.get("/health")
def health_check():
    """Health check endpoint for monitoring and frontend connection verification."""
    return {
        "status": "ok",
        "firebaseConfigured": is_firebase_configured(),
    }

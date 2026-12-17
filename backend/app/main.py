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

raw_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
allowed_origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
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

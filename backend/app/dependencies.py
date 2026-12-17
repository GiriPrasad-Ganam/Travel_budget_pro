"""FastAPI dependencies for Firebase Authentication and Firestore access."""

from datetime import datetime, timezone
from fastapi import Depends, Header, HTTPException, status

from app.firebase_config import get_firestore_client, is_firebase_configured, verify_firebase_token


async def get_current_user(authorization: str | None = Header(default=None)) -> dict:
    """Verify Firebase Bearer token and return authenticated user context."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header. Expected Bearer <token>.",
        )

    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token is empty.",
        )

    if not is_firebase_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Firebase Admin SDK is not configured on the backend. "
                "Add your serviceAccountKey.json and update backend/.env."
            ),
        )

    try:
        decoded = verify_firebase_token(token)
        return {
            "uid": decoded["uid"],
            "email": decoded.get("email", ""),
            "name": decoded.get("name", ""),
        }
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired authentication token: {exc}",
        ) from exc


def get_db():
    """Return Firestore database client."""
    try:
        return get_firestore_client()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


DEFAULT_NOTIFICATION_PREFS = {
    "budgetInfo": True,
    "budgetWarning": True,
    "criticalOverspending": True,
    "tripReminders": True,
}

DEFAULT_ALERT_THRESHOLDS = {
    "warning_50": 50.0,
    "warning_75": 75.0,
    "critical_90": 90.0,
    "exceeded_100": 100.0,
}


def get_user_profile(db, uid: str, email: str = "", name: str = "") -> dict:
    """Fetch or initialize a user document in Firestore."""
    doc_ref = db.collection("users").document(uid)
    snap = doc_ref.get()
    if snap.exists:
        data = snap.to_dict() or {}
        data["uid"] = uid
        data.setdefault("preferredCurrency", "INR")
        data.setdefault("appearanceMode", "light")
        data.setdefault("accentColor", "blue")
        data.setdefault("language", "en")
        data["alertThresholds"] = {
            **DEFAULT_ALERT_THRESHOLDS,
            **(data.get("alertThresholds") or {}),
        }
        data["notificationPreferences"] = {
            **DEFAULT_NOTIFICATION_PREFS,
            **(data.get("notificationPreferences") or {}),
        }
        return data

    default_profile = {
        "uid": uid,
        "email": email,
        "displayName": name or (email.split("@")[0] if email else "Traveler"),
        "plan": "Basic",
        "preferredCurrency": "INR",
        "appearanceMode": "light",
        "accentColor": "blue",
        "language": "en",
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "alertThresholds": dict(DEFAULT_ALERT_THRESHOLDS),
        "notificationPreferences": dict(DEFAULT_NOTIFICATION_PREFS),
    }
    doc_ref.set(default_profile)
    return default_profile

"""Authentication and user profile/plan routes."""

from typing import Literal, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.dependencies import get_current_user, get_db, get_user_profile
from app.schemas.budget_schema import AlertThresholdsUpdate, NotificationPreferencesUpdate

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class ProfileUpdateRequest(BaseModel):
    displayName: Optional[str] = Field(default=None, min_length=1, max_length=100)
    plan: Optional[Literal["Basic", "Pro"]] = None
    preferredCurrency: Optional[str] = Field(default=None, min_length=3, max_length=6)
    appearanceMode: Optional[Literal["light", "dark", "system"]] = None
    accentColor: Optional[Literal["blue", "green", "purple", "orange", "teal", "rose"]] = None
    language: Optional[Literal["en", "te", "hi"]] = None


@router.get("/me")
def get_me(user: dict = Depends(get_current_user), db=Depends(get_db)):
    """Verify Firebase token and return user profile from Firestore."""
    return get_user_profile(db, user["uid"], user.get("email", ""), user.get("name", ""))


@router.put("/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Update user displayName, subscription tier (Basic/Pro), or currency."""
    profile = get_user_profile(db, user["uid"], user.get("email", ""), user.get("name", ""))
    updates = payload.model_dump(exclude_unset=True)
    if updates:
        if "preferredCurrency" in updates and updates["preferredCurrency"]:
            updates["preferredCurrency"] = updates["preferredCurrency"].upper()
        db.collection("users").document(user["uid"]).update(updates)
        profile.update(updates)
    return profile


@router.put("/settings/alerts")
def update_alert_settings(
    payload: AlertThresholdsUpdate,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Update configurable budget alert thresholds and currency preference."""
    profile = get_user_profile(db, user["uid"], user.get("email", ""), user.get("name", ""))
    thresholds = {
        "warning_50": payload.warning_50,
        "warning_75": payload.warning_75,
        "critical_90": payload.critical_90,
        "exceeded_100": payload.exceeded_100,
    }
    updates = {"alertThresholds": thresholds}
    if payload.preferredCurrency:
        updates["preferredCurrency"] = payload.preferredCurrency.upper()
    if payload.notificationPreferences is not None:
        updates["notificationPreferences"] = payload.notificationPreferences.model_dump()
    db.collection("users").document(user["uid"]).update(updates)
    profile.update(updates)
    return profile


@router.put("/settings/notifications")
def update_notification_settings(
    payload: NotificationPreferencesUpdate,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Update notification preferences for the authenticated user."""
    profile = get_user_profile(db, user["uid"], user.get("email", ""), user.get("name", ""))
    prefs = payload.model_dump()
    db.collection("users").document(user["uid"]).update({"notificationPreferences": prefs})
    profile["notificationPreferences"] = prefs
    return profile


@router.delete("/account")
def delete_user_account_data(
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Delete all Firestore data owned by the authenticated user."""
    uid = user["uid"]

    for collection_name in ["trips", "expenses", "recommendations", "notifications"]:
        docs = db.collection(collection_name).where("userId", "==", uid).stream()
        for doc in docs:
            doc.reference.delete()

    group_docs = db.collection("groups").where("userId", "==", uid).stream()
    for gdoc in group_docs:
        for sub_name in ["expenses", "settlements", "auditLogs"]:
            sub_docs = gdoc.reference.collection(sub_name).stream()
            for sub_doc in sub_docs:
                sub_doc.reference.delete()
        gdoc.reference.delete()

    db.collection("users").document(uid).delete()
    return {"message": "User account data deleted successfully."}

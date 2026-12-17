"""Deduplicated budget alert notification service backed by Firestore."""

from datetime import datetime, timezone
from typing import List


def sync_trip_notifications(db, user_id: str, trip_id: str, alerts: List[dict]) -> List[dict]:
    """Persist new budget alerts without duplicating already-recorded alert keys."""
    existing_docs = (
        db.collection("notifications")
        .where("userId", "==", user_id)
        .where("tripId", "==", trip_id)
        .stream()
    )
    existing_keys = set()
    all_notifications = []
    for doc in existing_docs:
        data = doc.to_dict() or {}
        data["id"] = doc.id
        existing_keys.add(data.get("alertKey"))
        all_notifications.append(data)

    now = datetime.now(timezone.utc).isoformat()
    for alert in alerts:
        key = alert.get("key")
        if not key or key in existing_keys:
            continue
        notif = {
            "userId": user_id,
            "tripId": trip_id,
            "alertKey": key,
            "level": alert.get("level", "info"),
            "title": alert.get("title", "Budget Alert"),
            "message": alert.get("message", ""),
            "read": False,
            "createdAt": now,
        }
        _, ref = db.collection("notifications").add(notif)
        notif["id"] = ref.id
        all_notifications.append(notif)
        existing_keys.add(key)

    all_notifications.sort(key=lambda x: x.get("createdAt", ""), reverse=True)
    return all_notifications


def list_user_notifications(db, user_id: str, limit: int = 20) -> List[dict]:
    """Return recent notifications for the authenticated user."""
    docs = db.collection("notifications").where("userId", "==", user_id).stream()
    items = []
    for doc in docs:
        data = doc.to_dict() or {}
        data["id"] = doc.id
        items.append(data)
    items.sort(key=lambda x: x.get("createdAt", ""), reverse=True)
    return items[:limit]

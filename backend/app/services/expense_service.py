"""Expense CRUD service backed by Cloud Firestore."""

from datetime import datetime, timezone
from typing import List, Optional

from app.schemas.expense_schema import ExpenseCreate, ExpenseUpdate
from app.services.trip_service import get_trip
from app.utils.calculations import round_money


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_expense(db, user_id: str, payload: ExpenseCreate) -> Optional[dict]:
    """Create an expense linked to a trip owned by user_id."""
    trip = get_trip(db, user_id, payload.tripId)
    if not trip:
        return None

    now = _now_iso()
    doc_data = {
        "userId": user_id,
        "tripId": payload.tripId,
        "title": payload.title.strip(),
        "amount": round_money(payload.amount),
        "category": payload.category,
        "date": payload.date,
        "description": (payload.description or "").strip(),
        "paymentMethod": payload.paymentMethod or "Card",
        "receiptUrl": payload.receiptUrl,
        "paidBy": payload.paidBy or "Self",
        "createdAt": now,
        "updatedAt": now,
    }
    _, doc_ref = db.collection("expenses").add(doc_data)
    doc_data["id"] = doc_ref.id
    return doc_data


def list_expenses(
    db,
    user_id: str,
    trip_id: Optional[str] = None,
    category: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    search: Optional[str] = None,
) -> List[dict]:
    """List expenses owned by user_id with optional filters."""
    query = db.collection("expenses").where("userId", "==", user_id)
    if trip_id:
        query = query.where("tripId", "==", trip_id)

    docs = query.stream()
    results = []
    search_lower = search.lower().strip() if search else None

    for doc in docs:
        data = doc.to_dict() or {}
        data["id"] = doc.id
        if category and category != "All" and data.get("category") != category:
            continue
        exp_date = data.get("date", "")
        if start_date and exp_date < start_date:
            continue
        if end_date and exp_date > end_date:
            continue
        if search_lower:
            haystack = f"{data.get('title', '')} {data.get('description', '')} {data.get('category', '')}".lower()
            if search_lower not in haystack:
                continue
        results.append(data)

    results.sort(key=lambda x: x.get("date", ""), reverse=True)
    return results


def get_expense(db, user_id: str, expense_id: str) -> Optional[dict]:
    """Fetch a single expense and enforce user ownership."""
    snap = db.collection("expenses").document(expense_id).get()
    if not snap.exists:
        return None
    data = snap.to_dict() or {}
    if data.get("userId") != user_id:
        return None
    data["id"] = snap.id
    return data


def update_expense(db, user_id: str, expense_id: str, payload: ExpenseUpdate) -> Optional[dict]:
    """Update an expense owned by user_id."""
    existing = get_expense(db, user_id, expense_id)
    if not existing:
        return None

    updates = payload.model_dump(exclude_unset=True)
    if "amount" in updates and updates["amount"] is not None:
        updates["amount"] = round_money(updates["amount"])
    updates["updatedAt"] = _now_iso()

    db.collection("expenses").document(expense_id).update(updates)
    existing.update(updates)
    return existing


def delete_expense(db, user_id: str, expense_id: str) -> bool:
    """Delete an expense owned by user_id."""
    existing = get_expense(db, user_id, expense_id)
    if not existing:
        return False
    db.collection("expenses").document(expense_id).delete()
    return True

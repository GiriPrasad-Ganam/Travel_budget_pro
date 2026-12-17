"""Group Expense and Settlement Management service backed by Cloud Firestore."""

from datetime import datetime, timezone
from decimal import Decimal
import uuid
from typing import Dict, List, Optional, Tuple

from app.schemas.group_schema import (
    GroupCreate,
    GroupExpenseCreate,
    GroupUpdate,
    SettlementCreate,
    SettlementUpdate,
)
from app.utils.calculations import calculate_group_split, calculate_settlements, round_money


class GroupNotFoundError(Exception):
    """Raised when a group or child resource does not exist."""


class GroupPermissionError(Exception):
    """Raised when the authenticated user lacks permission for a group action."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _commit_ops(db, ops: List[Tuple[str, object, Optional[dict]]]) -> None:
    """Execute related Firestore writes atomically using a batch when supported."""
    if not ops:
        return
    if hasattr(db, "batch"):
        batch = db.batch()
        for kind, ref, payload in ops:
            if kind == "set":
                batch.set(ref, payload)
            elif kind == "update":
                batch.update(ref, payload)
            elif kind == "delete":
                batch.delete(ref)
        batch.commit()
        return

    for kind, ref, payload in ops:
        if kind == "set":
            ref.set(payload)
        elif kind == "update":
            ref.update(payload)
        elif kind == "delete":
            ref.delete()


def _normalize_group_doc(doc_id: str, data: dict) -> dict:
    out = dict(data or {})
    out["id"] = doc_id
    out.setdefault("description", "")
    out.setdefault("status", "active")
    out.setdefault("memberUids", [out["userId"]] if out.get("userId") else [])
    return out


def _require_group(
    db,
    user_id: str,
    group_id: str,
    *,
    require_owner: bool = True,
    allow_archived: bool = True,
) -> dict:
    """Load group and verify ownership/membership."""
    snap = db.collection("groups").document(group_id).get()
    if not snap.exists:
        raise GroupNotFoundError("Group not found.")
    data = _normalize_group_doc(snap.id, snap.to_dict() or {})

    owner_id = data.get("userId")
    member_uids = data.get("memberUids") or ([owner_id] if owner_id else [])

    if require_owner:
        if owner_id != user_id:
            raise GroupPermissionError("Only the group owner can perform this action.")
    else:
        if user_id != owner_id and user_id not in member_uids:
            raise GroupPermissionError("You do not have permission to access this group.")

    if not allow_archived and data.get("status") == "archived":
        raise ValueError("This group is archived. Restore it before modifying expenses or settlements.")

    return data


def _build_audit_entry(
    group_id: str,
    action: str,
    actor_uid: str,
    actor_label: str,
    details: dict,
) -> Tuple[str, dict]:
    log_id = uuid.uuid4().hex[:16]
    return log_id, {
        "id": log_id,
        "groupId": group_id,
        "action": action,
        "actorUid": actor_uid,
        "actorLabel": actor_label or actor_uid,
        "timestamp": _now_iso(),
        "details": details,
    }


def _load_subcollection(db, group_id: str, subcollection: str) -> List[dict]:
    docs = db.collection("groups").document(group_id).collection(subcollection).stream()
    items = []
    for doc in docs:
        data = doc.to_dict() or {}
        data["id"] = doc.id
        items.append(data)
    return items


def create_group(db, user_id: str, payload: GroupCreate) -> dict:
    """Create a group expense space."""
    members = list(dict.fromkeys(m.strip() for m in payload.members if m.strip()))
    if len(members) < 2:
        raise ValueError("A group requires at least 2 unique members.")

    now = _now_iso()
    doc_data = {
        "userId": user_id,
        "memberUids": [user_id],
        "groupName": payload.groupName.strip(),
        "description": (payload.description or "").strip(),
        "tripId": payload.tripId,
        "members": members,
        "currency": payload.currency.upper(),
        "status": "active",
        "createdAt": now,
        "updatedAt": now,
    }
    _, ref = db.collection("groups").add(doc_data)
    doc_data["id"] = ref.id
    return doc_data


def list_groups(db, user_id: str, include_archived: bool = False) -> List[dict]:
    """List groups owned by the authenticated user."""
    docs = db.collection("groups").where("userId", "==", user_id).stream()
    items = []
    for doc in docs:
        normalized = _normalize_group_doc(doc.id, doc.to_dict() or {})
        if not include_archived and normalized.get("status") == "archived":
            continue
        items.append(normalized)
    items.sort(key=lambda x: x.get("createdAt", ""), reverse=True)
    return items


def get_group(db, user_id: str, group_id: str) -> Optional[dict]:
    """Fetch a group and verify ownership (returns None if missing for backward compatibility)."""
    try:
        return _require_group(db, user_id, group_id, require_owner=False, allow_archived=True)
    except GroupNotFoundError:
        return None


def update_group(
    db,
    user_id: str,
    actor_label: str,
    group_id: str,
    payload: GroupUpdate,
) -> dict:
    """Edit group name, description, currency, or members with unresolved-balance protection."""
    group = _require_group(db, user_id, group_id, require_owner=True, allow_archived=False)
    group_ref = db.collection("groups").document(group_id)

    updates: dict = {}
    audit_details: dict = {}
    ops: List[Tuple[str, object, Optional[dict]]] = []

    if payload.groupName is not None:
        cleaned_name = payload.groupName.strip()
        if len(cleaned_name) < 2:
            raise ValueError("Group name must be at least 2 characters.")
        updates["groupName"] = cleaned_name
        audit_details["groupName"] = cleaned_name

    if payload.description is not None:
        updates["description"] = payload.description.strip()
        audit_details["descriptionUpdated"] = True

    if payload.currency is not None:
        updates["currency"] = payload.currency.strip().upper()
        audit_details["currency"] = updates["currency"]

    if payload.members is not None:
        next_members = list(dict.fromkeys(m.strip() for m in payload.members if m.strip()))
        if len(next_members) < 2:
            raise ValueError("A group requires at least 2 unique members.")

        old_members = group.get("members", [])
        removed_members = [m for m in old_members if m not in next_members]
        added_members = [m for m in next_members if m not in old_members]

        if removed_members:
            expenses = _load_subcollection(db, group_id, "expenses")
            settlements = _load_subcollection(db, group_id, "settlements")
            summary = calculate_settlements(
                expenses=expenses,
                members=old_members,
                recorded_settlements=settlements,
            )
            net_balances = summary["balances"]
            transfer_map = payload.transferUnsettledTo or {}

            pending_settlements = [
                s for s in settlements if (s.get("status") or "").lower() == "pending"
            ]
            for removed in removed_members:
                for ps in pending_settlements:
                    if ps.get("fromMember") == removed or ps.get("toMember") == removed:
                        raise ValueError(
                            f"Cannot remove '{removed}' while they are part of a pending settlement. "
                            "Edit, settle, or delete that pending settlement first."
                        )

                bal = float(net_balances.get(removed, 0.0))
                if abs(bal) > 0.01:
                    target = (transfer_map.get(removed) or "").strip()
                    if not target or target not in next_members or target == removed:
                        raise ValueError(
                            f"Cannot remove '{removed}' because they have an unresolved balance of "
                            f"{round_money(bal)}. Resolve the balance or specify a remaining member to transfer it to."
                        )

                    # Record explicit settled balance-transfer entry so original expense history stays intact
                    if bal < 0:
                        from_m, to_m = removed, target
                    else:
                        from_m, to_m = target, removed

                    transfer_amt = round_money(abs(bal))
                    now = _now_iso()
                    sid = uuid.uuid4().hex[:16]
                    s_ref = group_ref.collection("settlements").document(sid)
                    ops.append(
                        (
                            "set",
                            s_ref,
                            {
                                "id": sid,
                                "groupId": group_id,
                                "userId": user_id,
                                "fromMember": from_m,
                                "toMember": to_m,
                                "amount": transfer_amt,
                                "status": "Settled",
                                "notes": f"Balance transfer on removal of {removed} to {target}",
                                "source": "balance_transfer",
                                "createdAt": now,
                                "createdBy": user_id,
                                "createdByLabel": actor_label,
                                "updatedAt": now,
                                "settledAt": now,
                                "settledBy": user_id,
                                "settledByLabel": actor_label,
                            },
                        )
                    )
                    log_id, log_doc = _build_audit_entry(
                        group_id,
                        "balance_transferred",
                        user_id,
                        actor_label,
                        {
                            "removedMember": removed,
                            "transferredTo": target,
                            "amount": transfer_amt,
                            "originalBalance": bal,
                        },
                    )
                    ops.append(("set", group_ref.collection("auditLogs").document(log_id), log_doc))

        updates["members"] = next_members
        if added_members:
            audit_details["addedMembers"] = added_members
        if removed_members:
            audit_details["removedMembers"] = removed_members

    if updates:
        updates["updatedAt"] = _now_iso()
        ops.insert(0, ("update", group_ref, updates))
        log_id, log_doc = _build_audit_entry(
            group_id,
            "group_updated",
            user_id,
            actor_label,
            audit_details,
        )
        ops.append(("set", group_ref.collection("auditLogs").document(log_id), log_doc))
        _commit_ops(db, ops)
        group.update(updates)

    return group


def add_group_member(
    db,
    user_id: str,
    group_id: str,
    member_name: str,
    actor_label: str = "",
) -> Optional[dict]:
    """Add a new member to an existing group."""
    group = _require_group(db, user_id, group_id, require_owner=True, allow_archived=False)
    cleaned = member_name.strip()
    members = list(group.get("members", []))
    if cleaned not in members:
        members.append(cleaned)
        group_ref = db.collection("groups").document(group_id)
        now = _now_iso()
        log_id, log_doc = _build_audit_entry(
            group_id,
            "member_added",
            user_id,
            actor_label or user_id,
            {"member": cleaned},
        )
        _commit_ops(
            db,
            [
                ("update", group_ref, {"members": members, "updatedAt": now}),
                ("set", group_ref.collection("auditLogs").document(log_id), log_doc),
            ],
        )
    group["members"] = members
    return group


def delete_or_archive_group(
    db,
    user_id: str,
    actor_label: str,
    group_id: str,
    archive_only: bool = False,
) -> dict:
    """Soft-archive groups with financial history; permanently delete only empty groups."""
    group = _require_group(db, user_id, group_id, require_owner=True, allow_archived=True)
    group_ref = db.collection("groups").document(group_id)

    expenses = _load_subcollection(db, group_id, "expenses")
    settlements = _load_subcollection(db, group_id, "settlements")
    has_history = len(expenses) > 0 or len(settlements) > 0

    if has_history or archive_only:
        now = _now_iso()
        updates = {
            "status": "archived",
            "archivedAt": now,
            "archivedBy": user_id,
            "updatedAt": now,
        }
        log_id, log_doc = _build_audit_entry(
            group_id,
            "group_archived",
            user_id,
            actor_label,
            {
                "expenseCount": len(expenses),
                "settlementCount": len(settlements),
            },
        )
        _commit_ops(
            db,
            [
                ("update", group_ref, updates),
                ("set", group_ref.collection("auditLogs").document(log_id), log_doc),
            ],
        )
        group.update(updates)
        return {
            "archived": True,
            "deleted": False,
            "message": (
                "Group archived. All expenses, settlement records, and audit logs were preserved."
            ),
            "group": group,
        }

    # Empty group with zero financial history: clean delete
    audit_docs = group_ref.collection("auditLogs").stream()
    ops: List[Tuple[str, object, Optional[dict]]] = [
        ("delete", adoc.reference, None) for adoc in audit_docs
    ]
    ops.append(("delete", group_ref, None))
    _commit_ops(db, ops)
    return {
        "archived": False,
        "deleted": True,
        "message": "Empty group permanently deleted.",
        "groupId": group_id,
    }


def restore_group(db, user_id: str, actor_label: str, group_id: str) -> dict:
    """Restore an archived group back to active status."""
    group = _require_group(db, user_id, group_id, require_owner=True, allow_archived=True)
    group_ref = db.collection("groups").document(group_id)
    now = _now_iso()
    updates = {"status": "active", "updatedAt": now}
    log_id, log_doc = _build_audit_entry(
        group_id,
        "group_restored",
        user_id,
        actor_label,
        {"groupName": group.get("groupName")},
    )
    _commit_ops(
        db,
        [
            ("update", group_ref, updates),
            ("set", group_ref.collection("auditLogs").document(log_id), log_doc),
        ],
    )
    group.update(updates)
    return group


def add_group_expense(db, user_id: str, group_id: str, payload: GroupExpenseCreate) -> Optional[dict]:
    """Record a shared group expense and compute per-member shares."""
    group = _require_group(db, user_id, group_id, require_owner=True, allow_archived=False)
    members = set(group.get("members", []))

    paid_by = payload.paidBy.strip()
    if paid_by not in members:
        raise ValueError(f"Payer '{paid_by}' must be a member of the group.")

    participants = [p.strip() for p in payload.participants if p.strip()]
    for p in participants:
        if p not in members:
            raise ValueError(f"Participant '{p}' must be a member of the group.")

    shares = calculate_group_split(
        total_amount=payload.amount,
        participants=participants,
        split_type=payload.splitType,
        custom_shares=payload.customShares,
    )

    now = _now_iso()
    exp_data = {
        "userId": user_id,
        "groupId": group_id,
        "title": payload.title.strip(),
        "amount": round_money(payload.amount),
        "paidBy": paid_by,
        "participants": participants,
        "splitType": payload.splitType,
        "shares": shares,
        "date": payload.date,
        "category": payload.category,
        "createdAt": now,
    }
    _, ref = db.collection("groups").document(group_id).collection("expenses").add(exp_data)
    exp_data["id"] = ref.id
    return exp_data


def create_settlement(
    db,
    user_id: str,
    actor_label: str,
    group_id: str,
    payload: SettlementCreate,
) -> dict:
    """Create a pending manual settlement record without mutating original expenses."""
    group = _require_group(db, user_id, group_id, require_owner=True, allow_archived=False)
    members = set(group.get("members", []))

    from_m = payload.fromMember.strip()
    to_m = payload.toMember.strip()
    if from_m not in members or to_m not in members:
        raise ValueError("Both payer and receiver must be current members of the group.")
    if from_m == to_m:
        raise ValueError("Payer and receiver cannot be the same member.")

    amount = round_money(payload.amount)
    if amount <= 0:
        raise ValueError("Settlement amount must be greater than zero.")

    existing_settlements = _load_subcollection(db, group_id, "settlements")
    for s in existing_settlements:
        if (
            (s.get("status") or "").lower() == "pending"
            and s.get("fromMember") == from_m
            and s.get("toMember") == to_m
        ):
            raise ValueError(
                f"A pending settlement from {from_m} to {to_m} already exists. "
                "Please edit or settle the existing pending settlement instead of creating a duplicate."
            )

    now = _now_iso()
    sid = uuid.uuid4().hex[:16]
    settlement_doc = {
        "id": sid,
        "groupId": group_id,
        "userId": user_id,
        "fromMember": from_m,
        "toMember": to_m,
        "amount": amount,
        "status": "Pending",
        "notes": (payload.notes or "").strip(),
        "source": payload.source,
        "createdAt": now,
        "createdBy": user_id,
        "createdByLabel": actor_label or user_id,
        "updatedAt": now,
        "settledAt": None,
        "settledBy": None,
        "settledByLabel": None,
    }

    group_ref = db.collection("groups").document(group_id)
    log_id, log_doc = _build_audit_entry(
        group_id,
        "settlement_created",
        user_id,
        actor_label,
        {
            "settlementId": sid,
            "fromMember": from_m,
            "toMember": to_m,
            "amount": amount,
        },
    )
    _commit_ops(
        db,
        [
            ("set", group_ref.collection("settlements").document(sid), settlement_doc),
            ("set", group_ref.collection("auditLogs").document(log_id), log_doc),
        ],
    )
    return settlement_doc


def update_settlement(
    db,
    user_id: str,
    actor_label: str,
    group_id: str,
    settlement_id: str,
    payload: SettlementUpdate,
) -> dict:
    """Update a Pending settlement record. Completed (Settled) records cannot be edited."""
    group = _require_group(db, user_id, group_id, require_owner=True, allow_archived=False)
    group_ref = db.collection("groups").document(group_id)
    s_ref = group_ref.collection("settlements").document(settlement_id)
    snap = s_ref.get()
    if not snap.exists:
        raise GroupNotFoundError("Settlement record not found.")

    current = snap.to_dict() or {}
    current["id"] = snap.id
    if (current.get("status") or "").lower() == "settled":
        raise ValueError("Completed settlements cannot be edited.")

    members = set(group.get("members", []))
    next_from = (payload.fromMember if payload.fromMember is not None else current.get("fromMember", "")).strip()
    next_to = (payload.toMember if payload.toMember is not None else current.get("toMember", "")).strip()
    next_amt = round_money(payload.amount if payload.amount is not None else current.get("amount", 0))
    next_notes = (payload.notes if payload.notes is not None else current.get("notes", "")).strip()

    if next_from not in members or next_to not in members:
        raise ValueError("Both payer and receiver must be current members of the group.")
    if next_from == next_to:
        raise ValueError("Payer and receiver cannot be the same member.")
    if next_amt <= 0:
        raise ValueError("Settlement amount must be greater than zero.")

    existing_settlements = _load_subcollection(db, group_id, "settlements")
    for s in existing_settlements:
        if (
            s.get("id") != settlement_id
            and (s.get("status") or "").lower() == "pending"
            and s.get("fromMember") == next_from
            and s.get("toMember") == next_to
        ):
            raise ValueError(f"Another pending settlement from {next_from} to {next_to} already exists.")

    updates = {
        "fromMember": next_from,
        "toMember": next_to,
        "amount": next_amt,
        "notes": next_notes,
        "updatedAt": _now_iso(),
    }
    log_id, log_doc = _build_audit_entry(
        group_id,
        "settlement_updated",
        user_id,
        actor_label,
        {
            "settlementId": settlement_id,
            "previous": {
                "fromMember": current.get("fromMember"),
                "toMember": current.get("toMember"),
                "amount": current.get("amount"),
            },
            "updated": {
                "fromMember": next_from,
                "toMember": next_to,
                "amount": next_amt,
            },
        },
    )
    _commit_ops(
        db,
        [
            ("update", s_ref, updates),
            ("set", group_ref.collection("auditLogs").document(log_id), log_doc),
        ],
    )
    current.update(updates)
    return current


def delete_settlement(
    db,
    user_id: str,
    actor_label: str,
    group_id: str,
    settlement_id: str,
) -> dict:
    """Delete a Pending settlement record without deleting original expenses; keep audit log."""
    _require_group(db, user_id, group_id, require_owner=True, allow_archived=False)
    group_ref = db.collection("groups").document(group_id)
    s_ref = group_ref.collection("settlements").document(settlement_id)
    snap = s_ref.get()
    if not snap.exists:
        raise GroupNotFoundError("Settlement record not found.")

    current = snap.to_dict() or {}
    if (current.get("status") or "").lower() == "settled":
        raise ValueError(
            "Completed settlements cannot be deleted or reverted to unpaid."
        )

    log_id, log_doc = _build_audit_entry(
        group_id,
        "settlement_deleted",
        user_id,
        actor_label,
        {
            "settlementId": settlement_id,
            "fromMember": current.get("fromMember"),
            "toMember": current.get("toMember"),
            "amount": current.get("amount"),
            "notes": current.get("notes", ""),
        },
    )
    _commit_ops(
        db,
        [
            ("delete", s_ref, None),
            ("set", group_ref.collection("auditLogs").document(log_id), log_doc),
        ],
    )
    return {"message": "Pending settlement deleted. Original expenses were preserved."}


def mark_settlement_settled(
    db,
    user_id: str,
    actor_label: str,
    group_id: str,
    settlement_id: str,
) -> dict:
    """Mark a Pending settlement record as Settled and record confirmation metadata."""
    _require_group(db, user_id, group_id, require_owner=True, allow_archived=False)
    group_ref = db.collection("groups").document(group_id)
    s_ref = group_ref.collection("settlements").document(settlement_id)
    snap = s_ref.get()
    if not snap.exists:
        raise GroupNotFoundError("Settlement record not found.")

    current = snap.to_dict() or {}
    current["id"] = snap.id
    if (current.get("status") or "").lower() == "settled":
        raise ValueError("This settlement has already been marked as settled.")

    now = _now_iso()
    updates = {
        "status": "Settled",
        "settledAt": now,
        "settledBy": user_id,
        "settledByLabel": actor_label or user_id,
        "updatedAt": now,
    }
    log_id, log_doc = _build_audit_entry(
        group_id,
        "settlement_marked_settled",
        user_id,
        actor_label,
        {
            "settlementId": settlement_id,
            "fromMember": current.get("fromMember"),
            "toMember": current.get("toMember"),
            "amount": current.get("amount"),
            "settledBy": actor_label or user_id,
        },
    )
    _commit_ops(
        db,
        [
            ("update", s_ref, updates),
            ("set", group_ref.collection("auditLogs").document(log_id), log_doc),
        ],
    )
    current.update(updates)
    return current


def get_group_balances(db, user_id: str, group_id: str) -> Optional[dict]:
    """Return group expenses, net balances, auto-calculated suggestions, recorded settlements, and audit logs."""
    group = _require_group(db, user_id, group_id, require_owner=False, allow_archived=True)

    expenses = _load_subcollection(db, group_id, "expenses")
    expenses.sort(key=lambda x: x.get("date", ""), reverse=True)

    recorded_settlements = _load_subcollection(db, group_id, "settlements")
    recorded_settlements.sort(key=lambda x: x.get("createdAt", ""), reverse=True)

    audit_logs = _load_subcollection(db, group_id, "auditLogs")
    audit_logs.sort(key=lambda x: x.get("timestamp", ""), reverse=True)

    summary = calculate_settlements(
        expenses=expenses,
        members=group.get("members", []),
        recorded_settlements=recorded_settlements,
    )
    total_group_spent = round_money(sum(float(e.get("amount", 0)) for e in expenses))

    return {
        "group": group,
        "expenses": expenses,
        "totalGroupSpent": total_group_spent,
        "expenseBalances": summary["expenseBalances"],
        "balances": summary["balances"],
        "settlements": summary["settlements"],
        "balanceCheck": {
            "totalNetBalance": summary["totalNetBalance"],
            "isZeroSum": summary["isZeroSum"],
            "totalOwed": summary["totalOwed"],
            "totalReceivable": summary["totalReceivable"],
        },
        "recordedSettlements": recorded_settlements,
        "auditLogs": audit_logs,
    }

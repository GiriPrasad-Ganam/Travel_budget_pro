"""Group Expense and Settlement Management REST API routes."""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import get_current_user, get_db
from app.schemas.group_schema import (
    GroupCreate,
    GroupExpenseCreate,
    GroupMemberAdd,
    GroupUpdate,
    SettlementCreate,
    SettlementUpdate,
)
from app.services import group_service
from app.services.group_service import GroupNotFoundError, GroupPermissionError

router = APIRouter(prefix="/api/groups", tags=["Group Expenses & Settlements"])


def _actor_label(user: dict) -> str:
    return user.get("name") or user.get("email") or user["uid"]


def _handle_service_error(exc: Exception):
    if isinstance(exc, GroupNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, GroupPermissionError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    raise exc


@router.get("")
def list_user_groups(
    includeArchived: bool = Query(default=False),
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """List all expense groups owned by the current user."""
    return group_service.list_groups(db, user["uid"], include_archived=includeArchived)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user_group(
    payload: GroupCreate,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Create a new group trip expense space."""
    try:
        return group_service.create_group(db, user["uid"], payload)
    except (GroupNotFoundError, GroupPermissionError, ValueError) as exc:
        _handle_service_error(exc)


@router.put("/{group_id}")
def update_user_group(
    group_id: str,
    payload: GroupUpdate,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Edit group name, description, currency, or members."""
    try:
        return group_service.update_group(
            db, user["uid"], _actor_label(user), group_id, payload
        )
    except (GroupNotFoundError, GroupPermissionError, ValueError) as exc:
        _handle_service_error(exc)


@router.delete("/{group_id}")
def delete_or_archive_user_group(
    group_id: str,
    archiveOnly: bool = Query(default=False),
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Archive groups containing financial history or delete empty groups."""
    try:
        return group_service.delete_or_archive_group(
            db, user["uid"], _actor_label(user), group_id, archive_only=archiveOnly
        )
    except (GroupNotFoundError, GroupPermissionError, ValueError) as exc:
        _handle_service_error(exc)


@router.post("/{group_id}/restore")
def restore_user_group(
    group_id: str,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Restore an archived group to active status."""
    try:
        return group_service.restore_group(db, user["uid"], _actor_label(user), group_id)
    except (GroupNotFoundError, GroupPermissionError, ValueError) as exc:
        _handle_service_error(exc)


@router.post("/{group_id}/members")
def add_member(
    group_id: str,
    payload: GroupMemberAdd,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Add a friend/member to a group."""
    try:
        return group_service.add_group_member(
            db, user["uid"], group_id, payload.memberName, _actor_label(user)
        )
    except (GroupNotFoundError, GroupPermissionError, ValueError) as exc:
        _handle_service_error(exc)


@router.post("/{group_id}/expenses", status_code=status.HTTP_201_CREATED)
def create_group_expense(
    group_id: str,
    payload: GroupExpenseCreate,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Record a shared expense in a group with equal, custom, percentage, or share-based split."""
    try:
        return group_service.add_group_expense(db, user["uid"], group_id, payload)
    except (GroupNotFoundError, GroupPermissionError, ValueError) as exc:
        _handle_service_error(exc)


@router.get("/{group_id}/balances")
def get_group_summary(
    group_id: str,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Return group expense history, member balances, suggested settlements, recorded settlements, and audit logs."""
    try:
        return group_service.get_group_balances(db, user["uid"], group_id)
    except (GroupNotFoundError, GroupPermissionError, ValueError) as exc:
        _handle_service_error(exc)


@router.post("/{group_id}/settlements", status_code=status.HTTP_201_CREATED)
def create_group_settlement(
    group_id: str,
    payload: SettlementCreate,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Create a pending manual settlement record."""
    try:
        return group_service.create_settlement(
            db, user["uid"], _actor_label(user), group_id, payload
        )
    except (GroupNotFoundError, GroupPermissionError, ValueError) as exc:
        _handle_service_error(exc)


@router.put("/{group_id}/settlements/{settlement_id}")
def update_group_settlement(
    group_id: str,
    settlement_id: str,
    payload: SettlementUpdate,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Edit a pending settlement record (completed settlements cannot be modified)."""
    try:
        return group_service.update_settlement(
            db, user["uid"], _actor_label(user), group_id, settlement_id, payload
        )
    except (GroupNotFoundError, GroupPermissionError, ValueError) as exc:
        _handle_service_error(exc)


@router.delete("/{group_id}/settlements/{settlement_id}")
def delete_group_settlement(
    group_id: str,
    settlement_id: str,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Delete a pending settlement record without modifying original expenses."""
    try:
        return group_service.delete_settlement(
            db, user["uid"], _actor_label(user), group_id, settlement_id
        )
    except (GroupNotFoundError, GroupPermissionError, ValueError) as exc:
        _handle_service_error(exc)


@router.post("/{group_id}/settlements/{settlement_id}/settle")
def settle_group_settlement(
    group_id: str,
    settlement_id: str,
    user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Mark a pending settlement as Settled and record who confirmed it and when."""
    try:
        return group_service.mark_settlement_settled(
            db, user["uid"], _actor_label(user), group_id, settlement_id
        )
    except (GroupNotFoundError, GroupPermissionError, ValueError) as exc:
        _handle_service_error(exc)

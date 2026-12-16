from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session

from backend.app.core.roles import UserRole
from backend.app.db.models import Timetable, TimetableEditLog, new_uuid
from backend.app.schemas.domain import ApprovalActionRequest
from backend.app.services.validator import validate_timetable


def transition_approval_status(
    db: Session,
    timetable_id: str,
    req: ApprovalActionRequest,
    role: UserRole,
) -> dict[str, Any]:
    """
    Implements GENERATE -> VALIDATE -> REVIEW -> EDIT -> APPROVE -> PUBLISH
    and RESTORE workflow. Never publishes an invalid timetable.
    """
    tt = db.query(Timetable).filter_by(id=timetable_id).first()
    if not tt:
        raise ValueError("Timetable not found.")

    validation = validate_timetable(db, timetable_id)
    action = req.action

    if action == "REQUEST_APPROVAL":
        if role not in (UserRole.HOD_ADMIN, UserRole.COORDINATOR):
            raise PermissionError("Only HOD/Admin or Academic Coordinator can request approval.")
        if not validation["is_valid"]:
            raise ValueError(
                f"Cannot request approval: timetable has {validation['hard_error_count']} hard constraint violation(s)."
            )
        tt.approval_status = "PENDING_APPROVAL"
        tt.approval_comments = req.comments

    elif action == "APPROVE":
        if role != UserRole.HOD_ADMIN:
            raise PermissionError("Only HOD/Admin can approve a timetable.")
        if not validation["is_valid"]:
            raise ValueError("Cannot approve an invalid timetable.")
        tt.approval_status = "APPROVED"
        tt.approved_by = req.actor_name
        tt.approved_at = datetime.now(timezone.utc)
        tt.approval_comments = req.comments

    elif action == "REJECT":
        if role != UserRole.HOD_ADMIN:
            raise PermissionError("Only HOD/Admin can reject a timetable.")
        tt.approval_status = "REJECTED"
        tt.approval_comments = req.comments

    elif action == "PUBLISH":
        if role != UserRole.HOD_ADMIN:
            raise PermissionError("Only HOD/Admin can publish a timetable.")
        if tt.approval_status != "APPROVED":
            raise ValueError("Only APPROVED timetables can be published.")
        if not validation["is_valid"]:
            raise ValueError("Cannot publish an invalid timetable.")
        tt.approval_status = "PUBLISHED"
        tt.published_at = datetime.now(timezone.utc)
        tt.approval_comments = req.comments or tt.approval_comments

    elif action == "RESTORE":
        if role != UserRole.HOD_ADMIN:
            raise PermissionError("Only HOD/Admin can restore a timetable back to DRAFT.")
        tt.approval_status = "DRAFT"
        tt.approval_comments = req.comments

    db.add(
        TimetableEditLog(
            id=new_uuid(),
            timetable_id=tt.id,
            actor_role=role.value,
            actor_name=req.actor_name,
            action_type=f"WORKFLOW_{action}",
            before_json=None,
            after_json={"approval_status": tt.approval_status, "comments": req.comments},
        )
    )
    db.commit()
    return {
        "timetable_id": tt.id,
        "approval_status": tt.approval_status,
        "approved_by": tt.approved_by,
        "approved_at": tt.approved_at.isoformat() if tt.approved_at else None,
        "published_at": tt.published_at.isoformat() if tt.published_at else None,
        "approval_comments": tt.approval_comments,
        "validation": validation,
    }

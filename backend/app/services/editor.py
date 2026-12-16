from typing import Any, Optional
from sqlalchemy.orm import Session

from backend.app.db.models import (
    Faculty,
    FixedActivity,
    LTPCConversionRule,
    Room,
    Section,
    SectionSubjectAssignment,
    Subject,
    TimeSlotConfig,
    Timetable,
    TimetableEditLog,
    TimetableSlot,
    new_uuid,
)
from backend.app.schemas.domain import LockToggleRequest, ManualSlotUpdateRequest
from backend.app.services.ltpc import resolve_assignment_sessions
from backend.app.services.validator import validate_timetable


def check_generation_readiness(
    db: Session,
    section_ids: Optional[list[str]] = None,
    semester_numbers: Optional[list[int]] = None,
    enforce_rooms: bool = True,
    ltpc_rule_id: Optional[str] = None,
) -> dict[str, Any]:
    sec_q = db.query(Section)
    if section_ids:
        sec_q = sec_q.filter(Section.id.in_(section_ids))
    elif semester_numbers:
        sec_q = sec_q.filter(Section.semester_number.in_(semester_numbers))
    sections = sec_q.all()
    sec_ids = [s.id for s in sections]

    ts_config = db.query(TimeSlotConfig).filter_by(is_default=True).first()
    rule = (
        db.query(LTPCConversionRule).filter_by(id=ltpc_rule_id).first()
        if ltpc_rule_id
        else db.query(LTPCConversionRule).filter_by(is_default=True).first()
    )
    rooms = db.query(Room).all()
    assignments = (
        db.query(SectionSubjectAssignment)
        .filter(SectionSubjectAssignment.section_id.in_(sec_ids))
        .all()
        if sec_ids
        else []
    )
    faculty_map = {f.id: f for f in db.query(Faculty).all()}
    subject_map = {sub.id: sub for sub in db.query(Subject).all()}

    blockers: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    checklist: list[dict[str, Any]] = []

    has_sections = len(sections) > 0
    checklist.append({"item": "Target sections configured", "ok": has_sections, "count": len(sections)})
    if not has_sections:
        blockers.append({"code": "NO_SECTIONS", "message": "No target sections selected or configured."})

    has_assignments = len(assignments) > 0
    checklist.append({"item": "Subject-to-faculty assignments present", "ok": has_assignments, "count": len(assignments)})
    if not has_assignments:
        blockers.append({"code": "NO_ASSIGNMENTS", "message": "No course allocations found for the selected sections."})

    has_timings = ts_config is not None and bool(ts_config.period_timings_json)
    checklist.append({"item": "Period timings configured", "ok": has_timings, "count": len(ts_config.period_timings_json) if ts_config else 0})
    if not has_timings:
        blockers.append({"code": "NO_PERIOD_TIMINGS", "message": "Default time slot configuration is missing period timings."})

    # Check sections without any assignments
    assigned_sec_ids = {a.section_id for a in assignments}
    unassigned_secs = [s.name for s in sections if s.id not in assigned_sec_ids]
    if unassigned_secs:
        warnings.append({"code": "UNASSIGNED_SECTIONS", "message": f"Sections with no course allocations: {', '.join(unassigned_secs)}"})

    # Check LTPC status & availability & rooms
    unconfirmed_ltpc = []
    missing_avail = []
    needs_lab_room = False
    for a in assignments:
        sub = subject_map.get(a.subject_id)
        fac = faculty_map.get(a.faculty_id)
        if sub:
            res = resolve_assignment_sessions(a, sub, rule)
            if res.status == "PENDING_CONFIRMATION":
                unconfirmed_ltpc.append(f"{sub.code}: {res.note}")
            if res.practical_periods > 0:
                needs_lab_room = True
        if fac:
            mat = fac.availability_matrix or []
            if not any(any(row) for row in mat):
                missing_avail.append(fac.name)

    checklist.append({"item": "LTPC conversions confirmed", "ok": len(unconfirmed_ltpc) == 0, "count": len(unconfirmed_ltpc)})
    if unconfirmed_ltpc:
        warnings.append({"code": "LTPC_PENDING", "message": f"Pending LTPC confirmation: {'; '.join(unconfirmed_ltpc[:5])}"})

    checklist.append({"item": "Faculty availability populated", "ok": len(missing_avail) == 0, "count": len(faculty_map)})
    if missing_avail:
        blockers.append({"code": "MISSING_FACULTY_AVAILABILITY", "message": f"Faculty with zero available slots: {', '.join(sorted(set(missing_avail)))}"})

    if enforce_rooms:
        classrooms = [r for r in rooms if r.room_type in ("CLASSROOM", "SEMINAR")]
        labs = [r for r in rooms if r.room_type == "LABORATORY"]
        rooms_ok = len(classrooms) >= 1 and (not needs_lab_room or len(labs) >= 1)
        checklist.append({"item": "Classrooms & laboratory rooms available", "ok": rooms_ok, "count": len(rooms)})
        if len(classrooms) == 0:
            blockers.append({"code": "NO_CLASSROOMS", "message": "Room enforcement is enabled, but no classrooms exist."})
        if needs_lab_room and len(labs) == 0:
            blockers.append({"code": "NO_LABS", "message": "Practical sessions exist, but no LABORATORY rooms are configured."})
    else:
        checklist.append({"item": "Room enforcement optional (disabled)", "ok": True, "count": len(rooms)})

    return {
        "ready": len(blockers) == 0,
        "blockers": blockers,
        "warnings": warnings,
        "checklist": checklist,
    }


def _slot_snapshot(sl: TimetableSlot) -> dict[str, Any]:
    return {
        "id": sl.id,
        "section_id": sl.section_id,
        "faculty_id": sl.faculty_id,
        "supporting_faculty_id": sl.supporting_faculty_id,
        "subject_id": sl.subject_id,
        "room_id": sl.room_id,
        "day_of_week": sl.day_of_week,
        "period_index": sl.period_index,
        "session_type": sl.session_type,
        "is_locked": sl.is_locked,
    }


def update_slot_manually(
    db: Session,
    timetable_id: str,
    slot_id: str,
    req: ManualSlotUpdateRequest,
    actor_role: str,
) -> dict[str, Any]:
    """
    Validates and applies a manual timetable edit (move, faculty/subject/room change).
    Never allows bypassing hard constraints: if any hard constraint fails, rolls back
    and returns structured error reasons.
    """
    tt = db.query(Timetable).filter_by(id=timetable_id).first()
    if not tt:
        raise ValueError("Timetable not found.")
    if tt.approval_status == "PUBLISHED":
        raise ValueError("Published timetables cannot be edited directly. Create a new version or restore to draft.")

    sl = db.query(TimetableSlot).filter_by(id=slot_id, timetable_id=timetable_id).first()
    if not sl:
        raise ValueError("Timetable slot not found.")
    if sl.is_locked:
        raise ValueError("This period is locked. Unlock it before editing.")

    before = _slot_snapshot(sl)
    target_day = req.day_of_week if req.day_of_week is not None else sl.day_of_week
    target_period = req.period_index if req.period_index is not None else sl.period_index
    target_subject_id = req.subject_id or sl.subject_id
    target_faculty_id = req.faculty_id or sl.faculty_id
    target_sup_id = req.supporting_faculty_id if req.supporting_faculty_id is not None else sl.supporting_faculty_id
    target_room_id = req.room_id if req.room_id is not None else sl.room_id

    sec = db.query(Section).filter_by(id=sl.section_id).first()
    fac = db.query(Faculty).filter_by(id=target_faculty_id).first()
    sub = db.query(Subject).filter_by(id=target_subject_id).first()
    room = db.query(Room).filter_by(id=target_room_id).first() if target_room_id else None

    if not sec or not fac or not sub:
        raise ValueError("Referenced section, faculty, or subject does not exist.")

    reasons: list[str] = []

    # 1. Working time
    if target_day not in (sec.working_days or []):
        reasons.append(f"Day {target_day} is not a working day for {sec.name}.")
    if target_period < 0 or target_period >= sec.periods_per_day:
        reasons.append(f"Period {target_period} is out of range for {sec.name} (0..{sec.periods_per_day - 1}).")

    # 2. Fixed activities
    for fa in db.query(FixedActivity).all():
        if (fa.section_id is None or fa.section_id == sec.id) and fa.day_of_week == target_day and fa.period_index == target_period:
            reasons.append(f"Target slot overlaps fixed activity '{fa.label}'.")

    # 3. Faculty availability
    mat = fac.availability_matrix or []
    if target_day < len(mat) and target_period < len(mat[target_day]) and not mat[target_day][target_period]:
        reasons.append(f"{fac.name} is marked unavailable on day {target_day}, period {target_period}.")

    # 4. Section conflict (including swaps? If another slot occupies target cell for same section, reject unless explicit swap)
    sec_conflict = (
        db.query(TimetableSlot)
        .filter(
            TimetableSlot.timetable_id == timetable_id,
            TimetableSlot.section_id == sec.id,
            TimetableSlot.day_of_week == target_day,
            TimetableSlot.period_index == target_period,
            TimetableSlot.id != sl.id,
        )
        .first()
    )
    if sec_conflict:
        reasons.append(f"{sec.name} already has a class scheduled at day {target_day}, period {target_period}.")

    # 5. Faculty conflict (teaching or supporting)
    fac_conflict = (
        db.query(TimetableSlot)
        .filter(
            TimetableSlot.timetable_id == timetable_id,
            TimetableSlot.day_of_week == target_day,
            TimetableSlot.period_index == target_period,
            TimetableSlot.id != sl.id,
            ((TimetableSlot.faculty_id == target_faculty_id) | (TimetableSlot.supporting_faculty_id == target_faculty_id)),
        )
        .first()
    )
    if fac_conflict:
        reasons.append(f"{fac.name} is already teaching/supporting another section at day {target_day}, period {target_period}.")

    # 6. Supporting faculty checks
    if target_sup_id:
        if target_sup_id == target_faculty_id:
            reasons.append("Supporting faculty cannot be the same person as primary faculty.")
        sup_fac = db.query(Faculty).filter_by(id=target_sup_id).first()
        if not sup_fac:
            reasons.append("Supporting faculty not found.")
        else:
            smat = sup_fac.availability_matrix or []
            if target_day < len(smat) and target_period < len(smat[target_day]) and not smat[target_day][target_period]:
                reasons.append(f"Supporting faculty {sup_fac.name} is unavailable at day {target_day}, period {target_period}.")
            sup_conflict = (
                db.query(TimetableSlot)
                .filter(
                    TimetableSlot.timetable_id == timetable_id,
                    TimetableSlot.day_of_week == target_day,
                    TimetableSlot.period_index == target_period,
                    TimetableSlot.id != sl.id,
                    ((TimetableSlot.faculty_id == target_sup_id) | (TimetableSlot.supporting_faculty_id == target_sup_id)),
                )
                .first()
            )
            if sup_conflict:
                reasons.append(f"Supporting faculty {sup_fac.name} has another assignment at day {target_day}, period {target_period}.")

    # 7. Room conflict, capacity & lab type
    if room:
        if room.capacity < sec.student_strength:
            reasons.append(f"Room {room.code} capacity ({room.capacity}) < section strength ({sec.student_strength}).")
        if sl.session_type == "LAB" and room.room_type != "LABORATORY":
            reasons.append(f"LAB session cannot be assigned to non-laboratory room {room.code}.")
        room_conflict = (
            db.query(TimetableSlot)
            .filter(
                TimetableSlot.timetable_id == timetable_id,
                TimetableSlot.room_id == room.id,
                TimetableSlot.day_of_week == target_day,
                TimetableSlot.period_index == target_period,
                TimetableSlot.id != sl.id,
            )
            .first()
        )
        if room_conflict:
            reasons.append(f"Room {room.code} is already occupied at day {target_day}, period {target_period}.")

    # 8. HARD subject time preference
    if sub.preference_mode == "HARD":
        if sub.time_preference == "MORNING" and target_period >= 4:
            reasons.append(f"{sub.code} has a HARD MORNING preference.")
        elif sub.time_preference == "AFTERNOON" and target_period < 4:
            reasons.append(f"{sub.code} has a HARD AFTERNOON preference.")
        elif sub.time_preference == "RESTRICTED" and target_period in (sub.restricted_periods_json or []):
            reasons.append(f"{sub.code} is HARD restricted from period {target_period}.")

    # 9. Faculty consecutive limit on target_day
    fac_day_slots = (
        db.query(TimetableSlot)
        .filter(
            TimetableSlot.timetable_id == timetable_id,
            TimetableSlot.day_of_week == target_day,
            TimetableSlot.id != sl.id,
            ((TimetableSlot.faculty_id == target_faculty_id) | (TimetableSlot.supporting_faculty_id == target_faculty_id)),
        )
        .all()
    )
    periods_after = sorted({s.period_index for s in fac_day_slots} | {target_period})
    streak = 1
    for i in range(1, len(periods_after)):
        if periods_after[i] == periods_after[i - 1] + 1:
            streak += 1
            if streak > fac.max_consecutive_periods:
                reasons.append(f"Move would exceed {fac.name}'s max_consecutive_periods ({fac.max_consecutive_periods}) on day {target_day}.")
                break
        else:
            streak = 1

    if reasons:
        return {"updated": False, "reasons": reasons, "slot": before}

    # Apply update
    sl.day_of_week = target_day
    sl.period_index = target_period
    sl.subject_id = target_subject_id
    sl.faculty_id = target_faculty_id
    sl.supporting_faculty_id = target_sup_id
    sl.room_id = target_room_id
    db.flush()

    after = _slot_snapshot(sl)
    db.add(
        TimetableEditLog(
            id=new_uuid(),
            timetable_id=timetable_id,
            actor_role=actor_role,
            actor_name=req.actor_name,
            action_type="UPDATE_SLOT",
            slot_id=sl.id,
            before_json=before,
            after_json=after,
        )
    )
    db.commit()

    validation = validate_timetable(db, timetable_id)
    return {"updated": True, "reasons": [], "slot": after, "validation": validation}


def toggle_lock(db: Session, timetable_id: str, req: LockToggleRequest, actor_role: str) -> dict[str, Any]:
    q = db.query(TimetableSlot).filter_by(timetable_id=timetable_id)
    if req.lock_scope == "CELL":
        if not req.slot_id:
            raise ValueError("slot_id is required for CELL lock scope.")
        q = q.filter(TimetableSlot.id == req.slot_id)
    elif req.lock_scope == "SUBJECT":
        if not req.section_id or not req.subject_id:
            raise ValueError("section_id and subject_id are required for SUBJECT lock scope.")
        q = q.filter(TimetableSlot.section_id == req.section_id, TimetableSlot.subject_id == req.subject_id)
    elif req.lock_scope == "SECTION":
        if not req.section_id:
            raise ValueError("section_id is required for SECTION lock scope.")
        q = q.filter(TimetableSlot.section_id == req.section_id)

    slots = q.all()
    if not slots:
        raise ValueError("No matching timetable slots found to lock/unlock.")

    before_ids = [{"id": s.id, "is_locked": s.is_locked} for s in slots]
    for s in slots:
        s.is_locked = req.is_locked
        s.lock_scope = req.lock_scope if req.is_locked else None

    db.add(
        TimetableEditLog(
            id=new_uuid(),
            timetable_id=timetable_id,
            actor_role=actor_role,
            actor_name=req.actor_name,
            action_type="LOCK" if req.is_locked else "UNLOCK",
            slot_id=req.slot_id,
            before_json={"slots": before_ids},
            after_json={"is_locked": req.is_locked, "lock_scope": req.lock_scope, "affected_count": len(slots)},
        )
    )
    db.commit()
    return {"affected_count": len(slots), "is_locked": req.is_locked, "lock_scope": req.lock_scope}


def undo_last_edit(db: Session, timetable_id: str, actor_role: str, actor_name: str = "Coordinator") -> dict[str, Any]:
    last_log = (
        db.query(TimetableEditLog)
        .filter_by(timetable_id=timetable_id, action_type="UPDATE_SLOT")
        .order_by(TimetableEditLog.created_at.desc())
        .first()
    )
    if not last_log or not last_log.before_json or not last_log.slot_id:
        return {"undone": False, "message": "No editable slot history available to undo."}

    sl = db.query(TimetableSlot).filter_by(id=last_log.slot_id, timetable_id=timetable_id).first()
    if not sl:
        return {"undone": False, "message": "Target slot no longer exists."}

    before = last_log.before_json
    current = _slot_snapshot(sl)
    sl.day_of_week = before["day_of_week"]
    sl.period_index = before["period_index"]
    sl.subject_id = before["subject_id"]
    sl.faculty_id = before["faculty_id"]
    sl.supporting_faculty_id = before.get("supporting_faculty_id")
    sl.room_id = before.get("room_id")

    db.add(
        TimetableEditLog(
            id=new_uuid(),
            timetable_id=timetable_id,
            actor_role=actor_role,
            actor_name=actor_name,
            action_type="UNDO_SLOT",
            slot_id=sl.id,
            before_json=current,
            after_json=before,
        )
    )
    db.commit()
    return {"undone": True, "slot": _slot_snapshot(sl), "validation": validate_timetable(db, timetable_id)}

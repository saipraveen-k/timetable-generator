from collections import defaultdict
from dataclasses import dataclass
import time
from typing import Any, Optional
from ortools.sat.python import cp_model
from sqlalchemy.orm import Session

from backend.app.db.models import (
    Faculty,
    FixedActivity,
    InfeasibilityReport,
    LTPCConversionRule,
    Room,
    Section,
    SectionSubjectAssignment,
    Subject,
    TimeSlotConfig,
    Timetable,
    TimetableSlot,
    new_uuid,
)
from backend.app.schemas.domain import GenerateTimetableRequest
from backend.app.services.ltpc import ResolvedLTPC, resolve_assignment_sessions
from backend.app.services.validator import validate_timetable


@dataclass
class DiagnosticIssue:
    error_id: str
    constraint_category: str
    severity: str
    subject: Optional[str]
    faculty: Optional[str]
    section: Optional[str]
    room: Optional[str]
    day_period: Optional[str]
    source_data: str
    explanation: str
    suggested_correction: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "error_id": self.error_id,
            "constraint_category": self.constraint_category,
            "severity": self.severity,
            "subject": self.subject,
            "faculty": self.faculty,
            "section": self.section,
            "room": self.room,
            "day_period": self.day_period,
            "source_data": self.source_data,
            "explanation": self.explanation,
            "suggested_correction": self.suggested_correction,
        }


def _lunch_split_period(ts_config: Optional[TimeSlotConfig], periods_per_day: int) -> Optional[int]:
    """Returns the period index immediately before lunch break (e.g., 3 means break between P3 and P4)."""
    if periods_per_day <= 4 or not ts_config or not ts_config.breaks_json:
        return None
    for br in ts_config.breaks_json:
        if isinstance(br, dict) and "lunch" in str(br.get("label", "")).lower():
            ap = br.get("after_period")
            if isinstance(ap, int):
                return ap
    return None


def _is_period_allowed_by_pref(
    day: int,
    period: int,
    time_pref: str,
    pref_mode: str,
    restricted_periods: Optional[list[int]],
    fixed_slots: Optional[list[dict[str, int]]],
) -> bool:
    if pref_mode != "HARD":
        return True
    if time_pref == "MORNING" and period >= 4:
        return False
    if time_pref == "AFTERNOON" and period < 4:
        return False
    if time_pref == "RESTRICTED" and restricted_periods and period in restricted_periods:
        return False
    if time_pref == "FIXED" and fixed_slots:
        allowed = {(s.get("day"), s.get("period")) for s in fixed_slots}
        if (day, period) not in allowed:
            return False
    return True


def _is_soft_preferred(
    period: int,
    time_pref: str,
    preferred_periods: Optional[list[int]],
) -> bool:
    if preferred_periods and period in preferred_periods:
        return True
    if time_pref == "MORNING" and period < 4:
        return True
    if time_pref == "AFTERNOON" and period >= 4:
        return True
    return False


def generate_timetable(db: Session, req: GenerateTimetableRequest) -> dict[str, Any]:
    """
    Global OR-Tools CP-SAT scheduling engine supporting Semester-wise and
    Full-Department generation, LTPC requirements, consecutive lab blocks,
    supporting lab faculty, classrooms/labs, fixed activities, locked slots,
    and structured infeasibility diagnostics.
    """
    t0 = time.perf_counter()

    # 1. Load target sections
    sec_query = db.query(Section)
    if req.section_ids:
        sec_query = sec_query.filter(Section.id.in_(req.section_ids))
    elif req.semester_numbers:
        sec_query = sec_query.filter(Section.semester_number.in_(req.semester_numbers))
    target_sections = sec_query.order_by(Section.name).all()
    target_section_ids = {s.id for s in target_sections}
    sec_map = {s.id: s for s in target_sections}

    all_sections = {s.id: s for s in db.query(Section).all()}
    all_faculty = {f.id: f for f in db.query(Faculty).filter_by(is_active=True).all()}
    all_subjects = {sub.id: sub for sub in db.query(Subject).all()}
    all_rooms = {r.id: r for r in db.query(Room).all()}
    fixed_activities = db.query(FixedActivity).all()
    ts_config = db.query(TimeSlotConfig).filter_by(is_default=True).first()

    ltpc_rule = None
    if req.ltpc_rule_id:
        ltpc_rule = db.query(LTPCConversionRule).filter_by(id=req.ltpc_rule_id).first()
    if not ltpc_rule:
        ltpc_rule = db.query(LTPCConversionRule).filter_by(is_default=True).first()

    assignments = (
        db.query(SectionSubjectAssignment)
        .filter(SectionSubjectAssignment.section_id.in_(target_section_ids))
        .all()
        if target_section_ids
        else []
    )

    # Create timetable record up front (will be updated with status & slots or infeasibility report)
    version_num = 1
    if req.base_timetable_id:
        base_tt = db.query(Timetable).filter_by(id=req.base_timetable_id).first()
        if base_tt:
            version_num = base_tt.version_number + 1

    tt = Timetable(
        id=new_uuid(),
        academic_term=req.academic_term,
        status="IN_PROGRESS",
        generation_mode=req.generation_mode,
        semester_numbers_json=req.semester_numbers,
        version_number=version_num,
        parent_timetable_id=req.base_timetable_id,
        approval_status="DRAFT",
        config_snapshot_json=req.model_dump(),
    )
    db.add(tt)
    db.flush()

    diagnostics: list[DiagnosticIssue] = []

    if not target_sections or not assignments:
        diagnostics.append(
            DiagnosticIssue(
                error_id="PRE_NO_DATA",
                constraint_category="Input Readiness",
                severity="HARD",
                subject=None,
                faculty=None,
                section=None,
                room=None,
                day_period=None,
                source_data="sections / section_subject_assignments",
                explanation="No target sections or course assignments were found for the selected scope.",
                suggested_correction="Configure at least one section and assign subjects/faculty before generating.",
            )
        )
        return _record_infeasible(db, tt, t0, "MISSING_INPUTS", diagnostics)

    # 2. Load locked slots if partial regeneration requested
    locked_slots: list[TimetableSlot] = []
    if req.base_timetable_id and req.respect_locks:
        locked_slots = (
            db.query(TimetableSlot)
            .filter(
                TimetableSlot.timetable_id == req.base_timetable_id,
                TimetableSlot.is_locked.is_(True),
                TimetableSlot.section_id.in_(target_section_ids),
            )
            .all()
        )

    # 3. Cross-semester active schedule blocks (for SEMESTER mode)
    external_busy_faculty: set[tuple[str, int, int]] = set()
    external_busy_rooms: set[tuple[str, int, int]] = set()
    if req.generation_mode == "SEMESTER":
        active_other_tts = (
            db.query(Timetable)
            .filter(
                Timetable.academic_term == req.academic_term,
                Timetable.approval_status.in_(["APPROVED", "PUBLISHED"]),
                Timetable.id != tt.id,
                Timetable.id != (req.base_timetable_id or ""),
            )
            .all()
        )
        for ott in active_other_tts:
            other_slots = db.query(TimetableSlot).filter_by(timetable_id=ott.id).all()
            for osl in other_slots:
                if osl.section_id not in target_section_ids:
                    external_busy_faculty.add((osl.faculty_id, osl.day_of_week, osl.period_index))
                    if osl.supporting_faculty_id:
                        external_busy_faculty.add((osl.supporting_faculty_id, osl.day_of_week, osl.period_index))
                    if osl.room_id:
                        external_busy_rooms.add((osl.room_id, osl.day_of_week, osl.period_index))

    # 4. Fixed activity lookup per section
    fixed_blocked: dict[str, set[tuple[int, int]]] = defaultdict(set)
    for sec in target_sections:
        for fa in fixed_activities:
            if fa.section_id is None or fa.section_id == sec.id:
                fixed_blocked[sec.id].add((fa.day_of_week, fa.period_index))

    # Track locked slots by section/faculty/room and assignment counts
    locked_sec_dp: dict[tuple[str, int, int], TimetableSlot] = {}
    locked_fac_dp: set[tuple[str, int, int]] = set()
    locked_room_dp: set[tuple[str, int, int]] = set()
    locked_counts: dict[tuple[str, str, str], int] = defaultdict(int)  # (sec_id, sub_id, session_type)

    for lsl in locked_slots:
        if (lsl.section_id, lsl.day_of_week, lsl.period_index) in locked_sec_dp:
            diagnostics.append(
                DiagnosticIssue(
                    error_id="LOCK_SEC_CLASH",
                    constraint_category="Locked Allocations",
                    severity="HARD",
                    subject=all_subjects.get(lsl.subject_id).code if lsl.subject_id in all_subjects else None,
                    faculty=all_faculty.get(lsl.faculty_id).name if lsl.faculty_id in all_faculty else None,
                    section=sec_map[lsl.section_id].name,
                    room=None,
                    day_period=f"Day {lsl.day_of_week}, Period {lsl.period_index}",
                    source_data="timetable_slots (is_locked=True)",
                    explanation="Multiple locked slots occupy the same section time slot.",
                    suggested_correction="Unlock one of the conflicting slots before regenerating.",
                )
            )
        locked_sec_dp[(lsl.section_id, lsl.day_of_week, lsl.period_index)] = lsl
        locked_fac_dp.add((lsl.faculty_id, lsl.day_of_week, lsl.period_index))
        if lsl.supporting_faculty_id:
            locked_fac_dp.add((lsl.supporting_faculty_id, lsl.day_of_week, lsl.period_index))
        if lsl.room_id:
            locked_room_dp.add((lsl.room_id, lsl.day_of_week, lsl.period_index))
        locked_counts[(lsl.section_id, lsl.subject_id, lsl.session_type)] += 1

    # 5. Resolve LTPC & run deterministic pre-checks
    resolved_map: dict[str, ResolvedLTPC] = {}
    sec_required_periods: dict[str, int] = defaultdict(int)
    fac_required_periods: dict[str, int] = defaultdict(int)

    for a in assignments:
        sub = all_subjects.get(a.subject_id)
        fac = all_faculty.get(a.faculty_id)
        sec = sec_map.get(a.section_id)
        if not sub or not fac or not sec:
            diagnostics.append(
                DiagnosticIssue(
                    error_id="PRE_MISSING_ENTITY",
                    constraint_category="Data Integrity",
                    severity="HARD",
                    subject=a.subject_id,
                    faculty=a.faculty_id,
                    section=a.section_id,
                    room=None,
                    day_period=None,
                    source_data="section_subject_assignments",
                    explanation="Assignment references an inactive or missing faculty, subject, or section.",
                    suggested_correction="Fix or remove the invalid assignment.",
                )
            )
            continue

        res = resolve_assignment_sessions(a, sub, ltpc_rule)
        resolved_map[a.id] = res
        sec_required_periods[sec.id] += res.total_scheduled_periods
        fac_required_periods[fac.id] += res.total_scheduled_periods

        # Room eligibility check
        if req.enforce_rooms and all_rooms:
            if res.lecture_periods + res.tutorial_periods > 0:
                elig_cr = [r for r in all_rooms.values() if r.room_type in ("CLASSROOM", "SEMINAR") and r.capacity >= sec.student_strength]
                if not elig_cr:
                    diagnostics.append(
                        DiagnosticIssue(
                            error_id="PRE_NO_CLASSROOM",
                            constraint_category="Room Capacity",
                            severity="HARD",
                            subject=sub.code,
                            faculty=fac.name,
                            section=sec.name,
                            room=None,
                            day_period=None,
                            source_data="rooms / sections.student_strength",
                            explanation=f"No classroom has capacity >= {sec.student_strength} for {sec.name}.",
                            suggested_correction="Add a classroom with sufficient capacity or reduce section strength.",
                        )
                    )
            if res.practical_periods > 0:
                elig_lab = [r for r in all_rooms.values() if r.room_type == "LABORATORY" and r.capacity >= sec.student_strength]
                if not elig_lab:
                    diagnostics.append(
                        DiagnosticIssue(
                            error_id="PRE_NO_LAB_ROOM",
                            constraint_category="Laboratory",
                            severity="HARD",
                            subject=sub.code,
                            faculty=fac.name,
                            section=sec.name,
                            room=None,
                            day_period=None,
                            source_data="rooms (room_type=LABORATORY)",
                            explanation=f"No laboratory room has capacity >= {sec.student_strength} for {sub.code} ({sec.name}).",
                            suggested_correction="Add an eligible LABORATORY room with sufficient capacity.",
                        )
                    )

    # Check section total working slot capacity
    for sec in target_sections:
        valid_slots = [
            (d, p)
            for d in (sec.working_days or [])
            for p in range(sec.periods_per_day)
            if (d, p) not in fixed_blocked[sec.id]
        ]
        if sec_required_periods[sec.id] > len(valid_slots):
            diagnostics.append(
                DiagnosticIssue(
                    error_id="PRE_SEC_OVERLOAD",
                    constraint_category="Section Capacity",
                    severity="HARD",
                    subject=None,
                    faculty=None,
                    section=sec.name,
                    room=None,
                    day_period=None,
                    source_data="sections / section_subject_assignments",
                    explanation=f"{sec.name} requires {sec_required_periods[sec.id]} periods/week but only has {len(valid_slots)} available working slots.",
                    suggested_correction="Reduce weekly hours, enable a 6-day schedule, or remove fixed activities.",
                )
            )

    # Check faculty weekly cap & availability (including max_consecutive_periods effective cap)
    for fac_id, req_hrs in fac_required_periods.items():
        fac = all_faculty[fac_id]
        if req_hrs > fac.max_weekly_hours:
            diagnostics.append(
                DiagnosticIssue(
                    error_id="PRE_FAC_CAP",
                    constraint_category="Faculty Workload",
                    severity="HARD",
                    subject=None,
                    faculty=fac.name,
                    section=None,
                    room=None,
                    day_period=None,
                    source_data="faculty.max_weekly_hours",
                    explanation=f"{fac.name} is assigned {req_hrs} weekly periods, exceeding max_weekly_hours ({fac.max_weekly_hours}).",
                    suggested_correction="Reassign some sections to another faculty member or raise max_weekly_hours.",
                )
            )
        matrix = fac.availability_matrix or []
        fac_assigned_days = set()
        for a in assignments:
            if a.faculty_id == fac_id and a.section_id in sec_map:
                fac_assigned_days.update(sec_map[a.section_id].working_days or [])
        avail_count = 0
        effective_max_under_consec = 0
        k = fac.max_consecutive_periods
        for d in sorted(fac_assigned_days):
            day_avail = [
                p
                for p in range(7)
                if (d >= len(matrix) or p >= len(matrix[d]) or matrix[d][p])
                and (fac_id, d, p) not in external_busy_faculty
            ]
            avail_count += len(day_avail)
            # DP/greedy max periods selectable in day_avail without >k consecutive
            if k <= 0:
                continue
            # Count max independent subset with no k+1 consecutive integers
            dp_avail = set(day_avail)
            best_day = 0
            # Exact max for small day length (<= 10)
            p_list = sorted(dp_avail)
            # Greedy removal of every (k+1)-th in a contiguous run is exact for max-size subset without k+1 consecutive!
            run = 0
            prev_p = -99
            for p_val in p_list:
                if p_val == prev_p + 1:
                    if run < k:
                        best_day += 1
                        run += 1
                    else:
                        run = 0  # skip this period to break streak
                else:
                    best_day += 1
                    run = 1
                prev_p = p_val
            effective_max_under_consec += best_day

        if req_hrs > avail_count:
            diagnostics.append(
                DiagnosticIssue(
                    error_id="PRE_FAC_AVAIL",
                    constraint_category="Faculty Availability",
                    severity="HARD",
                    subject=None,
                    faculty=fac.name,
                    section=None,
                    room=None,
                    day_period=None,
                    source_data="faculty.availability_matrix",
                    explanation=f"{fac.name} requires {req_hrs} periods across assigned sections' working days, but only has {avail_count} available non-busy slots.",
                    suggested_correction="Expand faculty availability or redistribute course load.",
                )
            )
        elif req_hrs > effective_max_under_consec:
            diagnostics.append(
                DiagnosticIssue(
                    error_id="PRE_FAC_CONSEC_CAP",
                    constraint_category="Faculty Consecutive Limit",
                    severity="HARD",
                    subject=None,
                    faculty=fac.name,
                    section=None,
                    room=None,
                    day_period=None,
                    source_data="faculty.availability_matrix + max_consecutive_periods",
                    explanation=(
                        f"{fac.name} is assigned {req_hrs} weekly periods, but with max_consecutive_periods={k} "
                        f"and current availability across active working days, at most {effective_max_under_consec} periods can be scheduled without violating consecutive limits."
                    ),
                    suggested_correction="Increase max_consecutive_periods, expand availability windows, or reassign one course.",
                )
            )

    if diagnostics:
        return _record_infeasible(db, tt, t0, diagnostics[0].constraint_category, diagnostics)

    # 6. Build CP-SAT Model
    model = cp_model.CpModel()
    lunch_after_p = _lunch_split_period(ts_config, max((s.periods_per_day for s in target_sections), default=7))

    # Decision variables
    x_th: dict[tuple[str, int, int], cp_model.IntVar] = {}
    x_tut: dict[tuple[str, int, int], cp_model.IntVar] = {}
    y_lab: dict[tuple[str, int, int], cp_model.IntVar] = {}
    sup_lab: dict[tuple[str, int, int, str], cp_model.IntVar] = {}
    r_assign: dict[tuple[str, str, int, int, str], cp_model.IntVar] = {}  # (asg_id, kind, d, p_or_p0, room_id)

    sec_slot_terms: dict[tuple[str, int, int], list[cp_model.IntVar]] = defaultdict(list)
    fac_slot_terms: dict[tuple[str, int, int], list[cp_model.IntVar]] = defaultdict(list)
    room_slot_terms: dict[tuple[str, int, int], list[cp_model.IntVar]] = defaultdict(list)

    # Pre-seed locked slot occupancy into conflict maps
    for (sec_id, d, p), lsl in locked_sec_dp.items():
        one = model.NewConstant(1)
        sec_slot_terms[(sec_id, d, p)].append(one)
        fac_slot_terms[(lsl.faculty_id, d, p)].append(one)
        if lsl.supporting_faculty_id:
            fac_slot_terms[(lsl.supporting_faculty_id, d, p)].append(one)
        if lsl.room_id:
            room_slot_terms[(lsl.room_id, d, p)].append(one)

    for a in assignments:
        sec = sec_map[a.section_id]
        fac = all_faculty[a.faculty_id]
        sub = all_subjects[a.subject_id]
        res = resolved_map[a.id]

        time_pref = a.time_preference or sub.time_preference or "NONE"
        pref_mode = a.preference_mode or sub.preference_mode or "SOFT"
        fac_matrix = fac.availability_matrix or [[True] * 7 for _ in range(6)]

        # Remaining counts after locked slots
        locked_th = locked_counts.get((sec.id, sub.id, "THEORY"), 0)
        locked_tut = locked_counts.get((sec.id, sub.id, "TUTORIAL"), 0)
        locked_lab = locked_counts.get((sec.id, sub.id, "LAB"), 0)

        rem_lec = res.lecture_periods - locked_th
        rem_tut = res.tutorial_periods - locked_tut
        rem_lab_periods = res.practical_periods - locked_lab
        blk = res.practical_block_size
        if rem_lec < 0 or rem_tut < 0 or rem_lab_periods < 0 or (rem_lab_periods > 0 and rem_lab_periods % blk != 0):
            diagnostics.append(
                DiagnosticIssue(
                    error_id="LOCK_EXCEEDS_LTPC",
                    constraint_category="Locked Allocations",
                    severity="HARD",
                    subject=sub.code,
                    faculty=fac.name,
                    section=sec.name,
                    room=None,
                    day_period=None,
                    source_data="timetable_slots (locked) vs LTPC requirement",
                    explanation=f"Locked slots for {sec.name}/{sub.code} exceed or misalign with required LTPC periods.",
                    suggested_correction="Unlock misaligned slots or update course LTPC hours.",
                )
            )
            return _record_infeasible(db, tt, t0, "LOCKED_ALLOCATION_MISMATCH", diagnostics)

        rem_lab_blocks = (rem_lab_periods // blk) if rem_lab_periods > 0 else 0

        # Eligible rooms
        use_rooms = req.enforce_rooms and len(all_rooms) > 0
        if use_rooms:
            if a.room_id and a.room_id in all_rooms:
                th_rooms = [all_rooms[a.room_id]]
            else:
                th_rooms = [
                    r for r in all_rooms.values()
                    if r.room_type in ("CLASSROOM", "SEMINAR") and r.capacity >= sec.student_strength
                ]
            if a.lab_room_id and a.lab_room_id in all_rooms:
                lab_rooms = [all_rooms[a.lab_room_id]]
            else:
                lab_rooms = [
                    r for r in all_rooms.values()
                    if r.room_type == "LABORATORY" and r.capacity >= sec.student_strength
                ]
        else:
            th_rooms = []
            lab_rooms = []

        # Single-period Theory & Tutorial variables
        th_vars_for_a: list[cp_model.IntVar] = []
        tut_vars_for_a: list[cp_model.IntVar] = []
        th_vars_by_day: dict[int, list[cp_model.IntVar]] = defaultdict(list)

        for d in (sec.working_days or []):
            for p in range(sec.periods_per_day):
                if (sec.id, d, p) in locked_sec_dp:
                    continue
                if (d, p) in fixed_blocked[sec.id]:
                    continue
                if (fac.id, d, p) in external_busy_faculty or (fac.id, d, p) in locked_fac_dp:
                    continue
                if d < len(fac_matrix) and p < len(fac_matrix[d]) and not fac_matrix[d][p]:
                    continue
                if not _is_period_allowed_by_pref(d, p, time_pref, pref_mode, sub.restricted_periods_json, sub.fixed_slots_json):
                    continue

                if rem_lec > 0:
                    v = model.NewBoolVar(f"th_{a.id}_{d}_{p}")
                    x_th[(a.id, d, p)] = v
                    th_vars_for_a.append(v)
                    th_vars_by_day[d].append(v)
                    sec_slot_terms[(sec.id, d, p)].append(v)
                    fac_slot_terms[(fac.id, d, p)].append(v)
                    if use_rooms:
                        avail_r = [
                            rm for rm in th_rooms
                            if (rm.id, d, p) not in external_busy_rooms and (rm.id, d, p) not in locked_room_dp
                        ]
                        if not avail_r:
                            model.Add(v == 0)
                        else:
                            rv_list = []
                            for rm in avail_r:
                                rv = model.NewBoolVar(f"r_th_{a.id}_{d}_{p}_{rm.id}")
                                r_assign[(a.id, "THEORY", d, p, rm.id)] = rv
                                rv_list.append(rv)
                                room_slot_terms[(rm.id, d, p)].append(rv)
                            model.Add(sum(rv_list) == v)

                if rem_tut > 0:
                    v = model.NewBoolVar(f"tut_{a.id}_{d}_{p}")
                    x_tut[(a.id, d, p)] = v
                    tut_vars_for_a.append(v)
                    sec_slot_terms[(sec.id, d, p)].append(v)
                    fac_slot_terms[(fac.id, d, p)].append(v)
                    if use_rooms:
                        avail_r = [
                            rm for rm in th_rooms
                            if (rm.id, d, p) not in external_busy_rooms and (rm.id, d, p) not in locked_room_dp
                        ]
                        if not avail_r:
                            model.Add(v == 0)
                        else:
                            rv_list = []
                            for rm in avail_r:
                                rv = model.NewBoolVar(f"r_tut_{a.id}_{d}_{p}_{rm.id}")
                                r_assign[(a.id, "TUTORIAL", d, p, rm.id)] = rv
                                rv_list.append(rv)
                                room_slot_terms[(rm.id, d, p)].append(rv)
                            model.Add(sum(rv_list) == v)

        if rem_lec > 0:
            if len(th_vars_for_a) < rem_lec:
                diagnostics.append(
                    DiagnosticIssue(
                        error_id="PRE_THEORY_SLOTS",
                        constraint_category="Time Preference / Availability",
                        severity="HARD",
                        subject=sub.code,
                        faculty=fac.name,
                        section=sec.name,
                        room=None,
                        day_period=None,
                        source_data="subjects.time_preference / faculty.availability_matrix",
                        explanation=f"{sec.name} / {sub.code} needs {rem_lec} lecture periods, but only {len(th_vars_for_a)} valid slots exist.",
                        suggested_correction="Relax HARD time preference, expand faculty availability, or check fixed/locked slots.",
                    )
                )
                return _record_infeasible(db, tt, t0, "INSUFFICIENT_VALID_SLOTS", diagnostics)
            model.Add(sum(th_vars_for_a) == rem_lec)

        if rem_tut > 0:
            if len(tut_vars_for_a) < rem_tut:
                diagnostics.append(
                    DiagnosticIssue(
                        error_id="PRE_TUTORIAL_SLOTS",
                        constraint_category="Time Preference / Availability",
                        severity="HARD",
                        subject=sub.code,
                        faculty=fac.name,
                        section=sec.name,
                        room=None,
                        day_period=None,
                        source_data="subjects.time_preference / faculty.availability_matrix",
                        explanation=f"{sec.name} / {sub.code} needs {rem_tut} tutorial periods, but only {len(tut_vars_for_a)} valid slots exist.",
                        suggested_correction="Relax HARD time preference or expand faculty availability.",
                    )
                )
                return _record_infeasible(db, tt, t0, "INSUFFICIENT_VALID_SLOTS", diagnostics)
            model.Add(sum(tut_vars_for_a) == rem_tut)

        # H13: Daily subject cap (if consecutive double disallowed, max 1 theory per day unless weekly > days)
        working_day_count = max(1, len(sec.working_days or []))
        if not a.allow_consecutive_double and rem_lec <= working_day_count:
            for d, day_vs in th_vars_by_day.items():
                if day_vs:
                    model.Add(sum(day_vs) <= 1)
        elif sub.preferred_max_daily_hours:
            for d, day_vs in th_vars_by_day.items():
                if day_vs:
                    model.Add(sum(day_vs) <= sub.preferred_max_daily_hours)

        # Consecutive Lab Blocks (H8 + H14)
        if rem_lab_blocks > 0:
            lab_vars_for_a: list[cp_model.IntVar] = []
            need_support = bool(sub.requires_supporting_faculty or a.supporting_faculty_id)
            for d in (sec.working_days or []):
                for p0 in range(0, sec.periods_per_day - blk + 1):
                    window = list(range(p0, p0 + blk))
                    # Do not straddle lunch break if configured
                    if lunch_after_p is not None and any(p <= lunch_after_p < p + 1 for p in window[:-1]):
                        continue
                    if any((sec.id, d, p) in locked_sec_dp or (d, p) in fixed_blocked[sec.id] for p in window):
                        continue
                    if any(
                        (fac.id, d, p) in external_busy_faculty
                        or (fac.id, d, p) in locked_fac_dp
                        or (d < len(fac_matrix) and p < len(fac_matrix[d]) and not fac_matrix[d][p])
                        for p in window
                    ):
                        continue
                    if not all(_is_period_allowed_by_pref(d, p, time_pref, pref_mode, sub.restricted_periods_json, sub.fixed_slots_json) for p in window):
                        continue

                    # Supporting faculty candidates for this block
                    sup_candidates: list[Faculty] = []
                    if need_support:
                        if a.supporting_faculty_id:
                            sf = all_faculty.get(a.supporting_faculty_id)
                            if sf and sf.id != fac.id:
                                sup_m = sf.availability_matrix or [[True] * 7 for _ in range(6)]
                                if all(
                                    (sf.id, d, p) not in external_busy_faculty
                                    and (sf.id, d, p) not in locked_fac_dp
                                    and (d >= len(sup_m) or p >= len(sup_m[d]) or sup_m[d][p])
                                    for p in window
                                ):
                                    sup_candidates.append(sf)
                        else:
                            for sf in all_faculty.values():
                                if sf.id == fac.id or not sf.eligible_lab_support:
                                    continue
                                sup_m = sf.availability_matrix or [[True] * 7 for _ in range(6)]
                                if all(
                                    (sf.id, d, p) not in external_busy_faculty
                                    and (sf.id, d, p) not in locked_fac_dp
                                    and (d >= len(sup_m) or p >= len(sup_m[d]) or sup_m[d][p])
                                    for p in window
                                ):
                                    sup_candidates.append(sf)
                        if not sup_candidates:
                            continue

                    # Lab rooms for full consecutive block
                    avail_labs = []
                    if use_rooms:
                        avail_labs = [
                            rm for rm in lab_rooms
                            if all((rm.id, d, p) not in external_busy_rooms and (rm.id, d, p) not in locked_room_dp for p in window)
                        ]
                        if not avail_labs:
                            continue

                    yv = model.NewBoolVar(f"lab_{a.id}_{d}_{p0}")
                    y_lab[(a.id, d, p0)] = yv
                    lab_vars_for_a.append(yv)

                    for p in window:
                        sec_slot_terms[(sec.id, d, p)].append(yv)
                        fac_slot_terms[(fac.id, d, p)].append(yv)

                    if need_support:
                        sv_list = []
                        for sf in sup_candidates:
                            sv = model.NewBoolVar(f"sup_{a.id}_{d}_{p0}_{sf.id}")
                            sup_lab[(a.id, d, p0, sf.id)] = sv
                            sv_list.append(sv)
                            for p in window:
                                fac_slot_terms[(sf.id, d, p)].append(sv)
                        model.Add(sum(sv_list) == yv)

                    if use_rooms:
                        rv_list = []
                        for rm in avail_labs:
                            rv = model.NewBoolVar(f"r_lab_{a.id}_{d}_{p0}_{rm.id}")
                            r_assign[(a.id, "LAB", d, p0, rm.id)] = rv
                            rv_list.append(rv)
                            for p in window:
                                room_slot_terms[(rm.id, d, p)].append(rv)
                        model.Add(sum(rv_list) == yv)

            if len(lab_vars_for_a) < rem_lab_blocks:
                diagnostics.append(
                    DiagnosticIssue(
                        error_id="PRE_LAB_BLOCK",
                        constraint_category="Laboratory / Supporting Faculty",
                        severity="HARD",
                        subject=sub.code,
                        faculty=fac.name,
                        section=sec.name,
                        room=None,
                        day_period=None,
                        source_data="subjects.practical_block_size / rooms / supporting_faculty",
                        explanation=(
                            f"{sec.name} / {sub.code} requires {rem_lab_blocks} consecutive lab block(s) of {blk} periods, "
                            f"but only {len(lab_vars_for_a)} valid windows exist (after checking lunch split, availability, labs, and supporting faculty)."
                        ),
                        suggested_correction="Verify available LABORATORY rooms, expand faculty/supporting faculty availability, or check time preferences.",
                    )
                )
                return _record_infeasible(db, tt, t0, "LAB_BLOCK_CANNOT_FIT", diagnostics)
            model.Add(sum(lab_vars_for_a) == rem_lab_blocks)

    # 7. Hard Clash Constraints (H1, H2, H3, H4)
    for (sec_id, d, p), terms in sec_slot_terms.items():
        if len(terms) > 1:
            model.Add(sum(terms) <= 1)

    # H2 subgroup <-> parent section mutual exclusion
    for sec_id, sec in sec_map.items():
        if sec.parent_section_id and sec.parent_section_id in sec_map:
            for d in (sec.working_days or []):
                for p in range(sec.periods_per_day):
                    child_t = sec_slot_terms.get((sec_id, d, p), [])
                    parent_t = sec_slot_terms.get((sec.parent_section_id, d, p), [])
                    if child_t and parent_t:
                        model.Add(sum(child_t) + sum(parent_t) <= 1)

    for (fac_id, d, p), terms in fac_slot_terms.items():
        if len(terms) > 1:
            model.Add(sum(terms) <= 1)

    for (rm_id, d, p), terms in room_slot_terms.items():
        if len(terms) > 1:
            model.Add(sum(terms) <= 1)

    # 8. H10: Faculty max consecutive periods & max weekly regular teaching hours
    fac_regular_terms: dict[str, list[cp_model.IntVar]] = defaultdict(list)
    fac_day_active: dict[tuple[str, int, int], cp_model.IntVar] = {}

    for (a_id, d, p), v in x_th.items():
        a = next(x for x in assignments if x.id == a_id)
        fac_regular_terms[a.faculty_id].append(v)
    for (a_id, d, p), v in x_tut.items():
        a = next(x for x in assignments if x.id == a_id)
        fac_regular_terms[a.faculty_id].append(v)
    for (a_id, d, p0), v in y_lab.items():
        a = next(x for x in assignments if x.id == a_id)
        blk = resolved_map[a_id].practical_block_size
        for _ in range(blk):
            fac_regular_terms[a.faculty_id].append(v)
    for lsl in locked_slots:
        if not lsl.is_fixed_activity:
            fac_regular_terms[lsl.faculty_id].append(model.NewConstant(1))

    for fac_id, terms in fac_regular_terms.items():
        fac = all_faculty[fac_id]
        model.Add(sum(terms) <= fac.max_weekly_hours)

    # Consecutive periods window constraint per faculty per day (teaching + support)
    max_days = 6
    max_p = max((s.periods_per_day for s in target_sections), default=7)
    for fac_id, fac in all_faculty.items():
        k = fac.max_consecutive_periods
        for d in range(max_days):
            day_indicators: list[Optional[cp_model.IntVar]] = []
            for p in range(max_p):
                terms = fac_slot_terms.get((fac_id, d, p), [])
                if terms:
                    ind = model.NewBoolVar(f"fbusy_{fac_id}_{d}_{p}")
                    model.Add(sum(terms) == ind)
                    day_indicators.append(ind)
                    fac_day_active[(fac_id, d, p)] = ind
                else:
                    day_indicators.append(None)
            # For every window of k+1 consecutive periods, sum <= k
            for p0 in range(0, max_p - k):
                win_vars = [day_indicators[p0 + i] for i in range(k + 1) if day_indicators[p0 + i] is not None]
                if len(win_vars) > k:
                    model.Add(sum(win_vars) <= k)

    # 9. Configurable Multi-Objective Optimization
    w = req.weights
    obj_terms: list[Any] = []

    # (a) Minimize student schedule gaps (excluding lunch/fixed breaks)
    if w.minimize_student_gaps > 0:
        for sec in target_sections:
            for d in (sec.working_days or []):
                ps = list(range(sec.periods_per_day))
                occ: list[cp_model.IntVar] = []
                for p in ps:
                    terms = sec_slot_terms.get((sec.id, d, p), [])
                    ov = model.NewBoolVar(f"socc_{sec.id}_{d}_{p}")
                    if terms:
                        model.Add(sum(terms) == ov)
                    else:
                        model.Add(ov == 0)
                    occ.append(ov)

                # prefix_has[p] = 1 iff exists q <= p with occ[q]==1
                # suffix_has[p] = 1 iff exists q >= p with occ[q]==1
                prefix: list[cp_model.IntVar] = []
                suffix: list[cp_model.IntVar] = [None] * len(ps)  # type: ignore
                for i in range(len(ps)):
                    pv = model.NewBoolVar(f"pre_{sec.id}_{d}_{i}")
                    if i == 0:
                        model.Add(pv == occ[0])
                    else:
                        model.AddMaxEquality(pv, [prefix[i - 1], occ[i]])
                    prefix.append(pv)

                for i in range(len(ps) - 1, -1, -1):
                    sv = model.NewBoolVar(f"suf_{sec.id}_{d}_{i}")
                    if i == len(ps) - 1:
                        model.Add(sv == occ[i])
                    else:
                        model.AddMaxEquality(sv, [suffix[i + 1], occ[i]])
                    suffix[i] = sv

                for i, p in enumerate(ps):
                    if (d, p) in fixed_blocked[sec.id]:
                        continue
                    gap = model.NewBoolVar(f"sgap_{sec.id}_{d}_{p}")
                    model.Add(gap >= prefix[i] + suffix[i] - 1 - occ[i])
                    obj_terms.append(-w.minimize_student_gaps * gap)

    # (b) Soft subject time preferences
    if w.subject_time_preferences > 0:
        for a in assignments:
            sub = all_subjects[a.subject_id]
            time_pref = a.time_preference or sub.time_preference or "NONE"
            for d in (sec_map[a.section_id].working_days or []):
                for p in range(sec_map[a.section_id].periods_per_day):
                    if _is_soft_preferred(p, time_pref, sub.preferred_periods_json):
                        if (a.id, d, p) in x_th:
                            obj_terms.append(w.subject_time_preferences * x_th[(a.id, d, p)])
                        if (a.id, d, p) in x_tut:
                            obj_terms.append(w.subject_time_preferences * x_tut[(a.id, d, p)])
                for p0 in range(sec_map[a.section_id].periods_per_day):
                    if (a.id, d, p0) in y_lab:
                        blk = resolved_map[a.id].practical_block_size
                        if all(_is_soft_preferred(p0 + i, time_pref, sub.preferred_periods_json) for i in range(blk)):
                            obj_terms.append(w.subject_time_preferences * y_lab[(a.id, d, p0)])

    # (c) Room stability & utilization (prefer section default_room_id)
    if w.room_utilization > 0:
        for (a_id, kind, d, p, rm_id), rv in r_assign.items():
            a = next(x for x in assignments if x.id == a_id)
            sec = sec_map[a.section_id]
            if sec.default_room_id and rm_id == sec.default_room_id and kind in ("THEORY", "TUTORIAL"):
                obj_terms.append(w.room_utilization * rv)

    # (d) Faculty workload balance across days & minimizing fragmented faculty gaps
    if w.faculty_workload_balance > 0 or w.faculty_utilization > 0:
        weight_bal = max(1, (w.faculty_workload_balance + w.faculty_utilization) // 2)
        for fac_id in fac_regular_terms:
            daily_loads: list[cp_model.IntVar] = []
            for d in range(max_days):
                d_terms = [fac_day_active[(fac_id, d, p)] for p in range(max_p) if (fac_id, d, p) in fac_day_active]
                if d_terms:
                    dl = model.NewIntVar(0, max_p, f"fdl_{fac_id}_{d}")
                    model.Add(dl == sum(d_terms))
                    daily_loads.append(dl)
            if len(daily_loads) >= 2:
                max_dl = model.NewIntVar(0, max_p, f"fmaxdl_{fac_id}")
                model.AddMaxEquality(max_dl, daily_loads)
                obj_terms.append(-weight_bal * max_dl)

    if obj_terms:
        model.Maximize(sum(obj_terms))

    # 10. Solve with CP-SAT
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = req.max_time_seconds
    solver.parameters.num_search_workers = 4

    status_code = solver.Solve(model)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    status_map = {
        cp_model.OPTIMAL: "OPTIMAL",
        cp_model.FEASIBLE: "FEASIBLE",
        cp_model.INFEASIBLE: "INFEASIBLE",
        cp_model.MODEL_INVALID: "INFEASIBLE",
        cp_model.UNKNOWN: "UNKNOWN",
    }
    solver_status = status_map.get(status_code, "UNKNOWN")

    if solver_status in ("OPTIMAL", "FEASIBLE"):
        # Persist locked slots + newly solved slots
        new_slots: list[TimetableSlot] = []
        for lsl in locked_slots:
            new_slots.append(
                TimetableSlot(
                    id=new_uuid(),
                    timetable_id=tt.id,
                    section_id=lsl.section_id,
                    faculty_id=lsl.faculty_id,
                    subject_id=lsl.subject_id,
                    day_of_week=lsl.day_of_week,
                    period_index=lsl.period_index,
                    room_id=lsl.room_id,
                    supporting_faculty_id=lsl.supporting_faculty_id,
                    session_type=lsl.session_type,
                    is_locked=True,
                    lock_scope=lsl.lock_scope or "CELL",
                    is_fixed_activity=lsl.is_fixed_activity,
                    activity_label=lsl.activity_label,
                )
            )

        def _chosen_room(a_id: str, kind: str, d: int, p: int) -> Optional[str]:
            for (ra, rk, rd, rp, rm_id), rv in r_assign.items():
                if ra == a_id and rk == kind and rd == d and rp == p and solver.Value(rv) == 1:
                    return rm_id
            return None

        def _chosen_support(a_id: str, d: int, p0: int) -> Optional[str]:
            for (sa, sd, sp0, sf_id), sv in sup_lab.items():
                if sa == a_id and sd == d and sp0 == p0 and solver.Value(sv) == 1:
                    return sf_id
            return None

        asg_lookup = {a.id: a for a in assignments}
        for (a_id, d, p), v in x_th.items():
            if solver.Value(v) == 1:
                a = asg_lookup[a_id]
                new_slots.append(
                    TimetableSlot(
                        id=new_uuid(),
                        timetable_id=tt.id,
                        section_id=a.section_id,
                        faculty_id=a.faculty_id,
                        subject_id=a.subject_id,
                        day_of_week=d,
                        period_index=p,
                        room_id=_chosen_room(a_id, "THEORY", d, p),
                        session_type="THEORY",
                    )
                )

        for (a_id, d, p), v in x_tut.items():
            if solver.Value(v) == 1:
                a = asg_lookup[a_id]
                new_slots.append(
                    TimetableSlot(
                        id=new_uuid(),
                        timetable_id=tt.id,
                        section_id=a.section_id,
                        faculty_id=a.faculty_id,
                        subject_id=a.subject_id,
                        day_of_week=d,
                        period_index=p,
                        room_id=_chosen_room(a_id, "TUTORIAL", d, p),
                        session_type="TUTORIAL",
                    )
                )

        for (a_id, d, p0), v in y_lab.items():
            if solver.Value(v) == 1:
                a = asg_lookup[a_id]
                blk = resolved_map[a_id].practical_block_size
                rm_id = _chosen_room(a_id, "LAB", d, p0)
                sf_id = _chosen_support(a_id, d, p0)
                for p in range(p0, p0 + blk):
                    new_slots.append(
                        TimetableSlot(
                            id=new_uuid(),
                            timetable_id=tt.id,
                            section_id=a.section_id,
                            faculty_id=a.faculty_id,
                            subject_id=a.subject_id,
                            day_of_week=d,
                            period_index=p,
                            room_id=rm_id,
                            supporting_faculty_id=sf_id,
                            session_type="LAB",
                        )
                    )

        db.add_all(new_slots)
        tt.status = "GENERATED"
        tt.solver_status = solver_status
        tt.execution_time_ms = elapsed_ms
        tt.objective_score = float(solver.ObjectiveValue()) if obj_terms else 0.0
        db.commit()

        validation = validate_timetable(db, tt.id)
        return {
            "timetable_id": tt.id,
            "status": tt.status,
            "solver_status": solver_status,
            "execution_time_ms": round(elapsed_ms, 2),
            "objective_score": tt.objective_score,
            "slots_created": len(new_slots),
            "validation": validation,
            "diagnostics": [],
        }

    # Solver proved INFEASIBLE or timed out (UNKNOWN) without fabricating single cause
    if solver_status == "INFEASIBLE":
        diagnostics.append(
            DiagnosticIssue(
                error_id="SOLVER_GLOBAL_INFEASIBLE",
                constraint_category="Global Constraint Interaction",
                severity="HARD",
                subject=None,
                faculty=None,
                section=None,
                room=None,
                day_period=None,
                source_data="Global CP-SAT Model",
                explanation=(
                    "Individual entity counts passed pre-checks, but the combined simultaneous scheduling constraints "
                    "(faculty clashes, room availability, consecutive period limits, lab blocks, and locked/fixed slots) "
                    "have no feasible simultaneous assignment."
                ),
                suggested_correction=(
                    "Review overlapping faculty assignments across sections, relax HARD subject time preferences, "
                    "add classroom/lab capacity, or unlock restrictive periods."
                ),
            )
        )
    else:
        diagnostics.append(
            DiagnosticIssue(
                error_id="SOLVER_TIMEOUT_UNKNOWN",
                constraint_category="Solver Timeout",
                severity="WARNING",
                subject=None,
                faculty=None,
                section=None,
                room=None,
                day_period=None,
                source_data="CP-SAT Time Limit",
                explanation=f"Solver reached {req.max_time_seconds}s limit without finding a feasible schedule (status UNKNOWN).",
                suggested_correction="Increase max_time_seconds or simplify simultaneous constraints.",
            )
        )

    return _record_infeasible(db, tt, t0, solver_status, diagnostics, solver_status=solver_status)


def _record_infeasible(
    db: Session,
    tt: Timetable,
    t0: float,
    bottleneck_type: str,
    diagnostics: list[DiagnosticIssue],
    solver_status: str = "INFEASIBLE",
) -> dict[str, Any]:
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    tt.status = "INFEASIBLE" if solver_status == "INFEASIBLE" else "TIMEOUT"
    tt.solver_status = solver_status
    tt.execution_time_ms = elapsed_ms

    payload = [d.to_dict() for d in diagnostics]
    rep = InfeasibilityReport(
        id=new_uuid(),
        timetable_id=tt.id,
        bottleneck_type=bottleneck_type,
        diagnostic_payload={"issues": payload},
    )
    db.add(rep)
    db.commit()

    return {
        "timetable_id": tt.id,
        "status": tt.status,
        "solver_status": solver_status,
        "execution_time_ms": round(elapsed_ms, 2),
        "objective_score": None,
        "slots_created": 0,
        "validation": None,
        "diagnostics": payload,
    }

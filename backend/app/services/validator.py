from collections import defaultdict
from typing import Any
from sqlalchemy.orm import Session
from backend.app.db.models import (
    Faculty,
    FixedActivity,
    LTPCConversionRule,
    Room,
    Section,
    SectionSubjectAssignment,
    Subject,
    Timetable,
    TimetableSlot,
)
from backend.app.services.ltpc import resolve_assignment_sessions


def validate_timetable(db: Session, timetable_id: str) -> dict[str, Any]:
    """
    Independently validates every hard constraint (H1-H15), soft preference warnings,
    student schedule continuity gaps, and faculty utilization metrics for a timetable.
    """
    tt = db.query(Timetable).filter_by(id=timetable_id).first()
    if not tt:
        raise ValueError(f"Timetable '{timetable_id}' not found.")

    slots = db.query(TimetableSlot).filter_by(timetable_id=timetable_id).all()
    sections = {s.id: s for s in db.query(Section).all()}
    faculty_map = {f.id: f for f in db.query(Faculty).all()}
    subjects = {sub.id: sub for sub in db.query(Subject).all()}
    rooms = {r.id: r for r in db.query(Room).all()}
    fixed_activities = db.query(FixedActivity).all()
    default_rule = db.query(LTPCConversionRule).filter_by(is_default=True).first()
    assignments = db.query(SectionSubjectAssignment).all()

    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    def add_err(code: str, category: str, message: str, **ctx):
        errors.append({"code": code, "category": category, "severity": "HARD", "message": message, **ctx})

    def add_warn(code: str, category: str, message: str, **ctx):
        warnings.append({"code": code, "category": category, "severity": "SOFT", "message": message, **ctx})

    # Trackers for clash checks
    sec_slot_map: dict[tuple[str, int, int], list[TimetableSlot]] = defaultdict(list)
    fac_slot_map: dict[tuple[str, int, int], list[TimetableSlot]] = defaultdict(list)
    room_slot_map: dict[tuple[str, int, int], list[TimetableSlot]] = defaultdict(list)
    sec_sub_counts: dict[tuple[str, str], int] = defaultdict(int)
    sec_sub_type_counts: dict[tuple[str, str, str], int] = defaultdict(int)
    fac_weekly_regular_hours: dict[str, int] = defaultdict(int)
    fac_support_hours: dict[str, int] = defaultdict(int)
    fac_day_periods: dict[tuple[str, int], list[int]] = defaultdict(list)

    for sl in slots:
        sec = sections.get(sl.section_id)
        fac = faculty_map.get(sl.faculty_id)
        sub = subjects.get(sl.subject_id)
        room = rooms.get(sl.room_id) if sl.room_id else None

        if not sec or not fac or not sub:
            add_err("H0_MISSING_REF", "Data Integrity", "Slot references missing section, faculty, or subject.", slot_id=sl.id)
            continue

        # H15: Valid working time
        if sl.day_of_week not in (sec.working_days or []):
            add_err("H15_WORKING_DAY", "Working Time", f"{sec.name} does not operate on day {sl.day_of_week}.", slot_id=sl.id, section=sec.name)
        if sl.period_index < 0 or sl.period_index >= sec.periods_per_day:
            add_err("H15_PERIOD_RANGE", "Working Time", f"Period {sl.period_index} out of range for {sec.name}.", slot_id=sl.id, section=sec.name)

        # H9: Fixed activity clash
        if not sl.is_fixed_activity:
            for fa in fixed_activities:
                if (fa.section_id is None or fa.section_id == sl.section_id) and fa.day_of_week == sl.day_of_week and fa.period_index == sl.period_index:
                    add_err("H9_FIXED_ACTIVITY", "Fixed Activity", f"Slot overlaps fixed activity '{fa.label}' for {sec.name}.", slot_id=sl.id, day=sl.day_of_week, period=sl.period_index)

        # H6: Faculty availability
        if not sl.is_fixed_activity:
            matrix = fac.availability_matrix or []
            if sl.day_of_week < len(matrix) and sl.period_index < len(matrix[sl.day_of_week]):
                if not matrix[sl.day_of_week][sl.period_index]:
                    add_err("H6_FACULTY_UNAVAILABLE", "Faculty Availability", f"{fac.name} is unavailable at day {sl.day_of_week}, period {sl.period_index}.", slot_id=sl.id, faculty=fac.name)

        # H5: Room capacity & type
        if room:
            if room.capacity < sec.student_strength:
                add_err("H5_ROOM_CAPACITY", "Capacity", f"Room {room.code} (cap {room.capacity}) < {sec.name} strength ({sec.student_strength}).", slot_id=sl.id, room=room.code)
            if sl.session_type == "LAB" and room.room_type != "LABORATORY":
                add_err("H4_LAB_ROOM_TYPE", "Laboratory", f"LAB session scheduled in non-lab room {room.code}.", slot_id=sl.id, room=room.code)

        # H14: Supporting faculty check
        if sl.supporting_faculty_id:
            if sl.supporting_faculty_id == sl.faculty_id:
                add_err("H14_SUPPORT_SAME", "Supporting Faculty", f"{fac.name} cannot be both primary and supporting faculty.", slot_id=sl.id)
            sup = faculty_map.get(sl.supporting_faculty_id)
            if sup:
                sup_m = sup.availability_matrix or []
                if sl.day_of_week < len(sup_m) and sl.period_index < len(sup_m[sl.day_of_week]) and not sup_m[sl.day_of_week][sl.period_index]:
                    add_err("H14_SUPPORT_UNAVAILABLE", "Supporting Faculty", f"Supporting faculty {sup.name} is unavailable at day {sl.day_of_week}, period {sl.period_index}.", slot_id=sl.id)
                fac_slot_map[(sup.id, sl.day_of_week, sl.period_index)].append(sl)
                fac_support_hours[sup.id] += 1

        sec_slot_map[(sl.section_id, sl.day_of_week, sl.period_index)].append(sl)
        fac_slot_map[(sl.faculty_id, sl.day_of_week, sl.period_index)].append(sl)
        if sl.room_id:
            room_slot_map[(sl.room_id, sl.day_of_week, sl.period_index)].append(sl)

        if not sl.is_fixed_activity:
            sec_sub_counts[(sl.section_id, sl.subject_id)] += 1
            sec_sub_type_counts[(sl.section_id, sl.subject_id, sl.session_type)] += 1
            fac_weekly_regular_hours[sl.faculty_id] += 1
            fac_day_periods[(sl.faculty_id, sl.day_of_week)].append(sl.period_index)

        # Subject time preference check (HARD vs SOFT)
        if not sl.is_fixed_activity and sub.time_preference in ("MORNING", "AFTERNOON", "RESTRICTED"):
            violated = False
            if sub.time_preference == "MORNING" and sl.period_index >= 4:
                violated = True
            elif sub.time_preference == "AFTERNOON" and sl.period_index < 4:
                violated = True
            elif sub.time_preference == "RESTRICTED" and sl.period_index in (sub.restricted_periods_json or []):
                violated = True
            if violated:
                if sub.preference_mode == "HARD":
                    add_err("H_TIME_PREF", "Subject Time Preference", f"{sub.code} violated HARD {sub.time_preference} preference at day {sl.day_of_week} period {sl.period_index}.", slot_id=sl.id)
                else:
                    add_warn("S_TIME_PREF", "Subject Time Preference", f"{sub.code} placed outside SOFT {sub.time_preference} preference at day {sl.day_of_week} period {sl.period_index}.", slot_id=sl.id)

    # H1, H2, H3, H4: Clash checks
    for (sec_id, d, p), group in sec_slot_map.items():
        if len(group) > 1:
            add_err("H2_SECTION_CLASH", "Student Conflict", f"Section {sections[sec_id].name} has {len(group)} overlapping classes at day {d}, period {p}.", section=sections[sec_id].name, day=d, period=p)

    # Check parent/subgroup overlaps
    for sec_id, sec in sections.items():
        if sec.parent_section_id and sec.parent_section_id in sections:
            for d in (sec.working_days or []):
                for p in range(sec.periods_per_day):
                    if (sec_id, d, p) in sec_slot_map and (sec.parent_section_id, d, p) in sec_slot_map:
                        add_err("H2_GROUP_CLASH", "Student Group Conflict", f"Group {sec.name} overlaps parent {sections[sec.parent_section_id].name} at day {d}, period {p}.", day=d, period=p)

    for (fac_id, d, p), group in fac_slot_map.items():
        if len(group) > 1:
            add_err("H1_FACULTY_CLASH", "Faculty Conflict", f"{faculty_map[fac_id].name} has {len(group)} simultaneous assignments (teaching/support) at day {d}, period {p}.", faculty=faculty_map[fac_id].name, day=d, period=p)

    for (room_id, d, p), group in room_slot_map.items():
        if len(group) > 1:
            r = rooms[room_id]
            code = "H4_LAB_CLASH" if r.room_type == "LABORATORY" else "H3_ROOM_CLASH"
            add_err(code, "Room Conflict", f"Room {r.code} double-booked at day {d}, period {p}.", room=r.code, day=d, period=p)

    # H10: Faculty max weekly hours & max consecutive periods
    for fac_id, hrs in fac_weekly_regular_hours.items():
        fac = faculty_map[fac_id]
        if hrs > fac.max_weekly_hours:
            add_err("H10_MAX_WEEKLY_HOURS", "Faculty Workload", f"{fac.name} scheduled for {hrs} regular hours > max {fac.max_weekly_hours}.", faculty=fac.name)

    for (fac_id, d), periods in fac_day_periods.items():
        fac = faculty_map[fac_id]
        sorted_p = sorted(set(periods))
        streak = 1
        for i in range(1, len(sorted_p)):
            if sorted_p[i] == sorted_p[i - 1] + 1:
                streak += 1
                if streak > fac.max_consecutive_periods:
                    add_err("H10_MAX_CONSECUTIVE", "Faculty Workload", f"{fac.name} exceeds max consecutive periods ({fac.max_consecutive_periods}) on day {d}.", faculty=fac.name, day=d)
                    break
            else:
                streak = 1

    # H7 & H12: Assignment / LTPC completion for sections present in this timetable
    scheduled_section_ids = {sl.section_id for sl in slots}
    for asg in assignments:
        if asg.section_id not in scheduled_section_ids:
            continue
        sub = subjects.get(asg.subject_id)
        sec = sections.get(asg.section_id)
        if not sub or not sec:
            continue
        resolved = resolve_assignment_sessions(asg, sub, default_rule)
        actual_total = sec_sub_counts.get((asg.section_id, asg.subject_id), 0)
        if actual_total != resolved.total_scheduled_periods:
            add_err(
                "H12_SUBJECT_COMPLETION",
                "LTPC Completion",
                f"{sec.name} / {sub.code}: scheduled {actual_total} periods, required {resolved.total_scheduled_periods}.",
                section=sec.name,
                subject=sub.code,
            )

    # H8: Consecutive lab block verification
    lab_slots_by_group: dict[tuple[str, str, int], list[int]] = defaultdict(list)
    for sl in slots:
        if sl.session_type == "LAB":
            lab_slots_by_group[(sl.section_id, sl.subject_id, sl.day_of_week)].append(sl.period_index)
    for (sec_id, sub_id, d), p_list in lab_slots_by_group.items():
        p_sorted = sorted(p_list)
        sub = subjects.get(sub_id)
        blk = sub.practical_block_size if sub else 2
        if blk > 1 and (len(p_sorted) % blk != 0 or any(p_sorted[i + 1] != p_sorted[i] + 1 for i in range(0, len(p_sorted), blk) if i + 1 < len(p_sorted))):
            add_err("H8_LAB_CONSECUTIVE", "Laboratory Block", f"Lab periods for {sections[sec_id].name} / {sub.code if sub else sub_id} on day {d} are not consecutive blocks of {blk}: {p_sorted}.", day=d)

    # Student schedule continuity gaps
    total_student_gaps = 0
    section_gap_details: list[dict[str, Any]] = []
    for sec_id in scheduled_section_ids:
        sec = sections[sec_id]
        sec_gaps = 0
        for d in (sec.working_days or []):
            day_ps = sorted(sl.period_index for sl in slots if sl.section_id == sec_id and sl.day_of_week == d)
            if len(day_ps) >= 2:
                span = day_ps[-1] - day_ps[0] + 1
                gaps = span - len(day_ps)
                sec_gaps += gaps
        total_student_gaps += sec_gaps
        if sec_gaps > 0:
            section_gap_details.append({"section": sec.name, "gaps": sec_gaps})
            add_warn("S_STUDENT_GAPS", "Schedule Continuity", f"{sec.name} has {sec_gaps} idle gap period(s) across the week.", section=sec.name, gaps=sec_gaps)

    is_valid = len(errors) == 0
    return {
        "timetable_id": timetable_id,
        "is_valid": is_valid,
        "publishable": is_valid,
        "hard_error_count": len(errors),
        "soft_warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "total_slots": len(slots),
        "total_student_gaps": total_student_gaps,
        "section_gap_details": section_gap_details,
    }


def compute_faculty_utilization(db: Session, timetable_id: str) -> list[dict[str, Any]]:
    """
    Computes detailed per-faculty utilization, strictly separating regular teaching periods
    (lecture, tutorial, primary practical) from supporting lab hours, unavailable periods,
    and true free hours.
    """
    slots = db.query(TimetableSlot).filter_by(timetable_id=timetable_id).all()
    faculty_list = db.query(Faculty).order_by(Faculty.name).all()
    sections = {s.id: s for s in db.query(Section).all()}
    max_day = max((max(s.working_days or [4]) for s in sections.values()), default=5)
    working_day_count = max_day + 1
    periods_per_day = max((s.periods_per_day for s in sections.values()), default=7)
    total_grid_periods = working_day_count * periods_per_day

    report: list[dict[str, Any]] = []
    for fac in faculty_list:
        matrix = fac.availability_matrix or [[True] * periods_per_day for _ in range(working_day_count)]
        available_periods = 0
        unavailable_periods = 0
        for d in range(working_day_count):
            for p in range(periods_per_day):
                if d < len(matrix) and p < len(matrix[d]) and matrix[d][p]:
                    available_periods += 1
                else:
                    unavailable_periods += 1

        reg_slots = [sl for sl in slots if sl.faculty_id == fac.id and not sl.is_fixed_activity]
        sup_slots = [sl for sl in slots if sl.supporting_faculty_id == fac.id and not sl.is_fixed_activity]

        lecture_workload = sum(1 for sl in reg_slots if sl.session_type == "THEORY")
        tutorial_workload = sum(1 for sl in reg_slots if sl.session_type == "TUTORIAL")
        practical_workload = sum(1 for sl in reg_slots if sl.session_type == "LAB")
        weekly_teaching_periods = len(reg_slots)
        supporting_lab_periods = len(sup_slots)

        daily_counts = {str(d): 0 for d in range(working_day_count)}
        for sl in reg_slots:
            daily_counts[str(sl.day_of_week)] = daily_counts.get(str(sl.day_of_week), 0) + 1

        occupied_available = len({(sl.day_of_week, sl.period_index) for sl in reg_slots + sup_slots})
        free_hours = max(0, available_periods - occupied_available)
        utilization_pct = round((weekly_teaching_periods / available_periods) * 100, 1) if available_periods > 0 else 0.0
        cap_utilization_pct = round((weekly_teaching_periods / fac.max_weekly_hours) * 100, 1) if fac.max_weekly_hours > 0 else 0.0

        report.append(
            {
                "faculty_id": fac.id,
                "name": fac.name,
                "email": fac.email,
                "department": fac.department,
                "max_weekly_hours": fac.max_weekly_hours,
                "max_consecutive_periods": fac.max_consecutive_periods,
                "weekly_teaching_periods": weekly_teaching_periods,
                "daily_teaching_periods": daily_counts,
                "lecture_workload": lecture_workload,
                "tutorial_workload": tutorial_workload,
                "practical_workload": practical_workload,
                "supporting_laboratory_assignments": supporting_lab_periods,
                "available_periods": available_periods,
                "free_hours": free_hours,
                "unavailable_periods": unavailable_periods,
                "non_working_periods": max(0, (6 * 7) - total_grid_periods),
                "utilization_of_available_pct": utilization_pct,
                "utilization_of_cap_pct": cap_utilization_pct,
            }
        )
    return report

import io
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from sqlalchemy.orm import Session

from backend.app.db.models import Faculty, Room, Section, Subject, TimeSlotConfig, Timetable, TimetableSlot
from backend.app.services.validator import compute_faculty_utilization, validate_timetable


DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def export_timetable_excel(db: Session, timetable_id: str) -> bytes:
    tt = db.query(Timetable).filter_by(id=timetable_id).first()
    if not tt:
        raise ValueError("Timetable not found.")

    slots = db.query(TimetableSlot).filter_by(timetable_id=timetable_id).all()
    sections = {s.id: s for s in db.query(Section).order_by(Section.name).all()}
    faculty_map = {f.id: f for f in db.query(Faculty).order_by(Faculty.name).all()}
    subjects = {sub.id: sub for sub in db.query(Subject).all()}
    rooms = {r.id: r for r in db.query(Room).all()}
    ts_cfg = db.query(TimeSlotConfig).filter_by(is_default=True).first()
    validation = validate_timetable(db, timetable_id)
    utilization = compute_faculty_utilization(db, timetable_id)

    period_labels = []
    if ts_cfg and ts_cfg.period_timings_json:
        period_labels = [f"{p['label']}\n({p['start']}-{p['end']})" for p in ts_cfg.period_timings_json]
    else:
        period_labels = [f"P{i + 1}" for i in range(7)]

    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="15803D", end_color="15803D", fill_type="solid")
    sub_fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    bold_font = Font(bold=True)
    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    wrap_center = Alignment(horizontal="center", vertical="center", wrap_text=True)

    def style_header_row(ws, row_idx: int, col_count: int):
        for c in range(1, col_count + 1):
            cell = ws.cell(row=row_idx, column=c)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = wrap_center
            cell.border = border

    # 1. Sections Sheet
    ws_sec = wb.active
    ws_sec.title = "Sections"
    r_cursor = 1
    active_sec_ids = sorted({sl.section_id for sl in slots}, key=lambda sid: sections[sid].name if sid in sections else sid)
    for sid in active_sec_ids:
        sec = sections[sid]
        ws_sec.cell(row=r_cursor, column=1, value=f"Section: {sec.name} ({sec.category}) | Term: {tt.academic_term} | Status: {tt.approval_status}").font = bold_font
        r_cursor += 1
        ws_sec.cell(row=r_cursor, column=1, value="Day \\ Period")
        for p_idx in range(sec.periods_per_day):
            lbl = period_labels[p_idx] if p_idx < len(period_labels) else f"P{p_idx + 1}"
            ws_sec.cell(row=r_cursor, column=p_idx + 2, value=lbl)
        style_header_row(ws_sec, r_cursor, sec.periods_per_day + 1)
        r_cursor += 1

        sec_grid = {(sl.day_of_week, sl.period_index): sl for sl in slots if sl.section_id == sid}
        for d in (sec.working_days or []):
            ws_sec.cell(row=r_cursor, column=1, value=DAY_NAMES[d]).font = bold_font
            ws_sec.cell(row=r_cursor, column=1).alignment = wrap_center
            ws_sec.cell(row=r_cursor, column=1).border = border
            for p in range(sec.periods_per_day):
                sl = sec_grid.get((d, p))
                cell = ws_sec.cell(row=r_cursor, column=p + 2)
                if sl:
                    sub = subjects.get(sl.subject_id)
                    fac = faculty_map.get(sl.faculty_id)
                    rm = rooms.get(sl.room_id) if sl.room_id else None
                    sup = faculty_map.get(sl.supporting_faculty_id) if sl.supporting_faculty_id else None
                    txt = f"{sub.code if sub else sl.subject_id} [{sl.session_type}]\n{fac.name if fac else ''}"
                    if sup:
                        txt += f"\n+Sup: {sup.name}"
                    if rm:
                        txt += f"\n@{rm.code}"
                    if sl.is_locked:
                        txt += " [LOCKED]"
                    cell.value = txt
                else:
                    cell.value = "—"
                cell.alignment = wrap_center
                cell.border = border
            ws_sec.row_dimensions[r_cursor].height = 46
            r_cursor += 1
        r_cursor += 1

    # 2. Faculty Sheet
    ws_fac = wb.create_sheet("Faculty")
    r_cursor = 1
    for fid, fac in faculty_map.items():
        fac_slots = [sl for sl in slots if sl.faculty_id == fid or sl.supporting_faculty_id == fid]
        if not fac_slots:
            continue
        ws_fac.cell(row=r_cursor, column=1, value=f"Faculty: {fac.name} ({fac.department}) | Max Weekly: {fac.max_weekly_hours}").font = bold_font
        r_cursor += 1
        ws_fac.cell(row=r_cursor, column=1, value="Day \\ Period")
        for p_idx in range(7):
            ws_fac.cell(row=r_cursor, column=p_idx + 2, value=period_labels[p_idx] if p_idx < len(period_labels) else f"P{p_idx + 1}")
        style_header_row(ws_fac, r_cursor, 8)
        r_cursor += 1
        fac_grid = {(sl.day_of_week, sl.period_index): sl for sl in fac_slots}
        for d in range(6):
            ws_fac.cell(row=r_cursor, column=1, value=DAY_NAMES[d]).font = bold_font
            ws_fac.cell(row=r_cursor, column=1).border = border
            for p in range(7):
                sl = fac_grid.get((d, p))
                cell = ws_fac.cell(row=r_cursor, column=p + 2)
                if sl:
                    sec = sections.get(sl.section_id)
                    sub = subjects.get(sl.subject_id)
                    rm = rooms.get(sl.room_id) if sl.room_id else None
                    role_tag = "SUPPORT LAB" if sl.supporting_faculty_id == fid else sl.session_type
                    cell.value = f"{sec.name if sec else ''}\n{sub.code if sub else ''} [{role_tag}]" + (f"\n@{rm.code}" if rm else "")
                else:
                    cell.value = "Free"
                cell.alignment = wrap_center
                cell.border = border
            ws_fac.row_dimensions[r_cursor].height = 42
            r_cursor += 1
        r_cursor += 1

    # 3. Combined Timetable Sheet
    ws_comb = wb.create_sheet("Combined Timetable")
    headers_comb = ["Section", "Day", "Period", "Subject Code", "Subject Name", "Session Type", "Primary Faculty", "Supporting Faculty", "Room", "Locked"]
    for idx, h in enumerate(headers_comb, start=1):
        ws_comb.cell(row=1, column=idx, value=h)
    style_header_row(ws_comb, 1, len(headers_comb))
    for r_i, sl in enumerate(sorted(slots, key=lambda x: (sections[x.section_id].name if x.section_id in sections else "", x.day_of_week, x.period_index)), start=2):
        sec = sections.get(sl.section_id)
        sub = subjects.get(sl.subject_id)
        fac = faculty_map.get(sl.faculty_id)
        sup = faculty_map.get(sl.supporting_faculty_id) if sl.supporting_faculty_id else None
        rm = rooms.get(sl.room_id) if sl.room_id else None
        vals = [
            sec.name if sec else sl.section_id,
            DAY_NAMES[sl.day_of_week],
            f"P{sl.period_index + 1}",
            sub.code if sub else "",
            sub.name if sub else "",
            sl.session_type,
            fac.name if fac else "",
            sup.name if sup else "",
            rm.code if rm else "",
            "Yes" if sl.is_locked else "No",
        ]
        for c_i, val in enumerate(vals, start=1):
            cell = ws_comb.cell(row=r_i, column=c_i, value=val)
            cell.border = border

    # 4. Laboratory Allocation Sheet
    ws_lab = wb.create_sheet("Laboratory Allocation")
    headers_lab = ["Section", "Day", "Period", "Subject", "Lab Room", "Primary Faculty", "Supporting Faculty"]
    for idx, h in enumerate(headers_lab, start=1):
        ws_lab.cell(row=1, column=idx, value=h)
    style_header_row(ws_lab, 1, len(headers_lab))
    lab_slots = [sl for sl in slots if sl.session_type == "LAB"]
    for r_i, sl in enumerate(sorted(lab_slots, key=lambda x: (x.day_of_week, x.period_index)), start=2):
        vals = [
            sections[sl.section_id].name if sl.section_id in sections else "",
            DAY_NAMES[sl.day_of_week],
            f"P{sl.period_index + 1}",
            f"{subjects[sl.subject_id].code} - {subjects[sl.subject_id].name}" if sl.subject_id in subjects else "",
            rooms[sl.room_id].code if sl.room_id and sl.room_id in rooms else "Unassigned",
            faculty_map[sl.faculty_id].name if sl.faculty_id in faculty_map else "",
            faculty_map[sl.supporting_faculty_id].name if sl.supporting_faculty_id and sl.supporting_faculty_id in faculty_map else "None",
        ]
        for c_i, val in enumerate(vals, start=1):
            ws_lab.cell(row=r_i, column=c_i, value=val).border = border

    # 5. Faculty Workload Sheet
    ws_wl = wb.create_sheet("Faculty Workload")
    headers_wl = ["Faculty", "Department", "Weekly Teaching", "Lectures", "Tutorials", "Practicals", "Supporting Lab Hrs (Separate)", "Available Periods", "Free Hours", "Max Weekly Cap", "Utilization %"]
    for idx, h in enumerate(headers_wl, start=1):
        ws_wl.cell(row=1, column=idx, value=h)
    style_header_row(ws_wl, 1, len(headers_wl))
    for r_i, u in enumerate(utilization, start=2):
        vals = [
            u["name"],
            u["department"],
            u["weekly_teaching_periods"],
            u["lecture_workload"],
            u["tutorial_workload"],
            u["practical_workload"],
            u["supporting_laboratory_assignments"],
            u["available_periods"],
            u["free_hours"],
            u["max_weekly_hours"],
            u["utilization_of_available_pct"],
        ]
        for c_i, val in enumerate(vals, start=1):
            ws_wl.cell(row=r_i, column=c_i, value=val).border = border

    # 6. Validation Sheet
    ws_val = wb.create_sheet("Validation")
    ws_val.cell(row=1, column=1, value="Academic Term").font = bold_font
    ws_val.cell(row=1, column=2, value=tt.academic_term)
    ws_val.cell(row=2, column=1, value="Solver Status").font = bold_font
    ws_val.cell(row=2, column=2, value=tt.solver_status or tt.status)
    ws_val.cell(row=3, column=1, value="Approval Status").font = bold_font
    ws_val.cell(row=3, column=2, value=tt.approval_status)
    ws_val.cell(row=4, column=1, value="Publishable (Zero Hard Errors)").font = bold_font
    ws_val.cell(row=4, column=2, value="YES" if validation["publishable"] else "NO")
    ws_val.cell(row=5, column=1, value="Hard Errors").font = bold_font
    ws_val.cell(row=5, column=2, value=validation["hard_error_count"])
    ws_val.cell(row=6, column=1, value="Soft Warnings").font = bold_font
    ws_val.cell(row=6, column=2, value=validation["soft_warning_count"])
    ws_val.cell(row=7, column=1, value="Total Student Idle Gaps").font = bold_font
    ws_val.cell(row=7, column=2, value=validation["total_student_gaps"])

    ws_val.cell(row=9, column=1, value="Severity")
    ws_val.cell(row=9, column=2, value="Code")
    ws_val.cell(row=9, column=3, value="Category")
    ws_val.cell(row=9, column=4, value="Message")
    style_header_row(ws_val, 9, 4)
    all_issues = validation["errors"] + validation["warnings"]
    for idx, iss in enumerate(all_issues, start=10):
        ws_val.cell(row=idx, column=1, value=iss["severity"]).border = border
        ws_val.cell(row=idx, column=2, value=iss["code"]).border = border
        ws_val.cell(row=idx, column=3, value=iss["category"]).border = border
        ws_val.cell(row=idx, column=4, value=iss["message"]).border = border

    for ws in wb.worksheets:
        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 14), 38)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

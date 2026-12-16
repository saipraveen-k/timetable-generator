import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from backend.app.db.models import Faculty, Room, Section, Subject, Timetable, TimetableSlot
from backend.app.services.validator import validate_timetable


DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def export_timetable_pdf(db: Session, timetable_id: str) -> bytes:
    tt = db.query(Timetable).filter_by(id=timetable_id).first()
    if not tt:
        raise ValueError("Timetable not found.")

    slots = db.query(TimetableSlot).filter_by(timetable_id=timetable_id).all()
    sections = {s.id: s for s in db.query(Section).order_by(Section.name).all()}
    faculty_map = {f.id: f for f in db.query(Faculty).all()}
    subjects = {sub.id: sub for sub in db.query(Subject).all()}
    rooms = {r.id: r for r in db.query(Room).all()}
    validation = validate_timetable(db, timetable_id)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), topMargin=24, bottomMargin=24, leftMargin=24, rightMargin=24)
    styles = getSampleStyleSheet()
    elements = []

    active_sec_ids = sorted({sl.section_id for sl in slots}, key=lambda sid: sections[sid].name if sid in sections else sid)
    for idx, sid in enumerate(active_sec_ids):
        sec = sections[sid]
        elements.append(
            Paragraph(
                f"<b>Timetable: {sec.name}</b> ({sec.category}) | Term: {tt.academic_term} | "
                f"Status: {tt.approval_status} | Solver: {tt.solver_status or tt.status}",
                styles["Heading2"],
            )
        )
        elements.append(Spacer(1, 8))

        headers = ["Day"] + [f"P{p + 1}" for p in range(sec.periods_per_day)]
        data = [headers]
        sec_grid = {(sl.day_of_week, sl.period_index): sl for sl in slots if sl.section_id == sid}

        for d in (sec.working_days or []):
            row = [DAY_NAMES[d]]
            for p in range(sec.periods_per_day):
                sl = sec_grid.get((d, p))
                if sl:
                    sub = subjects.get(sl.subject_id)
                    fac = faculty_map.get(sl.faculty_id)
                    rm = rooms.get(sl.room_id) if sl.room_id else None
                    line = f"{sub.code if sub else ''}\n{fac.name if fac else ''}"
                    if sl.session_type == "LAB":
                        line += "\n[LAB]"
                    if rm:
                        line += f" @{rm.code}"
                    row.append(line)
                else:
                    row.append("—")
            data.append(row)

        col_widths = [50] + [100] * sec.periods_per_day
        table = Table(data, colWidths=col_widths)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#15803D")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ]
            )
        )
        elements.append(table)
        elements.append(Spacer(1, 8))
        elements.append(
            Paragraph(
                f"Validation: {'VALID' if validation['is_valid'] else 'INVALID'} | "
                f"Hard Errors: {validation['hard_error_count']} | Student Gaps: {validation['total_student_gaps']}",
                styles["Normal"],
            )
        )
        if idx < len(active_sec_ids) - 1:
            elements.append(PageBreak())

    doc.build(elements)
    return buf.getvalue()

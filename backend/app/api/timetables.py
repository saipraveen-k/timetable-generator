from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from backend.app.core.roles import UserRole, get_current_role, require_permission
from backend.app.db.models import (
    Faculty,
    FacultyAvailability,
    InfeasibilityReport,
    Room,
    Section,
    SectionSubjectAssignment,
    Subject,
    Timetable,
    TimetableEditLog,
    TimetableSlot,
    new_uuid,
)
from backend.app.db.session import get_db
from backend.app.schemas.domain import (
    ApprovalActionRequest,
    GenerateTimetableRequest,
    LockToggleRequest,
    ManualSlotUpdateRequest,
    ReadinessRequest,
)
from backend.app.services.editor import (
    check_generation_readiness,
    toggle_lock,
    undo_last_edit,
    update_slot_manually,
)
from backend.app.services.exporters.excel_exporter import export_timetable_excel
from backend.app.services.exporters.pdf_exporter import export_timetable_pdf
from backend.app.services.solver import generate_timetable
from backend.app.services.validator import compute_faculty_utilization, validate_timetable
from backend.app.services.workflow import transition_approval_status

router = APIRouter(tags=["timetables"])


@router.post("/timetables/readiness")
def readiness_check(
    payload: Optional[ReadinessRequest] = None,
    db: Session = Depends(get_db),
):
    p = payload or ReadinessRequest()
    return check_generation_readiness(
        db,
        section_ids=p.section_ids,
        semester_numbers=p.semester_numbers,
        enforce_rooms=p.enforce_rooms,
        ltpc_rule_id=p.ltpc_rule_id,
    )


@router.post("/timetables/generate", dependencies=[Depends(require_permission("generate_timetable"))])
def run_generation(payload: GenerateTimetableRequest, db: Session = Depends(get_db)):
    readiness = check_generation_readiness(
        db,
        section_ids=payload.section_ids,
        semester_numbers=payload.semester_numbers,
        enforce_rooms=payload.enforce_rooms,
        ltpc_rule_id=payload.ltpc_rule_id,
    )
    if not readiness["ready"]:
        raise HTTPException(
            status_code=400,
            detail={"message": "Essential scheduling inputs are incomplete.", "readiness": readiness},
        )
    return generate_timetable(db, payload)


@router.get("/timetables")
def list_timetables(approval_status: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(Timetable)
    if approval_status:
        q = q.filter(Timetable.approval_status == approval_status)
    return q.order_by(Timetable.created_at.desc()).all()


@router.get("/timetables/{timetable_id}")
def get_timetable_detail(timetable_id: str, db: Session = Depends(get_db)):
    tt = db.query(Timetable).filter_by(id=timetable_id).first()
    if not tt:
        raise HTTPException(status_code=404, detail="Timetable not found.")

    slots = db.query(TimetableSlot).filter_by(timetable_id=timetable_id).all()
    sections = {s.id: s for s in db.query(Section).all()}
    faculty_map = {f.id: f for f in db.query(Faculty).all()}
    subjects = {sub.id: sub for sub in db.query(Subject).all()}
    rooms = {r.id: r for r in db.query(Room).all()}
    reports = db.query(InfeasibilityReport).filter_by(timetable_id=timetable_id).all()
    edit_logs = (
        db.query(TimetableEditLog)
        .filter_by(timetable_id=timetable_id)
        .order_by(TimetableEditLog.created_at.desc())
        .limit(50)
        .all()
    )

    enriched_slots = []
    for sl in slots:
        sec = sections.get(sl.section_id)
        fac = faculty_map.get(sl.faculty_id)
        sup = faculty_map.get(sl.supporting_faculty_id) if sl.supporting_faculty_id else None
        sub = subjects.get(sl.subject_id)
        rm = rooms.get(sl.room_id) if sl.room_id else None
        enriched_slots.append(
            {
                "id": sl.id,
                "timetable_id": sl.timetable_id,
                "section_id": sl.section_id,
                "section_name": sec.name if sec else sl.section_id,
                "semester_number": sec.semester_number if sec else None,
                "faculty_id": sl.faculty_id,
                "faculty_name": fac.name if fac else sl.faculty_id,
                "supporting_faculty_id": sl.supporting_faculty_id,
                "supporting_faculty_name": sup.name if sup else None,
                "subject_id": sl.subject_id,
                "subject_code": sub.code if sub else sl.subject_id,
                "subject_name": sub.name if sub else sl.subject_id,
                "room_id": sl.room_id,
                "room_code": rm.code if rm else None,
                "day_of_week": sl.day_of_week,
                "period_index": sl.period_index,
                "session_type": sl.session_type,
                "is_locked": sl.is_locked,
                "lock_scope": sl.lock_scope,
                "is_fixed_activity": sl.is_fixed_activity,
                "activity_label": sl.activity_label,
            }
        )

    validation = validate_timetable(db, timetable_id) if slots else None
    workload = compute_faculty_utilization(db, timetable_id) if slots else []

    return {
        "timetable": {
            "id": tt.id,
            "academic_term": tt.academic_term,
            "status": tt.status,
            "solver_status": tt.solver_status,
            "generation_mode": tt.generation_mode,
            "semester_numbers_json": tt.semester_numbers_json,
            "execution_time_ms": tt.execution_time_ms,
            "objective_score": tt.objective_score,
            "version_number": tt.version_number,
            "approval_status": tt.approval_status,
            "approved_by": tt.approved_by,
            "approved_at": tt.approved_at.isoformat() if tt.approved_at else None,
            "approval_comments": tt.approval_comments,
            "published_at": tt.published_at.isoformat() if tt.published_at else None,
            "created_at": tt.created_at.isoformat() if tt.created_at else None,
        },
        "slots": enriched_slots,
        "validation": validation,
        "workload": workload,
        "infeasibility_reports": [
            {"id": r.id, "bottleneck_type": r.bottleneck_type, "diagnostic_payload": r.diagnostic_payload}
            for r in reports
        ],
        "edit_logs": [
            {
                "id": l.id,
                "actor_role": l.actor_role,
                "actor_name": l.actor_name,
                "action_type": l.action_type,
                "slot_id": l.slot_id,
                "before_json": l.before_json,
                "after_json": l.after_json,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in edit_logs
        ],
    }


@router.put("/timetables/{timetable_id}/slots/{slot_id}", dependencies=[Depends(require_permission("edit_timetable"))])
def manual_edit_slot(
    timetable_id: str,
    slot_id: str,
    payload: ManualSlotUpdateRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    try:
        res = update_slot_manually(db, timetable_id, slot_id, payload, role.value)
        if not res["updated"]:
            raise HTTPException(status_code=409, detail={"message": "Manual edit violates hard constraints.", "reasons": res["reasons"]})
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/timetables/{timetable_id}/locks", dependencies=[Depends(require_permission("lock_periods"))])
def lock_or_unlock(
    timetable_id: str,
    payload: LockToggleRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    try:
        return toggle_lock(db, timetable_id, payload, role.value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/timetables/{timetable_id}/undo", dependencies=[Depends(require_permission("edit_timetable"))])
def undo_edit(
    timetable_id: str,
    actor_name: str = "Coordinator",
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    return undo_last_edit(db, timetable_id, role.value, actor_name=actor_name)


@router.get("/timetables/{timetable_id}/validate")
def run_validation(timetable_id: str, db: Session = Depends(get_db)):
    try:
        return validate_timetable(db, timetable_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/timetables/{timetable_id}/workload")
def get_workload_report(timetable_id: str, db: Session = Depends(get_db)):
    return compute_faculty_utilization(db, timetable_id)


@router.post("/timetables/{timetable_id}/approval")
def handle_approval(
    timetable_id: str,
    payload: ApprovalActionRequest,
    db: Session = Depends(get_db),
    role: UserRole = Depends(get_current_role),
):
    try:
        return transition_approval_status(db, timetable_id, payload, role)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/timetables/{timetable_id}/export/excel")
def download_excel(timetable_id: str, db: Session = Depends(get_db)):
    try:
        data = export_timetable_excel(db, timetable_id)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="timetable_{timetable_id[:8]}.xlsx"'},
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/timetables/{timetable_id}/export/pdf")
def download_pdf(timetable_id: str, db: Session = Depends(get_db)):
    try:
        data = export_timetable_pdf(db, timetable_id)
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="timetable_{timetable_id[:8]}.pdf"'},
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/demo/seed-aiml-sample", dependencies=[Depends(require_permission("manage_master_data"))])
def seed_synthetic_aiml_demo(db: Session = Depends(get_db)):
    """
    Creates clearly labeled synthetic AIML Semesters IV & VI demo data
    (sections, AUS24-aligned LTPC subjects with labs + supporting faculty)
    without altering any original Fall 2026 records.
    """
    if db.query(Section).filter_by(name="SYN-AIML-IV-A").first():
        return {"seeded": False, "message": "Synthetic AIML demo data already present."}

    syn_fac_specs = [
        ("SYN-Dr. Priya Rao [Synthetic]", "syn.priya@aiml.demo", "AIML", 24, 3),
        ("SYN-Prof. Karthik Nair [Synthetic]", "syn.karthik@aiml.demo", "AIML", 24, 3),
        ("SYN-Dr. Meera Iyer [Synthetic]", "syn.meera@aiml.demo", "AIML", 24, 3),
        ("SYN-Prof. Arjun Verma [Synthetic]", "syn.arjun@aiml.demo", "AIML", 24, 3),
        ("SYN-Ms. Divya Menon [Synthetic]", "syn.divya@aiml.demo", "AIML", 24, 3),
    ]
    syn_facs = []
    for name, email, dept, mw, mc in syn_fac_specs:
        f = db.query(Faculty).filter_by(email=email).first()
        if not f:
            fid = new_uuid()
            mat = [[True] * 7 for _ in range(6)]
            f = Faculty(id=fid, name=name, email=email, department=dept, max_weekly_hours=mw, max_consecutive_periods=mc, availability_matrix=mat, eligible_lab_support=True)
            db.add(f)
            for d in range(6):
                for p in range(7):
                    db.add(FacultyAvailability(faculty_id=fid, day=d, period=p, is_available=True))
        syn_facs.append(f)

    sec_4a = Section(id=new_uuid(), name="SYN-AIML-IV-A", category="NORMAL", is_six_day=True, working_days=[0, 1, 2, 3, 4, 5], periods_per_day=7, semester_number=4, student_strength=60)
    sec_6a = Section(id=new_uuid(), name="SYN-AIML-VI-A", category="NORMAL", is_six_day=True, working_days=[0, 1, 2, 3, 4, 5], periods_per_day=7, semester_number=6, student_strength=60)
    db.add_all([sec_4a, sec_6a])

    sub_dm = Subject(
        id=new_uuid(), code="SYN-241MA008", name="[Synthetic] Discrete Mathematics",
        semester_number=4, course_category="MCC", lecture_credits=2, tutorial_credits=1, practical_credits=0, total_credits=3,
        weekly_lectures=2, weekly_tutorials=1, weekly_practicals=0, ltpc_confirmed=True,
        time_preference="MORNING", preference_mode="SOFT", is_heavy_analytical=True,
    )
    sub_java = Subject(
        id=new_uuid(), code="SYN-241IT006", name="[Synthetic] Java Programming & Lab",
        semester_number=4, course_category="MCC", lecture_credits=2, tutorial_credits=0, practical_credits=2, total_credits=4,
        weekly_lectures=2, weekly_tutorials=0, weekly_practicals=4, practical_block_size=2, ltpc_confirmed=True,
        requires_lab=True, requires_supporting_faculty=True,
    )
    sub_dl = Subject(
        id=new_uuid(), code="SYN-241AI011", name="[Synthetic] Deep Learning & Lab",
        semester_number=6, course_category="MCC", lecture_credits=2, tutorial_credits=0, practical_credits=2, total_credits=4,
        weekly_lectures=2, weekly_tutorials=0, weekly_practicals=4, practical_block_size=2, ltpc_confirmed=True,
        requires_lab=True, requires_supporting_faculty=True, time_preference="MORNING", preference_mode="SOFT",
    )
    sub_nlp = Subject(
        id=new_uuid(), code="SYN-241AI020", name="[Synthetic] NLP & Prompt Engineering",
        semester_number=6, course_category="MCC", lecture_credits=2, tutorial_credits=0, practical_credits=1, total_credits=3,
        weekly_lectures=2, weekly_tutorials=0, weekly_practicals=2, practical_block_size=2, ltpc_confirmed=True,
        requires_lab=True, requires_supporting_faculty=False, time_preference="AFTERNOON", preference_mode="SOFT",
    )
    db.add_all([sub_dm, sub_java, sub_dl, sub_nlp])
    db.flush()

    db.add_all([
        SectionSubjectAssignment(id=new_uuid(), section_id=sec_4a.id, subject_id=sub_dm.id, faculty_id=syn_facs[0].id, weekly_hours=3),
        SectionSubjectAssignment(id=new_uuid(), section_id=sec_4a.id, subject_id=sub_java.id, faculty_id=syn_facs[1].id, supporting_faculty_id=syn_facs[4].id, weekly_hours=6),
        SectionSubjectAssignment(id=new_uuid(), section_id=sec_6a.id, subject_id=sub_dl.id, faculty_id=syn_facs[0].id, supporting_faculty_id=syn_facs[3].id, weekly_hours=6),
        SectionSubjectAssignment(id=new_uuid(), section_id=sec_6a.id, subject_id=sub_nlp.id, faculty_id=syn_facs[2].id, weekly_hours=4),
    ])
    db.commit()
    return {"seeded": True, "sections": ["SYN-AIML-IV-A", "SYN-AIML-VI-A"], "note": "Clearly labeled synthetic demo data."}

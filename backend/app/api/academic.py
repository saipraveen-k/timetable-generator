from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.core.config import BASE_DIR
from backend.app.core.roles import UserRole, get_current_role, require_permission
from backend.app.db.models import (
    AcademicRegulation,
    AcademicYear,
    CourseOffering,
    CurriculumCourse,
    Department,
    Faculty,
    FacultyAvailability,
    FixedActivity,
    LTPCConversionRule,
    Program,
    Room,
    Section,
    SectionSubjectAssignment,
    Semester,
    Subject,
    TimeSlotConfig,
    Timetable,
    new_uuid,
)
from backend.app.db.session import get_db
from backend.app.schemas.domain import (
    AcademicYearCreate,
    AssignmentCreate,
    DepartmentCreate,
    FacultyCreate,
    FacultyUpdate,
    FixedActivityCreate,
    LTPCConversionRuleCreate,
    LTPCPreviewRequest,
    ProgramCreate,
    RegulationCreate,
    RoomCreate,
    SectionCreate,
    SectionUpdate,
    SemesterCreate,
    SubjectCreate,
    SubjectUpdate,
)
from backend.app.services.importers.pdf_curriculum import import_curriculum_from_pdf
from backend.app.services.ltpc import resolve_ltpc_requirements

router = APIRouter()


@router.get("/health")
def health_check():
    return {"status": "ok", "service": "timetable-generator-api"}


@router.get("/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db), role: UserRole = Depends(get_current_role)):
    timetables = db.query(Timetable).order_by(Timetable.created_at.desc()).all()
    published = [t for t in timetables if t.approval_status == "PUBLISHED"]
    return {
        "role": role.value,
        "counts": {
            "faculty": db.query(Faculty).count(),
            "sections": db.query(Section).count(),
            "subjects": db.query(Subject).count(),
            "assignments": db.query(SectionSubjectAssignment).count(),
            "rooms": db.query(Room).count(),
            "curriculum_courses": db.query(CurriculumCourse).count(),
            "timetables": len(timetables),
            "published_timetables": len(published),
        },
        "recent_timetables": [
            {
                "id": t.id,
                "academic_term": t.academic_term,
                "status": t.status,
                "solver_status": t.solver_status,
                "approval_status": t.approval_status,
                "generation_mode": t.generation_mode,
                "version_number": t.version_number,
                "execution_time_ms": t.execution_time_ms,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in timetables[:10]
        ],
    }


@router.get("/departments")
def list_departments(db: Session = Depends(get_db)):
    return db.query(Department).order_by(Department.code).all()


@router.post("/departments", dependencies=[Depends(require_permission("manage_master_data"))])
def create_department(payload: DepartmentCreate, db: Session = Depends(get_db)):
    obj = Department(id=new_uuid(), **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/programs")
def list_programs(db: Session = Depends(get_db)):
    return db.query(Program).order_by(Program.code).all()


@router.post("/programs", dependencies=[Depends(require_permission("manage_master_data"))])
def create_program(payload: ProgramCreate, db: Session = Depends(get_db)):
    obj = Program(id=new_uuid(), **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/regulations")
def list_regulations(db: Session = Depends(get_db)):
    return db.query(AcademicRegulation).order_by(AcademicRegulation.code).all()


@router.post("/regulations", dependencies=[Depends(require_permission("manage_master_data"))])
def create_regulation(payload: RegulationCreate, db: Session = Depends(get_db)):
    obj = AcademicRegulation(id=new_uuid(), **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/academic-years")
def list_academic_years(db: Session = Depends(get_db)):
    return db.query(AcademicYear).order_by(AcademicYear.label).all()


@router.post("/academic-years", dependencies=[Depends(require_permission("manage_master_data"))])
def create_academic_year(payload: AcademicYearCreate, db: Session = Depends(get_db)):
    obj = AcademicYear(id=new_uuid(), **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/semesters")
def list_semesters(db: Session = Depends(get_db)):
    return db.query(Semester).order_by(Semester.semester_number).all()


@router.post("/semesters", dependencies=[Depends(require_permission("manage_master_data"))])
def create_semester(payload: SemesterCreate, db: Session = Depends(get_db)):
    obj = Semester(id=new_uuid(), **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/ltpc/rules")
def list_ltpc_rules(db: Session = Depends(get_db)):
    return db.query(LTPCConversionRule).all()


@router.post("/ltpc/rules", dependencies=[Depends(require_permission("configure_rules"))])
def create_ltpc_rule(payload: LTPCConversionRuleCreate, db: Session = Depends(get_db)):
    if payload.is_default:
        db.query(LTPCConversionRule).update({"is_default": False})
    obj = LTPCConversionRule(id=new_uuid(), **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.post("/ltpc/preview")
def preview_ltpc(payload: LTPCPreviewRequest, db: Session = Depends(get_db)):
    rule = (
        db.query(LTPCConversionRule).filter_by(id=payload.rule_id).first()
        if payload.rule_id
        else db.query(LTPCConversionRule).filter_by(is_default=True).first()
    )
    resolved = resolve_ltpc_requirements(
        l=payload.l,
        t=payload.t,
        p=payload.p,
        c=payload.c,
        rule=rule,
        declared_total_hours=payload.declared_total_hours,
        weekly_lectures_override=payload.weekly_lectures_override,
        weekly_tutorials_override=payload.weekly_tutorials_override,
        weekly_practicals_override=payload.weekly_practicals_override,
        practical_block_size_override=payload.practical_block_size_override,
        is_confirmed=payload.is_confirmed,
    )
    return resolved.__dict__


@router.get("/time-slots")
def list_time_slots(db: Session = Depends(get_db)):
    return db.query(TimeSlotConfig).all()


@router.get("/fixed-activities")
def list_fixed_activities(db: Session = Depends(get_db)):
    return db.query(FixedActivity).all()


@router.post("/fixed-activities", dependencies=[Depends(require_permission("configure_rules"))])
def create_fixed_activity(payload: FixedActivityCreate, db: Session = Depends(get_db)):
    obj = FixedActivity(id=new_uuid(), **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/fixed-activities/{activity_id}", dependencies=[Depends(require_permission("configure_rules"))])
def delete_fixed_activity(activity_id: str, db: Session = Depends(get_db)):
    deleted = db.query(FixedActivity).filter_by(id=activity_id).delete()
    db.commit()
    if not deleted:
        raise HTTPException(status_code=404, detail="Fixed activity not found.")
    return {"deleted": True}


@router.get("/faculty")
def list_faculty(db: Session = Depends(get_db)):
    return db.query(Faculty).order_by(Faculty.name).all()


@router.post("/faculty", dependencies=[Depends(require_permission("manage_master_data"))])
def create_faculty(payload: FacultyCreate, db: Session = Depends(get_db)):
    if db.query(Faculty).filter_by(email=payload.email).first():
        raise HTTPException(status_code=409, detail=f"Faculty with email '{payload.email}' already exists.")
    fid = new_uuid()
    fac = Faculty(id=fid, **payload.model_dump())
    db.add(fac)
    mat = payload.availability_matrix
    for d in range(min(6, len(mat))):
        for p in range(min(7, len(mat[d]))):
            db.add(FacultyAvailability(faculty_id=fid, day=d, period=p, is_available=bool(mat[d][p])))
    db.commit()
    db.refresh(fac)
    return fac


@router.patch("/faculty/{faculty_id}", dependencies=[Depends(require_permission("manage_master_data"))])
def update_faculty(faculty_id: str, payload: FacultyUpdate, db: Session = Depends(get_db)):
    fac = db.query(Faculty).filter_by(id=faculty_id).first()
    if not fac:
        raise HTTPException(status_code=404, detail="Faculty not found.")
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(fac, k, v)
    if "availability_matrix" in data and data["availability_matrix"] is not None:
        db.query(FacultyAvailability).filter_by(faculty_id=fac.id).delete()
        mat = data["availability_matrix"]
        for d in range(min(6, len(mat))):
            for p in range(min(7, len(mat[d]))):
                db.add(FacultyAvailability(faculty_id=fac.id, day=d, period=p, is_available=bool(mat[d][p])))
    db.commit()
    db.refresh(fac)
    return fac


@router.delete("/faculty/{faculty_id}", dependencies=[Depends(require_permission("manage_master_data"))])
def delete_faculty(faculty_id: str, db: Session = Depends(get_db)):
    fac = db.query(Faculty).filter_by(id=faculty_id).first()
    if not fac:
        raise HTTPException(status_code=404, detail="Faculty not found.")
    db.delete(fac)
    db.commit()
    return {"deleted": True}


@router.get("/faculty/magic/{token}")
def get_faculty_by_magic_link(token: str, db: Session = Depends(get_db)):
    fac = db.query(Faculty).filter_by(magic_link_token=token).first()
    if not fac:
        raise HTTPException(status_code=404, detail="Magic link token not found.")
    return fac


@router.get("/sections")
def list_sections(db: Session = Depends(get_db)):
    return db.query(Section).order_by(Section.name).all()


@router.post("/sections", dependencies=[Depends(require_permission("manage_master_data"))])
def create_section(payload: SectionCreate, db: Session = Depends(get_db)):
    if db.query(Section).filter_by(name=payload.name).first():
        raise HTTPException(status_code=409, detail=f"Section '{payload.name}' already exists.")
    sec = Section(id=new_uuid(), **payload.model_dump())
    db.add(sec)
    db.commit()
    db.refresh(sec)
    return sec


@router.patch("/sections/{section_id}", dependencies=[Depends(require_permission("manage_master_data"))])
def update_section(section_id: str, payload: SectionUpdate, db: Session = Depends(get_db)):
    sec = db.query(Section).filter_by(id=section_id).first()
    if not sec:
        raise HTTPException(status_code=404, detail="Section not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(sec, k, v)
    db.commit()
    db.refresh(sec)
    return sec


@router.delete("/sections/{section_id}", dependencies=[Depends(require_permission("manage_master_data"))])
def delete_section(section_id: str, db: Session = Depends(get_db)):
    sec = db.query(Section).filter_by(id=section_id).first()
    if not sec:
        raise HTTPException(status_code=404, detail="Section not found.")
    db.delete(sec)
    db.commit()
    return {"deleted": True}


@router.get("/subjects")
def list_subjects(db: Session = Depends(get_db)):
    return db.query(Subject).order_by(Subject.code).all()


@router.post("/subjects", dependencies=[Depends(require_permission("manage_master_data"))])
def create_subject(payload: SubjectCreate, db: Session = Depends(get_db)):
    if db.query(Subject).filter_by(code=payload.code).first():
        raise HTTPException(status_code=409, detail=f"Subject code '{payload.code}' already exists.")
    sub = Subject(id=new_uuid(), **payload.model_dump())
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return sub


@router.patch("/subjects/{subject_id}", dependencies=[Depends(require_permission("manage_master_data"))])
def update_subject(subject_id: str, payload: SubjectUpdate, db: Session = Depends(get_db)):
    sub = db.query(Subject).filter_by(id=subject_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Subject not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(sub, k, v)
    db.commit()
    db.refresh(sub)
    return sub


@router.delete("/subjects/{subject_id}", dependencies=[Depends(require_permission("manage_master_data"))])
def delete_subject(subject_id: str, db: Session = Depends(get_db)):
    sub = db.query(Subject).filter_by(id=subject_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Subject not found.")
    db.delete(sub)
    db.commit()
    return {"deleted": True}


@router.get("/assignments")
def list_assignments(db: Session = Depends(get_db)):
    rows = db.query(SectionSubjectAssignment).all()
    secs = {s.id: s.name for s in db.query(Section).all()}
    subs = {sub.id: {"code": sub.code, "name": sub.name, "requires_lab": sub.requires_lab} for sub in db.query(Subject).all()}
    facs = {f.id: f.name for f in db.query(Faculty).all()}
    out = []
    for a in rows:
        out.append(
            {
                "id": a.id,
                "section_id": a.section_id,
                "section_name": secs.get(a.section_id),
                "subject_id": a.subject_id,
                "subject_code": subs.get(a.subject_id, {}).get("code"),
                "subject_name": subs.get(a.subject_id, {}).get("name"),
                "requires_lab": subs.get(a.subject_id, {}).get("requires_lab", False),
                "faculty_id": a.faculty_id,
                "faculty_name": facs.get(a.faculty_id),
                "supporting_faculty_id": a.supporting_faculty_id,
                "supporting_faculty_name": facs.get(a.supporting_faculty_id) if a.supporting_faculty_id else None,
                "weekly_hours": a.weekly_hours,
                "allow_consecutive_double": a.allow_consecutive_double,
                "room_id": a.room_id,
                "lab_room_id": a.lab_room_id,
                "lecture_hours_override": a.lecture_hours_override,
                "tutorial_hours_override": a.tutorial_hours_override,
                "practical_hours_override": a.practical_hours_override,
                "practical_block_size": a.practical_block_size,
                "time_preference": a.time_preference,
                "preference_mode": a.preference_mode,
            }
        )
    return out


@router.post("/assignments", dependencies=[Depends(require_permission("manage_allocations"))])
def create_assignment(payload: AssignmentCreate, db: Session = Depends(get_db)):
    if db.query(SectionSubjectAssignment).filter_by(section_id=payload.section_id, subject_id=payload.subject_id).first():
        raise HTTPException(status_code=409, detail="Assignment for this section and subject already exists.")
    obj = SectionSubjectAssignment(id=new_uuid(), **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/assignments/{assignment_id}", dependencies=[Depends(require_permission("manage_allocations"))])
def delete_assignment(assignment_id: str, db: Session = Depends(get_db)):
    obj = db.query(SectionSubjectAssignment).filter_by(id=assignment_id).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    db.delete(obj)
    db.commit()
    return {"deleted": True}


@router.get("/rooms")
def list_rooms(db: Session = Depends(get_db)):
    return db.query(Room).order_by(Room.room_type, Room.code).all()


@router.post("/rooms", dependencies=[Depends(require_permission("manage_master_data"))])
def create_room(payload: RoomCreate, db: Session = Depends(get_db)):
    if db.query(Room).filter_by(code=payload.code).first():
        raise HTTPException(status_code=409, detail=f"Room code '{payload.code}' already exists.")
    obj = Room(id=new_uuid(), **payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/rooms/{room_id}", dependencies=[Depends(require_permission("manage_master_data"))])
def delete_room(room_id: str, db: Session = Depends(get_db)):
    obj = db.query(Room).filter_by(id=room_id).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Room not found.")
    db.delete(obj)
    db.commit()
    return {"deleted": True}


@router.get("/curriculum/courses")
def list_curriculum_courses(semester_number: Optional[int] = None, db: Session = Depends(get_db)):
    q = db.query(CurriculumCourse)
    if semester_number is not None:
        q = q.filter(CurriculumCourse.semester_number == semester_number)
    return q.order_by(CurriculumCourse.semester_number, CurriculumCourse.course_code).all()


@router.post("/curriculum/import-aus24", dependencies=[Depends(require_permission("import_data"))])
def run_aus24_curriculum_import(db: Session = Depends(get_db)):
    pdf_path = BASE_DIR / "data" / "AUS24 curriculum.PDF"
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail=f"AUS24 PDF not found at {pdf_path}")
    return import_curriculum_from_pdf(db, pdf_path, regulation_code="AUS24", commit=True)


@router.patch("/curriculum/courses/{course_id}/verify", dependencies=[Depends(require_permission("manage_master_data"))])
def verify_curriculum_course(course_id: str, is_verified: bool = True, db: Session = Depends(get_db)):
    c = db.query(CurriculumCourse).filter_by(id=course_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Curriculum course not found.")
    c.is_verified = is_verified
    db.commit()
    db.refresh(c)
    return c


@router.post("/curriculum/courses/{course_id}/promote-subject", dependencies=[Depends(require_permission("manage_master_data"))])
def promote_curriculum_to_subject(course_id: str, db: Session = Depends(get_db)):
    c = db.query(CurriculumCourse).filter_by(id=course_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Curriculum course not found.")
    existing = db.query(Subject).filter_by(code=c.course_code[:20]).first()
    if existing:
        return existing
    rule = db.query(LTPCConversionRule).filter_by(is_default=True).first()
    resolved = resolve_ltpc_requirements(
        l=c.l,
        t=c.t,
        p=c.p,
        c=c.c,
        rule=rule,
        declared_total_hours=c.declared_total_hours,
        is_confirmed=c.is_verified,
    )
    sub = Subject(
        id=new_uuid(),
        code=c.course_code[:20],
        name=c.course_title[:100],
        regulation_id=c.regulation_id,
        semester_number=c.semester_number,
        course_category=c.category,
        lecture_credits=c.l,
        tutorial_credits=c.t,
        practical_credits=c.p,
        total_credits=c.c,
        weekly_lectures=resolved.lecture_periods,
        weekly_tutorials=resolved.tutorial_periods,
        weekly_practicals=resolved.practical_periods,
        practical_block_size=resolved.practical_block_size,
        ltpc_confirmed=(resolved.status == "CONFIRMED"),
        requires_lab=(c.p > 0),
        requires_supporting_faculty=(c.p > 0),
        is_heavy_analytical=(c.category == "MCC"),
        preferred_max_daily_hours=2,
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return sub


@router.get("/offerings")
def list_offerings(db: Session = Depends(get_db)):
    return db.query(CourseOffering).all()

import io
from pathlib import Path
import shutil
import tempfile
import openpyxl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app.db.migrations import run_idempotent_migrations, seed_defaults
from backend.app.db.models import (
    Faculty,
    FixedActivity,
    LTPCConversionRule,
    Room,
    Section,
    SectionSubjectAssignment,
    Subject,
    TimetableSlot,
    new_uuid,
)
from backend.app.db.session import create_db_engine, get_db
from backend.app.main import app
from backend.app.schemas.domain import (
    ApprovalActionRequest,
    GenerateTimetableRequest,
    LockToggleRequest,
    ManualSlotUpdateRequest,
    ObjectiveWeights,
)
from backend.app.services.editor import toggle_lock, undo_last_edit, update_slot_manually
from backend.app.services.exporters.excel_exporter import export_timetable_excel
from backend.app.services.exporters.pdf_exporter import export_timetable_pdf
from backend.app.services.importers.excel_importer import (
    inspect_spreadsheet,
    preview_or_commit_import,
    rollback_import_batch,
)
from backend.app.services.importers.pdf_curriculum import extract_aus24_curriculum
from backend.app.services.ltpc import resolve_ltpc_requirements
from backend.app.services.solver import generate_timetable
from backend.app.services.validator import compute_faculty_utilization, validate_timetable
from backend.app.services.workflow import transition_approval_status
from backend.app.core.roles import UserRole


@pytest.fixture()
def isolated_db():
    tmp_dir = Path(tempfile.mkdtemp(prefix="tt_test_"))
    db_path = tmp_dir / "test.db"
    eng = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    run_idempotent_migrations(eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)
    db = Session()
    seed_defaults(db)
    try:
        yield db, eng, db_path
    finally:
        db.close()
        eng.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _add_faculty(db, name: str, email: str, max_w: int = 24, max_c: int = 3, avail=None, sup_ok: bool = True) -> Faculty:
    mat = avail or [[True] * 7 for _ in range(6)]
    f = Faculty(
        id=new_uuid(),
        name=name,
        email=email,
        department="AIML",
        max_weekly_hours=max_w,
        max_consecutive_periods=max_c,
        availability_matrix=mat,
        eligible_lab_support=sup_ok,
    )
    db.add(f)
    db.flush()
    return f


def _add_section(db, name: str, days=None, periods: int = 7, strength: int = 60, sem: int = 4, parent_id=None) -> Section:
    s = Section(
        id=new_uuid(),
        name=name,
        category="NORMAL" if (days is None or len(days) == 5) else "SPECIAL_6DAY",
        is_six_day=(days is not None and len(days) == 6),
        working_days=days if days is not None else [0, 1, 2, 3, 4],
        periods_per_day=periods,
        student_strength=strength,
        semester_number=sem,
        parent_section_id=parent_id,
    )
    db.add(s)
    db.flush()
    return s


def _add_subject(db, code: str, name: str, lec=3, tut=0, prac=0, blk=2, pref="NONE", mode="SOFT", req_lab=False, req_sup=False) -> Subject:
    sub = Subject(
        id=new_uuid(),
        code=code,
        name=name,
        lecture_credits=lec,
        tutorial_credits=tut,
        practical_credits=prac // 2 if prac else 0,
        total_credits=lec + tut + (prac // 2 if prac else 0),
        weekly_lectures=lec,
        weekly_tutorials=tut,
        weekly_practicals=prac,
        practical_block_size=blk,
        ltpc_confirmed=True,
        time_preference=pref,
        preference_mode=mode,
        requires_lab=req_lab,
        requires_supporting_faculty=req_sup,
    )
    db.add(sub)
    db.flush()
    return sub


def _assign(db, sec: Section, sub: Subject, fac: Faculty, sup_fac: Faculty | None = None, hours: int = 3) -> SectionSubjectAssignment:
    a = SectionSubjectAssignment(
        id=new_uuid(),
        section_id=sec.id,
        subject_id=sub.id,
        faculty_id=fac.id,
        supporting_faculty_id=sup_fac.id if sup_fac else None,
        weekly_hours=hours,
    )
    db.add(a)
    db.flush()
    return a


# ---------------------------------------------------------------------------
# UNIT TESTS: LTPC ENGINE
# ---------------------------------------------------------------------------


def test_ltpc_conversion_separates_credits_from_periods(isolated_db):
    db, _, _ = isolated_db
    rule = db.query(LTPCConversionRule).filter_by(is_default=True).first()
    # L=3, T=1, P=2, C=4 -> 3*1 + 1*1 + 2*2 = 8 scheduled periods (not 4!)
    res = resolve_ltpc_requirements(l=3, t=1, p=2, c=4, rule=rule)
    assert res.total_scheduled_periods == 8
    assert res.lecture_periods == 3
    assert res.tutorial_periods == 1
    assert res.practical_periods == 4
    assert res.practical_blocks_count == 2
    assert res.status == "CONFIRMED"

    # Mismatch with declared hours flags PENDING_CONFIRMATION (AUS24 Data Mining example: 2-0-1-3, total 5)
    mismatch = resolve_ltpc_requirements(l=2, t=0, p=1, c=3, rule=rule, declared_total_hours=5)
    assert mismatch.status == "PENDING_CONFIRMATION"


# ---------------------------------------------------------------------------
# SCHEDULING SCENARIOS (1-15)
# ---------------------------------------------------------------------------


def test_scenario_1_to_4_multi_section_multi_sem_5_and_6_day_parallel_groups(isolated_db):
    db, _, _ = isolated_db
    f1 = _add_faculty(db, "Fac One", "f1@test.edu")
    f2 = _add_faculty(db, "Fac Two", "f2@test.edu")
    f3 = _add_faculty(db, "Fac Three", "f3@test.edu")

    # 5-day Sem 4, 6-day Sem 6, and a parallel group sharing parent Sem 4
    sec4a = _add_section(db, "AIML-4A", days=[0, 1, 2, 3, 4], sem=4)
    sec4a_t1 = _add_section(db, "AIML-4A-T1", days=[0, 1, 2, 3, 4], sem=4, strength=30, parent_id=sec4a.id)
    sec6a = _add_section(db, "AIML-6A", days=[0, 1, 2, 3, 4, 5], sem=6)

    sub_ai = _add_subject(db, "AI401", "AI Core", lec=3)
    sub_ml = _add_subject(db, "AI601", "ML Core", lec=3)
    sub_t1 = _add_subject(db, "AI491", "Minor Track T1", lec=2)

    _assign(db, sec4a, sub_ai, f1)
    _assign(db, sec6a, sub_ml, f1)  # f1 shared across Sem 4 and Sem 6!
    _assign(db, sec4a_t1, sub_t1, f2)
    _assign(db, sec4a, _add_subject(db, "AI402", "Math", lec=2), f3)
    db.commit()

    res = generate_timetable(
        db,
        GenerateTimetableRequest(academic_term="2026-27", generation_mode="DEPARTMENT", max_time_seconds=10),
    )
    assert res["status"] == "GENERATED"
    assert res["solver_status"] in ("OPTIMAL", "FEASIBLE")
    assert res["validation"]["is_valid"] is True
    assert res["validation"]["hard_error_count"] == 0


def test_scenario_5_6_7_8_morning_afternoon_labs_and_availability(isolated_db):
    db, _, _ = isolated_db
    # Faculty available only Mon-Fri
    avail_f1 = [[True] * 7 for _ in range(5)] + [[False] * 7]
    f1 = _add_faculty(db, "Fac Morn", "fm@test.edu", avail=avail_f1)
    f2 = _add_faculty(db, "Fac Lab", "fl@test.edu")
    f_sup = _add_faculty(db, "Fac Support", "fs@test.edu", max_w=2)  # small regular cap; support shouldn't inflate it!

    sec = _add_section(db, "AIML-LAB-A", days=[0, 1, 2, 3, 4, 5], sem=4)
    sub_morn = _add_subject(db, "MORN101", "Morning Theory", lec=3, pref="MORNING", mode="HARD")
    sub_aft = _add_subject(db, "AFT102", "Afternoon Theory", lec=2, pref="AFTERNOON", mode="HARD")
    sub_lab = _add_subject(db, "LAB103", "Deep Learning Lab", lec=0, prac=2, blk=2, req_lab=True, req_sup=True)

    _assign(db, sec, sub_morn, f1)
    _assign(db, sec, sub_aft, f2)
    _assign(db, sec, sub_lab, f2, sup_fac=f_sup)
    db.commit()

    res = generate_timetable(db, GenerateTimetableRequest(academic_term="Lab Test", max_time_seconds=10))
    assert res["status"] == "GENERATED"
    assert res["validation"]["is_valid"] is True

    slots = db.query(TimetableSlot).filter_by(timetable_id=res["timetable_id"]).all()
    for sl in slots:
        if sl.subject_id == sub_morn.id:
            assert sl.period_index < 4
        if sl.subject_id == sub_aft.id:
            assert sl.period_index >= 4
        if sl.subject_id == sub_lab.id:
            assert sl.session_type == "LAB"
            assert sl.supporting_faculty_id == f_sup.id

    # Verify supporting faculty workload is tracked separately from regular teaching workload
    util = {u["faculty_id"]: u for u in compute_faculty_utilization(db, res["timetable_id"])}
    assert util[f_sup.id]["weekly_teaching_periods"] == 0
    assert util[f_sup.id]["supporting_laboratory_assignments"] == 2


def test_scenario_9_room_capacity_restriction_infeasible(isolated_db):
    db, _, _ = isolated_db
    # Section has strength 120, seeded synthetic rooms all have capacity 70 -> infeasible!
    f1 = _add_faculty(db, "Fac Big", "fbig@test.edu")
    sec = _add_section(db, "BIG-SEC", strength=120)
    sub = _add_subject(db, "BIG101", "Big Lecture", lec=2)
    _assign(db, sec, sub, f1)
    db.commit()

    res = generate_timetable(db, GenerateTimetableRequest(academic_term="Cap Test", enforce_rooms=True))
    assert res["status"] == "INFEASIBLE"
    assert any(d["error_id"] == "PRE_NO_CLASSROOM" for d in res["diagnostics"])


def test_scenario_10_14_locking_manual_edit_undo_and_partial_regeneration(isolated_db):
    db, _, _ = isolated_db
    f1 = _add_faculty(db, "Fac A", "fa@test.edu")
    f2 = _add_faculty(db, "Fac B", "fb@test.edu")
    sec = _add_section(db, "EDIT-SEC", days=[0, 1, 2, 3, 4], sem=4)
    sub1 = _add_subject(db, "ED101", "Algorithms", lec=3)
    sub2 = _add_subject(db, "ED102", "DBMS", lec=3)
    _assign(db, sec, sub1, f1)
    _assign(db, sec, sub2, f2)
    db.commit()

    res = generate_timetable(db, GenerateTimetableRequest(academic_term="Edit Term", max_time_seconds=10))
    assert res["status"] == "GENERATED"
    tt_id = res["timetable_id"]

    slots = db.query(TimetableSlot).filter_by(timetable_id=tt_id).all()
    target = slots[0]
    orig_day, orig_period = target.day_of_week, target.period_index

    # Find an empty (d, p) in sec to manually move `target`
    occupied = {(s.day_of_week, s.period_index) for s in slots}
    free_dp = next((d, p) for d in [0, 1, 2, 3, 4] for p in range(7) if (d, p) not in occupied)

    moved = update_slot_manually(
        db,
        tt_id,
        target.id,
        ManualSlotUpdateRequest(day_of_week=free_dp[0], period_index=free_dp[1]),
        "COORDINATOR",
    )
    assert moved["updated"] is True

    # Test hard conflict rejection when moving onto an occupied slot
    other = slots[1]
    conflict_move = update_slot_manually(
        db,
        tt_id,
        target.id,
        ManualSlotUpdateRequest(day_of_week=other.day_of_week, period_index=other.period_index),
        "COORDINATOR",
    )
    assert conflict_move["updated"] is False
    assert len(conflict_move["reasons"]) >= 1

    # Undo back to original
    undone = undo_last_edit(db, tt_id, "COORDINATOR")
    assert undone["undone"] is True
    assert undone["slot"]["day_of_week"] == orig_day
    assert undone["slot"]["period_index"] == orig_period

    # Lock `target` cell, then run partial regeneration
    lock_res = toggle_lock(db, tt_id, LockToggleRequest(is_locked=True, lock_scope="CELL", slot_id=target.id), "COORDINATOR")
    assert lock_res["affected_count"] == 1

    regen = generate_timetable(
        db,
        GenerateTimetableRequest(
            academic_term="Edit Term",
            base_timetable_id=tt_id,
            respect_locks=True,
            max_time_seconds=10,
        ),
    )
    assert regen["status"] == "GENERATED"
    regen_slots = db.query(TimetableSlot).filter_by(timetable_id=regen["timetable_id"]).all()
    preserved = [
        s for s in regen_slots
        if s.section_id == target.section_id and s.day_of_week == orig_day and s.period_index == orig_period and s.is_locked
    ]
    assert len(preserved) == 1
    assert preserved[0].subject_id == target.subject_id


def test_scenario_11_13_supporting_faculty_unavailable_infeasible(isolated_db):
    db, _, _ = isolated_db
    # Make all faculty ineligible/unavailable for lab support
    f1 = _add_faculty(db, "Fac Primary", "fp@test.edu", sup_ok=False)
    f2 = _add_faculty(db, "Fac Sup Off", "fso@test.edu", avail=[[False] * 7 for _ in range(6)], sup_ok=True)
    sec = _add_section(db, "SUP-FAIL")
    sub = _add_subject(db, "LAB999", "Lab Missing Sup", lec=0, prac=2, blk=2, req_lab=True, req_sup=True)
    _assign(db, sec, sub, f1, sup_fac=f2)
    db.commit()

    res = generate_timetable(db, GenerateTimetableRequest(academic_term="Sup Fail"))
    assert res["status"] == "INFEASIBLE"
    assert res["diagnostics"][0]["error_id"] == "PRE_LAB_BLOCK"


def test_scenario_12_student_gaps_minimized(isolated_db):
    db, _, _ = isolated_db
    f1 = _add_faculty(db, "Fac G1", "fg1@test.edu")
    sec = _add_section(db, "GAP-SEC", days=[0, 1, 2, 3, 4])
    sub = _add_subject(db, "GAP101", "Compact Classes", lec=5)
    _assign(db, sec, sub, f1)
    db.commit()

    res = generate_timetable(
        db,
        GenerateTimetableRequest(
            academic_term="Gap Opt",
            weights=ObjectiveWeights(minimize_student_gaps=30),
            max_time_seconds=10,
        ),
    )
    assert res["status"] == "GENERATED"
    assert res["validation"]["total_student_gaps"] == 0


def test_scenario_15_imports_aus24_pdf_approval_and_exports(isolated_db):
    db, _, _ = isolated_db

    # 1. Flexible Excel import with merged header banner & offset header row
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "CustomFacultySheet"
    ws.merge_cells("A1:D1")
    ws["A1"] = "Aditya University Faculty List"
    ws.append(["Faculty Name", "Email ID", "Dept", "Max Hours"])
    ws.append(["Dr. Import Test", "import.test@uni.edu", "AIML", 20])
    buf = io.BytesIO()
    wb.save(buf)
    raw = buf.getvalue()

    insp = inspect_spreadsheet(raw, "fac.xlsx", import_type="FACULTY")
    assert insp["detected_header_row"] == 1
    assert insp["suggested_mapping"]["email"] == "Email ID"

    committed = preview_or_commit_import(
        db, raw, "fac.xlsx", "FACULTY", insp["suggested_mapping"], commit=True
    )
    assert committed["summary"]["valid_count"] == 1
    assert db.query(Faculty).filter_by(email="import.test@uni.edu").first() is not None

    rb = rollback_import_batch(db, committed["batch_id"])
    assert rb["deleted_count"] == 1
    assert db.query(Faculty).filter_by(email="import.test@uni.edu").first() is None

    # 2. AUS24 curriculum.PDF extraction check
    pdf_path = Path("data/AUS24 curriculum.PDF")
    if pdf_path.exists():
        ext = extract_aus24_curriculum(pdf_path, max_syllabus_pages=30)
        assert ext["extracted_count"] >= 40

    # 3. Approval workflow + Excel/PDF exports
    f1 = _add_faculty(db, "Fac Exp", "fexp@test.edu")
    sec = _add_section(db, "EXP-SEC")
    sub = _add_subject(db, "EXP101", "Export Course", lec=3)
    _assign(db, sec, sub, f1)
    db.commit()

    gen = generate_timetable(db, GenerateTimetableRequest(academic_term="Export Term", max_time_seconds=10))
    tt_id = gen["timetable_id"]

    # Coordinator cannot publish directly
    with pytest.raises(PermissionError):
        transition_approval_status(db, tt_id, ApprovalActionRequest(action="PUBLISH"), UserRole.COORDINATOR)

    transition_approval_status(db, tt_id, ApprovalActionRequest(action="REQUEST_APPROVAL"), UserRole.COORDINATOR)
    transition_approval_status(db, tt_id, ApprovalActionRequest(action="APPROVE", actor_name="Dr. HOD"), UserRole.HOD_ADMIN)
    pub = transition_approval_status(db, tt_id, ApprovalActionRequest(action="PUBLISH", actor_name="Dr. HOD"), UserRole.HOD_ADMIN)
    assert pub["approval_status"] == "PUBLISHED"

    xlsx_bytes = export_timetable_excel(db, tt_id)
    wb_out = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    assert set(["Sections", "Faculty", "Combined Timetable", "Laboratory Allocation", "Faculty Workload", "Validation"]).issubset(set(wb_out.sheetnames))

    pdf_bytes = export_timetable_pdf(db, tt_id)
    assert pdf_bytes[:4] == b"%PDF"


def test_api_integration_roundtrip(isolated_db):
    db, _, _ = isolated_db

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        assert client.get("/api/health").status_code == 200
        # Seed synthetic demo via API & generate
        r_seed = client.post("/api/demo/seed-aiml-sample", headers={"X-User-Role": "HOD_ADMIN"})
        assert r_seed.status_code == 200
        r_gen = client.post(
            "/api/timetables/generate",
            headers={"X-User-Role": "COORDINATOR"},
            json={"academic_term": "API Demo 2026", "generation_mode": "DEPARTMENT", "semester_numbers": [4, 6]},
        )
        assert r_gen.status_code == 200
        body = r_gen.json()
        assert body["status"] == "GENERATED"
        assert body["validation"]["is_valid"] is True
    finally:
        app.dependency_overrides.clear()

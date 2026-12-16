from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from backend.app.db.base import Base
from backend.app.db import models  # noqa: F401
from backend.app.db.models import (
    AcademicRegulation,
    AcademicYear,
    Department,
    LTPCConversionRule,
    Program,
    Room,
    Section,
    Semester,
    TimeSlotConfig,
)


ADDITIVE_COLUMNS: dict[str, list[tuple[str, str]]] = {
    "faculty": [
        ("designation", "VARCHAR(60)"),
        ("eligible_lab_support", "BOOLEAN NOT NULL DEFAULT 1"),
        ("is_active", "BOOLEAN NOT NULL DEFAULT 1"),
    ],
    "sections": [
        ("department_id", "CHAR(36)"),
        ("program_id", "CHAR(36)"),
        ("academic_year_id", "CHAR(36)"),
        ("semester_number", "INTEGER"),
        ("student_strength", "INTEGER NOT NULL DEFAULT 60"),
        ("parent_section_id", "CHAR(36)"),
        ("group_code", "VARCHAR(40)"),
        ("default_room_id", "CHAR(36)"),
    ],
    "subjects": [
        ("regulation_id", "CHAR(36)"),
        ("semester_number", "INTEGER"),
        ("course_category", "VARCHAR(30)"),
        ("lecture_credits", "INTEGER NOT NULL DEFAULT 3"),
        ("tutorial_credits", "INTEGER NOT NULL DEFAULT 0"),
        ("practical_credits", "INTEGER NOT NULL DEFAULT 0"),
        ("total_credits", "INTEGER NOT NULL DEFAULT 3"),
        ("weekly_lectures", "INTEGER"),
        ("weekly_tutorials", "INTEGER"),
        ("weekly_practicals", "INTEGER"),
        ("practical_block_size", "INTEGER NOT NULL DEFAULT 2"),
        ("ltpc_confirmed", "BOOLEAN NOT NULL DEFAULT 1"),
        ("time_preference", "VARCHAR(30) NOT NULL DEFAULT 'NONE'"),
        ("preference_mode", "VARCHAR(10) NOT NULL DEFAULT 'SOFT'"),
        ("preferred_periods_json", "JSON"),
        ("restricted_periods_json", "JSON"),
        ("fixed_slots_json", "JSON"),
        ("requires_lab", "BOOLEAN NOT NULL DEFAULT 0"),
        ("requires_supporting_faculty", "BOOLEAN NOT NULL DEFAULT 0"),
    ],
    "section_subject_assignments": [
        ("offering_id", "CHAR(36)"),
        ("supporting_faculty_id", "CHAR(36)"),
        ("room_id", "CHAR(36)"),
        ("lab_room_id", "CHAR(36)"),
        ("academic_term", "VARCHAR(50)"),
        ("lecture_hours_override", "INTEGER"),
        ("tutorial_hours_override", "INTEGER"),
        ("practical_hours_override", "INTEGER"),
        ("practical_block_size", "INTEGER"),
        ("time_preference", "VARCHAR(30)"),
        ("preference_mode", "VARCHAR(10)"),
    ],
    "timetables": [
        ("generation_mode", "VARCHAR(20) NOT NULL DEFAULT 'SEMESTER'"),
        ("semester_numbers_json", "JSON"),
        ("solver_status", "VARCHAR(20)"),
        ("objective_score", "FLOAT"),
        ("config_snapshot_json", "JSON"),
        ("version_number", "INTEGER NOT NULL DEFAULT 1"),
        ("parent_timetable_id", "CHAR(36)"),
        ("approval_status", "VARCHAR(30) NOT NULL DEFAULT 'DRAFT'"),
        ("approved_by", "VARCHAR(100)"),
        ("approved_at", "DATETIME"),
        ("approval_comments", "TEXT"),
        ("published_at", "DATETIME"),
    ],
    "timetable_slots": [
        ("room_id", "CHAR(36)"),
        ("supporting_faculty_id", "CHAR(36)"),
        ("session_type", "VARCHAR(20) NOT NULL DEFAULT 'THEORY'"),
        ("is_locked", "BOOLEAN NOT NULL DEFAULT 0"),
        ("lock_scope", "VARCHAR(20)"),
        ("is_fixed_activity", "BOOLEAN NOT NULL DEFAULT 0"),
        ("activity_label", "VARCHAR(100)"),
    ],
}


def run_idempotent_migrations(eng: Engine) -> dict[str, list[str]]:
    """
    Safely creates new tables and adds additive columns to existing tables
    without modifying or deleting any existing records.
    """
    added: dict[str, list[str]] = {}
    Base.metadata.create_all(bind=eng)

    with eng.begin() as conn:
        for table_name, columns in ADDITIVE_COLUMNS.items():
            existing_cols = {
                row[1]
                for row in conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
            }
            for col_name, col_def in columns:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"))
                    added.setdefault(table_name, []).append(col_name)

        # Backfill solver_status on existing GENERATED timetables where NULL
        conn.execute(
            text(
                "UPDATE timetables SET solver_status = 'FEASIBLE' "
                "WHERE status = 'GENERATED' AND solver_status IS NULL"
            )
        )

    return added


def seed_defaults(db: Session) -> None:
    """
    Seeds baseline configurable academic structures, default LTPC rule,
    time slot config, and clearly labeled synthetic classrooms/labs when empty.
    Never overwrites or removes existing records.
    """
    dept = db.query(Department).filter_by(code="AIML").first()
    if not dept:
        dept = Department(
            code="AIML",
            name="Artificial Intelligence and Machine Learning",
            hod_name="HOD - AIML (Placeholder)",
        )
        db.add(dept)
        db.flush()

    prog = db.query(Program).filter_by(code="BTECH-AIML").first()
    if not prog:
        prog = Program(
            department_id=dept.id,
            code="BTECH-AIML",
            name="B.Tech in Artificial Intelligence and Machine Learning",
            degree_type="B.Tech",
        )
        db.add(prog)
        db.flush()

    reg = db.query(AcademicRegulation).filter_by(code="AUS24").first()
    if not reg:
        reg = AcademicRegulation(
            code="AUS24",
            name="Aditya University Curriculum Regulation 2024",
            effective_from_year="2024-25",
        )
        db.add(reg)
        db.flush()

    ay = db.query(AcademicYear).filter_by(label="2026-27").first()
    if not ay:
        ay = AcademicYear(label="2026-27", is_active=True)
        db.add(ay)
        db.flush()

    for sem_num, sem_label in [(4, "IV Semester"), (6, "VI Semester"), (3, "III Semester"), (5, "V Semester")]:
        existing_sem = (
            db.query(Semester)
            .filter_by(academic_year_id=ay.id, program_id=prog.id, semester_number=sem_num)
            .first()
        )
        if not existing_sem:
            db.add(
                Semester(
                    academic_year_id=ay.id,
                    program_id=prog.id,
                    regulation_id=reg.id,
                    semester_number=sem_num,
                    label=sem_label,
                    is_active=True,
                )
            )

    default_rule = db.query(LTPCConversionRule).filter_by(name="AUS24 Standard (1L=1h, 1T=1h, 1P=2h)").first()
    if not default_rule:
        db.add(
            LTPCConversionRule(
                regulation_id=reg.id,
                name="AUS24 Standard (1L=1h, 1T=1h, 1P=2h)",
                lecture_multiplier=1,
                tutorial_multiplier=1,
                practical_multiplier=2,
                practical_block_size=2,
                is_default=True,
                is_approved=True,
            )
        )

    default_ts = db.query(TimeSlotConfig).filter_by(name="Standard 7-Period Day (6 Days)").first()
    if not default_ts:
        db.add(
            TimeSlotConfig(
                name="Standard 7-Period Day (6 Days)",
                day_count=6,
                periods_per_day=7,
                period_timings_json=[
                    {"index": 0, "label": "P1", "start": "09:10", "end": "10:00", "session": "MORNING"},
                    {"index": 1, "label": "P2", "start": "10:00", "end": "10:50", "session": "MORNING"},
                    {"index": 2, "label": "P3", "start": "11:00", "end": "11:50", "session": "MORNING"},
                    {"index": 3, "label": "P4", "start": "11:50", "end": "12:40", "session": "MORNING"},
                    {"index": 4, "label": "P5", "start": "13:30", "end": "14:20", "session": "AFTERNOON"},
                    {"index": 5, "label": "P6", "start": "14:20", "end": "15:10", "session": "AFTERNOON"},
                    {"index": 6, "label": "P7", "start": "15:10", "end": "16:00", "session": "AFTERNOON"},
                ],
                lunch_period_index=None,  # Lunch occurs between P4 (12:40) and P5 (13:30)
                breaks_json=[{"after_period": 1, "label": "Short Break", "minutes": 10}, {"after_period": 3, "label": "Lunch Break", "minutes": 50}],
                is_default=True,
            )
        )

    # Seed clearly labeled synthetic classrooms and labs only if rooms table is empty
    if db.query(Room).count() == 0:
        synthetic_rooms = [
            Room(code="SYN-CR-101", name="[Synthetic] Lecture Hall 101", room_type="CLASSROOM", capacity=70, department_id=dept.id, building="Block A", is_synthetic=True),
            Room(code="SYN-CR-102", name="[Synthetic] Lecture Hall 102", room_type="CLASSROOM", capacity=70, department_id=dept.id, building="Block A", is_synthetic=True),
            Room(code="SYN-CR-103", name="[Synthetic] Lecture Hall 103", room_type="CLASSROOM", capacity=70, department_id=dept.id, building="Block A", is_synthetic=True),
            Room(code="SYN-CR-104", name="[Synthetic] Lecture Hall 104", room_type="CLASSROOM", capacity=70, department_id=dept.id, building="Block A", is_synthetic=True),
            Room(code="SYN-CR-105", name="[Synthetic] Lecture Hall 105", room_type="CLASSROOM", capacity=70, department_id=dept.id, building="Block A", is_synthetic=True),
            Room(code="SYN-CR-106", name="[Synthetic] Lecture Hall 106", room_type="CLASSROOM", capacity=70, department_id=dept.id, building="Block A", is_synthetic=True),
            Room(code="SYN-CR-107", name="[Synthetic] Lecture Hall 107", room_type="CLASSROOM", capacity=70, department_id=dept.id, building="Block A", is_synthetic=True),
            Room(code="SYN-CR-108", name="[Synthetic] Lecture Hall 108", room_type="CLASSROOM", capacity=70, department_id=dept.id, building="Block A", is_synthetic=True),
            Room(code="SYN-LAB-01", name="[Synthetic] AI & ML Lab 1", room_type="LABORATORY", capacity=70, department_id=dept.id, building="Lab Wing", equipment_tags_json=["GPU", "Python"], is_synthetic=True),
            Room(code="SYN-LAB-02", name="[Synthetic] AI & ML Lab 2", room_type="LABORATORY", capacity=70, department_id=dept.id, building="Lab Wing", equipment_tags_json=["GPU", "Systems"], is_synthetic=True),
            Room(code="SYN-LAB-03", name="[Synthetic] Computing Lab 3", room_type="LABORATORY", capacity=70, department_id=dept.id, building="Lab Wing", equipment_tags_json=["Networks", "OS"], is_synthetic=True),
        ]
        db.add_all(synthetic_rooms)

    # Link existing Fall 2026 sections without department_id to AIML department / program if unset
    for sec in db.query(Section).filter(Section.department_id.is_(None)).all():
        sec.department_id = dept.id
        sec.program_id = prog.id
        sec.academic_year_id = ay.id

    db.commit()

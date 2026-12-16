import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    CHAR,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import relationship
from backend.app.db.base import Base


def new_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def default_availability_matrix() -> list[list[bool]]:
    return [[True] * 7 for _ in range(6)]


# ============================================================================
# LEGACY / CORE PRESERVED TABLES (timetable.db) + ADDITIVE COLUMNS
# ============================================================================


class Faculty(Base):
    __tablename__ = "faculty"

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    name = Column(String(100), nullable=False)
    email = Column(String(120), nullable=False, unique=True)
    department = Column(String(50), nullable=False)
    max_weekly_hours = Column(Integer, nullable=False, default=24)
    max_consecutive_periods = Column(Integer, nullable=False, default=3)
    availability_matrix = Column(JSON, nullable=False, default=default_availability_matrix)
    magic_link_token = Column(CHAR(36), nullable=True, unique=True, index=True, default=new_uuid)
    # Additive metadata
    designation = Column(String(60), nullable=True)
    eligible_lab_support = Column(Boolean, nullable=False, default=True)
    is_active = Column(Boolean, nullable=False, default=True)

    availabilities = relationship("FacultyAvailability", back_populates="faculty", cascade="all, delete-orphan")
    assignments = relationship(
        "SectionSubjectAssignment",
        back_populates="faculty",
        foreign_keys="SectionSubjectAssignment.faculty_id",
        cascade="all, delete-orphan",
    )


class FacultyAvailability(Base):
    __tablename__ = "faculty_availability"
    __table_args__ = (UniqueConstraint("faculty_id", "day", "period", name="uq_faculty_day_period"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    faculty_id = Column(CHAR(36), ForeignKey("faculty.id", ondelete="CASCADE"), nullable=False, index=True)
    day = Column(Integer, nullable=False)
    period = Column(Integer, nullable=False)
    is_available = Column(Boolean, nullable=False, default=True)

    faculty = relationship("Faculty", back_populates="availabilities")


class Section(Base):
    __tablename__ = "sections"

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    name = Column(String(50), nullable=False, unique=True)
    category = Column(String(30), nullable=False, default="NORMAL")
    is_six_day = Column(Boolean, nullable=False, default=False)
    working_days = Column(JSON, nullable=False, default=lambda: [0, 1, 2, 3, 4])
    periods_per_day = Column(Integer, nullable=False, default=7)
    # Additive academic hierarchy & group columns
    department_id = Column(CHAR(36), ForeignKey("departments.id"), nullable=True)
    program_id = Column(CHAR(36), ForeignKey("programs.id"), nullable=True)
    academic_year_id = Column(CHAR(36), ForeignKey("academic_years.id"), nullable=True)
    semester_number = Column(Integer, nullable=True)
    student_strength = Column(Integer, nullable=False, default=60)
    parent_section_id = Column(CHAR(36), ForeignKey("sections.id"), nullable=True)
    group_code = Column(String(40), nullable=True)
    default_room_id = Column(CHAR(36), ForeignKey("rooms.id"), nullable=True)

    assignments = relationship("SectionSubjectAssignment", back_populates="section", cascade="all, delete-orphan")


class Subject(Base):
    __tablename__ = "subjects"

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    name = Column(String(100), nullable=False)
    code = Column(String(20), nullable=False, unique=True)
    is_heavy_analytical = Column(Boolean, nullable=False, default=False)
    preferred_max_daily_hours = Column(Integer, nullable=False, default=2)
    # Additive LTPC & preference columns
    regulation_id = Column(CHAR(36), ForeignKey("academic_regulations.id"), nullable=True)
    semester_number = Column(Integer, nullable=True)
    course_category = Column(String(30), nullable=True)
    lecture_credits = Column(Integer, nullable=False, default=3)
    tutorial_credits = Column(Integer, nullable=False, default=0)
    practical_credits = Column(Integer, nullable=False, default=0)
    total_credits = Column(Integer, nullable=False, default=3)
    weekly_lectures = Column(Integer, nullable=True)
    weekly_tutorials = Column(Integer, nullable=True)
    weekly_practicals = Column(Integer, nullable=True)
    practical_block_size = Column(Integer, nullable=False, default=2)
    ltpc_confirmed = Column(Boolean, nullable=False, default=True)
    time_preference = Column(String(30), nullable=False, default="NONE")  # NONE, MORNING, AFTERNOON, FIXED, RESTRICTED
    preference_mode = Column(String(10), nullable=False, default="SOFT")  # HARD, SOFT
    preferred_periods_json = Column(JSON, nullable=True)
    restricted_periods_json = Column(JSON, nullable=True)
    fixed_slots_json = Column(JSON, nullable=True)
    requires_lab = Column(Boolean, nullable=False, default=False)
    requires_supporting_faculty = Column(Boolean, nullable=False, default=False)

    assignments = relationship("SectionSubjectAssignment", back_populates="subject", cascade="all, delete-orphan")


class SectionSubjectAssignment(Base):
    __tablename__ = "section_subject_assignments"
    __table_args__ = (UniqueConstraint("section_id", "subject_id", name="uq_section_subject"),)

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    section_id = Column(CHAR(36), ForeignKey("sections.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(CHAR(36), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    faculty_id = Column(CHAR(36), ForeignKey("faculty.id", ondelete="CASCADE"), nullable=False, index=True)
    weekly_hours = Column(Integer, nullable=False, default=5)
    allow_consecutive_double = Column(Boolean, nullable=False, default=False)
    # Additive fields for LTPC / Lab / Room / Supporting Faculty
    offering_id = Column(CHAR(36), ForeignKey("course_offerings.id"), nullable=True)
    supporting_faculty_id = Column(CHAR(36), ForeignKey("faculty.id"), nullable=True)
    room_id = Column(CHAR(36), ForeignKey("rooms.id"), nullable=True)
    lab_room_id = Column(CHAR(36), ForeignKey("rooms.id"), nullable=True)
    academic_term = Column(String(50), nullable=True)
    lecture_hours_override = Column(Integer, nullable=True)
    tutorial_hours_override = Column(Integer, nullable=True)
    practical_hours_override = Column(Integer, nullable=True)
    practical_block_size = Column(Integer, nullable=True)
    time_preference = Column(String(30), nullable=True)
    preference_mode = Column(String(10), nullable=True)

    section = relationship("Section", back_populates="assignments")
    subject = relationship("Subject", back_populates="assignments")
    faculty = relationship("Faculty", back_populates="assignments", foreign_keys=[faculty_id])
    supporting_faculty = relationship("Faculty", foreign_keys=[supporting_faculty_id])


class Timetable(Base):
    __tablename__ = "timetables"

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    academic_term = Column(String(50), nullable=False)
    status = Column(String(20), nullable=False, default="GENERATED")
    execution_time_ms = Column(Float, nullable=True)
    created_at = Column(DateTime, nullable=True, server_default=func.current_timestamp())
    # Additive workflow, solver status, versioning & approval columns
    generation_mode = Column(String(20), nullable=False, default="SEMESTER")  # SEMESTER | DEPARTMENT
    semester_numbers_json = Column(JSON, nullable=True)
    solver_status = Column(String(20), nullable=True)  # OPTIMAL | FEASIBLE | INFEASIBLE | UNKNOWN
    objective_score = Column(Float, nullable=True)
    config_snapshot_json = Column(JSON, nullable=True)
    version_number = Column(Integer, nullable=False, default=1)
    parent_timetable_id = Column(CHAR(36), nullable=True)
    approval_status = Column(String(30), nullable=False, default="DRAFT")  # DRAFT | PENDING_APPROVAL | APPROVED | REJECTED | PUBLISHED
    approved_by = Column(String(100), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    approval_comments = Column(Text, nullable=True)
    published_at = Column(DateTime, nullable=True)

    slots = relationship("TimetableSlot", back_populates="timetable", cascade="all, delete-orphan")
    infeasibility_reports = relationship("InfeasibilityReport", back_populates="timetable", cascade="all, delete-orphan")


class TimetableSlot(Base):
    __tablename__ = "timetable_slots"
    __table_args__ = (
        UniqueConstraint("timetable_id", "section_id", "day_of_week", "period_index", name="uq_section_slot"),
        UniqueConstraint("timetable_id", "faculty_id", "day_of_week", "period_index", name="uq_faculty_slot"),
    )

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    timetable_id = Column(CHAR(36), ForeignKey("timetables.id", ondelete="CASCADE"), nullable=False, index=True)
    section_id = Column(CHAR(36), ForeignKey("sections.id"), nullable=False, index=True)
    faculty_id = Column(CHAR(36), ForeignKey("faculty.id"), nullable=False, index=True)
    subject_id = Column(CHAR(36), ForeignKey("subjects.id"), nullable=False, index=True)
    day_of_week = Column(Integer, nullable=False)
    period_index = Column(Integer, nullable=False)
    # Additive room, supporting faculty, session type, locking & fixed activity columns
    room_id = Column(CHAR(36), ForeignKey("rooms.id"), nullable=True)
    supporting_faculty_id = Column(CHAR(36), ForeignKey("faculty.id"), nullable=True)
    session_type = Column(String(20), nullable=False, default="THEORY")  # THEORY | TUTORIAL | LAB | FIXED_ACTIVITY
    is_locked = Column(Boolean, nullable=False, default=False)
    lock_scope = Column(String(20), nullable=True)  # CELL | SUBJECT | SECTION
    is_fixed_activity = Column(Boolean, nullable=False, default=False)
    activity_label = Column(String(100), nullable=True)

    timetable = relationship("Timetable", back_populates="slots")


class InfeasibilityReport(Base):
    __tablename__ = "infeasibility_reports"

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    timetable_id = Column(CHAR(36), ForeignKey("timetables.id", ondelete="CASCADE"), nullable=False)
    bottleneck_type = Column(String(50), nullable=False)
    diagnostic_payload = Column(JSON, nullable=False)

    timetable = relationship("Timetable", back_populates="infeasibility_reports")


# ============================================================================
# ADDITIVE ACADEMIC, LTPC, CURRICULUM, ROOM, TIME SLOT & WORKFLOW TABLES
# ============================================================================


class Department(Base):
    __tablename__ = "departments"

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    code = Column(String(20), nullable=False, unique=True)
    name = Column(String(120), nullable=False)
    hod_name = Column(String(100), nullable=True)


class Program(Base):
    __tablename__ = "programs"

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    department_id = Column(CHAR(36), ForeignKey("departments.id"), nullable=False)
    code = Column(String(30), nullable=False, unique=True)
    name = Column(String(120), nullable=False)
    degree_type = Column(String(30), nullable=False, default="B.Tech")


class AcademicRegulation(Base):
    __tablename__ = "academic_regulations"

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    code = Column(String(30), nullable=False, unique=True)
    name = Column(String(120), nullable=False)
    effective_from_year = Column(String(20), nullable=True)


class AcademicYear(Base):
    __tablename__ = "academic_years"

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    label = Column(String(30), nullable=False, unique=True)  # e.g., 2026-27
    is_active = Column(Boolean, nullable=False, default=True)


class Semester(Base):
    __tablename__ = "semesters"
    __table_args__ = (UniqueConstraint("academic_year_id", "program_id", "semester_number", name="uq_year_prog_sem"),)

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    academic_year_id = Column(CHAR(36), ForeignKey("academic_years.id"), nullable=False)
    program_id = Column(CHAR(36), ForeignKey("programs.id"), nullable=False)
    regulation_id = Column(CHAR(36), ForeignKey("academic_regulations.id"), nullable=True)
    semester_number = Column(Integer, nullable=False)
    label = Column(String(40), nullable=False)  # e.g., IV Semester, VI Semester
    is_active = Column(Boolean, nullable=False, default=True)


class LTPCConversionRule(Base):
    __tablename__ = "ltpc_conversion_rules"

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    regulation_id = Column(CHAR(36), ForeignKey("academic_regulations.id"), nullable=True)
    name = Column(String(80), nullable=False, unique=True)
    lecture_multiplier = Column(Integer, nullable=False, default=1)  # periods per L credit
    tutorial_multiplier = Column(Integer, nullable=False, default=1)  # periods per T credit
    practical_multiplier = Column(Integer, nullable=False, default=2)  # periods per P credit
    practical_block_size = Column(Integer, nullable=False, default=2)  # consecutive periods per lab block
    is_default = Column(Boolean, nullable=False, default=False)
    is_approved = Column(Boolean, nullable=False, default=True)


class CurriculumCourse(Base):
    __tablename__ = "curriculum_courses"
    __table_args__ = (UniqueConstraint("regulation_id", "course_code", "semester_number", name="uq_reg_course_sem"),)

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    regulation_id = Column(CHAR(36), ForeignKey("academic_regulations.id"), nullable=True)
    program_code = Column(String(30), nullable=False, default="B.Tech-AIML")
    semester_number = Column(Integer, nullable=True)
    course_code = Column(String(30), nullable=False, index=True)
    course_title = Column(String(180), nullable=False)
    category = Column(String(30), nullable=True)  # MCC, MDC, AEC, SEC, VAC, UEC, MSC, MC, SI, PROJ
    level = Column(String(20), nullable=True)  # FC, IC, AC
    l = Column(Integer, nullable=False, default=0)
    t = Column(Integer, nullable=False, default=0)
    p = Column(Integer, nullable=False, default=0)
    c = Column(Integer, nullable=False, default=0)
    declared_total_hours = Column(Integer, nullable=True)
    prerequisites = Column(String(200), nullable=True)
    description = Column(Text, nullable=True)
    outcomes_json = Column(JSON, nullable=True)
    units_json = Column(JSON, nullable=True)
    textbooks_json = Column(JSON, nullable=True)
    references_json = Column(JSON, nullable=True)
    minor_stream = Column(String(100), nullable=True)
    source_pdf = Column(String(200), nullable=True)
    source_page = Column(Integer, nullable=True)
    extraction_confidence = Column(Float, nullable=True)
    is_verified = Column(Boolean, nullable=False, default=False)


class CourseOffering(Base):
    __tablename__ = "course_offerings"
    __table_args__ = (UniqueConstraint("semester_id", "subject_id", name="uq_semester_subject_offering"),)

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    semester_id = Column(CHAR(36), ForeignKey("semesters.id"), nullable=False)
    curriculum_course_id = Column(CHAR(36), ForeignKey("curriculum_courses.id"), nullable=True)
    subject_id = Column(CHAR(36), ForeignKey("subjects.id"), nullable=False)
    is_offered = Column(Boolean, nullable=False, default=True)
    ltpc_rule_id = Column(CHAR(36), ForeignKey("ltpc_conversion_rules.id"), nullable=True)
    weekly_lectures = Column(Integer, nullable=False, default=3)
    weekly_tutorials = Column(Integer, nullable=False, default=0)
    weekly_practicals = Column(Integer, nullable=False, default=0)
    practical_block_size = Column(Integer, nullable=False, default=2)
    time_preference = Column(String(30), nullable=False, default="NONE")
    preference_mode = Column(String(10), nullable=False, default="SOFT")
    ltpc_status = Column(String(30), nullable=False, default="CONFIRMED")  # CONFIRMED | PENDING_CONFIRMATION


class Room(Base):
    __tablename__ = "rooms"

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    code = Column(String(30), nullable=False, unique=True)
    name = Column(String(100), nullable=False)
    room_type = Column(String(20), nullable=False, default="CLASSROOM")  # CLASSROOM | LABORATORY | SEMINAR
    capacity = Column(Integer, nullable=False, default=70)
    department_id = Column(CHAR(36), ForeignKey("departments.id"), nullable=True)
    building = Column(String(60), nullable=True)
    availability_matrix = Column(JSON, nullable=False, default=default_availability_matrix)
    equipment_tags_json = Column(JSON, nullable=True)
    is_synthetic = Column(Boolean, nullable=False, default=False)


class TimeSlotConfig(Base):
    __tablename__ = "time_slot_configs"

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    name = Column(String(80), nullable=False, unique=True)
    day_count = Column(Integer, nullable=False, default=6)
    periods_per_day = Column(Integer, nullable=False, default=7)
    period_timings_json = Column(JSON, nullable=False)
    lunch_period_index = Column(Integer, nullable=True)  # e.g., break after period 3 (between index 3 and 4)
    breaks_json = Column(JSON, nullable=True)
    is_default = Column(Boolean, nullable=False, default=False)


class FixedActivity(Base):
    __tablename__ = "fixed_activities"

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    semester_id = Column(CHAR(36), ForeignKey("semesters.id"), nullable=True)
    section_id = Column(CHAR(36), ForeignKey("sections.id"), nullable=True)  # NULL => applies to all sections in semester
    day_of_week = Column(Integer, nullable=False)
    period_index = Column(Integer, nullable=False)
    label = Column(String(100), nullable=False)
    activity_type = Column(String(30), nullable=False, default="INSTITUTIONAL")  # LUNCH | INSTITUTIONAL | FIXED_CLASS
    blocks_room = Column(Boolean, nullable=False, default=False)


class TimetableEditLog(Base):
    __tablename__ = "timetable_edit_logs"

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    timetable_id = Column(CHAR(36), ForeignKey("timetables.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_role = Column(String(30), nullable=False)
    actor_name = Column(String(100), nullable=False, default="System")
    action_type = Column(String(40), nullable=False)
    slot_id = Column(CHAR(36), nullable=True)
    before_json = Column(JSON, nullable=True)
    after_json = Column(JSON, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utc_now)


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id = Column(CHAR(36), primary_key=True, default=new_uuid)
    import_type = Column(String(40), nullable=False)  # FACULTY | SECTIONS | SUBJECTS | ASSIGNMENTS | ROOMS | CURRICULUM_PDF | TIMETABLE
    filename = Column(String(200), nullable=False)
    source_path = Column(String(300), nullable=True)
    status = Column(String(30), nullable=False, default="COMPLETED")  # PREVIEWED | COMPLETED | ROLLED_BACK | FAILED
    mapping_profile_json = Column(JSON, nullable=True)
    summary_json = Column(JSON, nullable=True)
    created_records_json = Column(JSON, nullable=True)
    rolled_back_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utc_now)

from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class DepartmentCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=20)
    name: str = Field(..., min_length=1, max_length=120)
    hod_name: Optional[str] = None


class ProgramCreate(BaseModel):
    department_id: str
    code: str = Field(..., min_length=1, max_length=30)
    name: str = Field(..., min_length=1, max_length=120)
    degree_type: str = "B.Tech"


class RegulationCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=30)
    name: str = Field(..., min_length=1, max_length=120)
    effective_from_year: Optional[str] = None


class AcademicYearCreate(BaseModel):
    label: str = Field(..., min_length=1, max_length=30)
    is_active: bool = True


class SemesterCreate(BaseModel):
    academic_year_id: str
    program_id: str
    regulation_id: Optional[str] = None
    semester_number: int = Field(..., ge=1, le=12)
    label: str
    is_active: bool = True


class LTPCConversionRuleCreate(BaseModel):
    regulation_id: Optional[str] = None
    name: str
    lecture_multiplier: int = Field(1, ge=0, le=6)
    tutorial_multiplier: int = Field(1, ge=0, le=6)
    practical_multiplier: int = Field(2, ge=0, le=6)
    practical_block_size: int = Field(2, ge=1, le=4)
    is_default: bool = False
    is_approved: bool = True


class LTPCPreviewRequest(BaseModel):
    l: int = Field(..., ge=0)
    t: int = Field(..., ge=0)
    p: int = Field(..., ge=0)
    c: int = Field(..., ge=0)
    declared_total_hours: Optional[int] = None
    rule_id: Optional[str] = None
    weekly_lectures_override: Optional[int] = None
    weekly_tutorials_override: Optional[int] = None
    weekly_practicals_override: Optional[int] = None
    practical_block_size_override: Optional[int] = None
    is_confirmed: bool = True


class FacultyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., min_length=3, max_length=120)
    department: str = Field(..., min_length=1, max_length=50)
    max_weekly_hours: int = Field(24, ge=1, le=48)
    max_consecutive_periods: int = Field(3, ge=1, le=7)
    availability_matrix: list[list[bool]] = Field(default_factory=lambda: [[True] * 7 for _ in range(6)])
    designation: Optional[str] = None
    eligible_lab_support: bool = True
    is_active: bool = True


class FacultyUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    department: Optional[str] = None
    max_weekly_hours: Optional[int] = Field(None, ge=1, le=48)
    max_consecutive_periods: Optional[int] = Field(None, ge=1, le=7)
    availability_matrix: Optional[list[list[bool]]] = None
    designation: Optional[str] = None
    eligible_lab_support: Optional[bool] = None
    is_active: Optional[bool] = None


class SectionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    category: str = "NORMAL"
    is_six_day: bool = False
    working_days: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])
    periods_per_day: int = Field(7, ge=1, le=10)
    department_id: Optional[str] = None
    program_id: Optional[str] = None
    academic_year_id: Optional[str] = None
    semester_number: Optional[int] = None
    student_strength: int = Field(60, ge=1, le=300)
    parent_section_id: Optional[str] = None
    group_code: Optional[str] = None
    default_room_id: Optional[str] = None


class SectionUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    is_six_day: Optional[bool] = None
    working_days: Optional[list[int]] = None
    periods_per_day: Optional[int] = Field(None, ge=1, le=10)
    semester_number: Optional[int] = None
    student_strength: Optional[int] = Field(None, ge=1, le=300)
    parent_section_id: Optional[str] = None
    group_code: Optional[str] = None
    default_room_id: Optional[str] = None


class SubjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    code: str = Field(..., min_length=1, max_length=20)
    is_heavy_analytical: bool = False
    preferred_max_daily_hours: int = Field(2, ge=1, le=6)
    regulation_id: Optional[str] = None
    semester_number: Optional[int] = None
    course_category: Optional[str] = None
    lecture_credits: int = Field(3, ge=0)
    tutorial_credits: int = Field(0, ge=0)
    practical_credits: int = Field(0, ge=0)
    total_credits: int = Field(3, ge=0)
    weekly_lectures: Optional[int] = Field(None, ge=0)
    weekly_tutorials: Optional[int] = Field(None, ge=0)
    weekly_practicals: Optional[int] = Field(None, ge=0)
    practical_block_size: int = Field(2, ge=1, le=4)
    ltpc_confirmed: bool = True
    time_preference: Literal["NONE", "MORNING", "AFTERNOON", "FIXED", "RESTRICTED"] = "NONE"
    preference_mode: Literal["HARD", "SOFT"] = "SOFT"
    preferred_periods_json: Optional[list[int]] = None
    restricted_periods_json: Optional[list[int]] = None
    fixed_slots_json: Optional[list[dict[str, int]]] = None
    requires_lab: bool = False
    requires_supporting_faculty: bool = False


class SubjectUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    is_heavy_analytical: Optional[bool] = None
    preferred_max_daily_hours: Optional[int] = Field(None, ge=1, le=6)
    semester_number: Optional[int] = None
    course_category: Optional[str] = None
    lecture_credits: Optional[int] = Field(None, ge=0)
    tutorial_credits: Optional[int] = Field(None, ge=0)
    practical_credits: Optional[int] = Field(None, ge=0)
    total_credits: Optional[int] = Field(None, ge=0)
    weekly_lectures: Optional[int] = Field(None, ge=0)
    weekly_tutorials: Optional[int] = Field(None, ge=0)
    weekly_practicals: Optional[int] = Field(None, ge=0)
    practical_block_size: Optional[int] = Field(None, ge=1, le=4)
    ltpc_confirmed: Optional[bool] = None
    time_preference: Optional[Literal["NONE", "MORNING", "AFTERNOON", "FIXED", "RESTRICTED"]] = None
    preference_mode: Optional[Literal["HARD", "SOFT"]] = None
    preferred_periods_json: Optional[list[int]] = None
    restricted_periods_json: Optional[list[int]] = None
    fixed_slots_json: Optional[list[dict[str, int]]] = None
    requires_lab: Optional[bool] = None
    requires_supporting_faculty: Optional[bool] = None


class AssignmentCreate(BaseModel):
    section_id: str
    subject_id: str
    faculty_id: str
    weekly_hours: int = Field(4, ge=1, le=20)
    allow_consecutive_double: bool = False
    supporting_faculty_id: Optional[str] = None
    room_id: Optional[str] = None
    lab_room_id: Optional[str] = None
    academic_term: Optional[str] = None
    lecture_hours_override: Optional[int] = Field(None, ge=0)
    tutorial_hours_override: Optional[int] = Field(None, ge=0)
    practical_hours_override: Optional[int] = Field(None, ge=0)
    practical_block_size: Optional[int] = Field(None, ge=1, le=4)
    time_preference: Optional[Literal["NONE", "MORNING", "AFTERNOON", "FIXED", "RESTRICTED"]] = None
    preference_mode: Optional[Literal["HARD", "SOFT"]] = None


class RoomCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=30)
    name: str = Field(..., min_length=1, max_length=100)
    room_type: Literal["CLASSROOM", "LABORATORY", "SEMINAR"] = "CLASSROOM"
    capacity: int = Field(70, ge=1, le=500)
    department_id: Optional[str] = None
    building: Optional[str] = None
    availability_matrix: list[list[bool]] = Field(default_factory=lambda: [[True] * 7 for _ in range(6)])
    equipment_tags_json: Optional[list[str]] = None
    is_synthetic: bool = False


class FixedActivityCreate(BaseModel):
    semester_id: Optional[str] = None
    section_id: Optional[str] = None
    day_of_week: int = Field(..., ge=0, le=6)
    period_index: int = Field(..., ge=0, le=9)
    label: str = Field(..., min_length=1, max_length=100)
    activity_type: Literal["LUNCH", "INSTITUTIONAL", "FIXED_CLASS"] = "INSTITUTIONAL"
    blocks_room: bool = False


class ObjectiveWeights(BaseModel):
    faculty_utilization: int = Field(10, ge=0, le=100)
    minimize_student_gaps: int = Field(20, ge=0, le=100)
    even_subject_spread: int = Field(12, ge=0, le=100)
    subject_time_preferences: int = Field(15, ge=0, le=100)
    lab_efficiency: int = Field(10, ge=0, le=100)
    faculty_workload_balance: int = Field(8, ge=0, le=100)
    room_utilization: int = Field(5, ge=0, le=100)


class ReadinessRequest(BaseModel):
    section_ids: Optional[list[str]] = None
    semester_numbers: Optional[list[int]] = None
    enforce_rooms: bool = True
    ltpc_rule_id: Optional[str] = None


class GenerateTimetableRequest(BaseModel):
    academic_term: str = "Fall 2026"
    generation_mode: Literal["SEMESTER", "DEPARTMENT"] = "SEMESTER"
    semester_numbers: Optional[list[int]] = None
    section_ids: Optional[list[str]] = None
    max_time_seconds: float = Field(20.0, ge=1.0, le=120.0)
    enforce_rooms: bool = True
    weights: ObjectiveWeights = Field(default_factory=ObjectiveWeights)
    base_timetable_id: Optional[str] = None  # When regenerating partially from an existing timetable
    respect_locks: bool = True
    ltpc_rule_id: Optional[str] = None


class ManualSlotUpdateRequest(BaseModel):
    day_of_week: Optional[int] = Field(None, ge=0, le=6)
    period_index: Optional[int] = Field(None, ge=0, le=9)
    subject_id: Optional[str] = None
    faculty_id: Optional[str] = None
    supporting_faculty_id: Optional[str] = None
    room_id: Optional[str] = None
    actor_name: str = "Coordinator"


class LockToggleRequest(BaseModel):
    is_locked: bool
    lock_scope: Literal["CELL", "SUBJECT", "SECTION"] = "CELL"
    slot_id: Optional[str] = None
    section_id: Optional[str] = None
    subject_id: Optional[str] = None
    actor_name: str = "Coordinator"


class ApprovalActionRequest(BaseModel):
    action: Literal["REQUEST_APPROVAL", "APPROVE", "REJECT", "PUBLISH", "RESTORE"]
    actor_name: str = "HOD"
    comments: Optional[str] = None

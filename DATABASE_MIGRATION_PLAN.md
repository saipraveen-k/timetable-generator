# Database Migration Plan

## 1. Principles

- **Zero destructive changes:** Preserve all 8 original tables (`faculty`, `faculty_availability`, `sections`, `subjects`, `section_subject_assignments`, `timetables`, `timetable_slots`, `infeasibility_reports`) and all existing `Fall 2026` rows in [timetable.db](timetable.db).
- **Additive schema evolution:** New columns on existing tables use `ALTER TABLE ... ADD COLUMN` with safe defaults or nullable definitions; new concepts live in dedicated normalized tables.
- **Database portability:** Configured via `DATABASE_URL` (default `sqlite:///./timetable.db`), allowing future migration to PostgreSQL or MongoDB via repository abstraction without rewriting solver logic.

## 2. Existing Schema Preserved

- `faculty`, `faculty_availability`, `sections`, `subjects`, `section_subject_assignments`, `timetables`, `timetable_slots`, `infeasibility_reports` — all primary keys (`CHAR(36)` / `INTEGER`), foreign keys, and unique indexes (`uq_faculty_day_period`, `uq_section_subject`, `uq_section_slot`, `uq_faculty_slot`) remain intact.

## 3. Additive Extensions (Migration `0001_academic_rebuild`)

### Additive Columns on Existing Tables
- **`sections`**: `department_id`, `program_id`, `academic_year_id`, `semester_number`, `student_strength` (default `60`), `parent_section_id`, `group_code` (e.g., `T1`, `T2`, `MINOR-CS`), `default_room_id`.
- **`subjects`**: `regulation_id`, `semester_number`, `course_category` (MCC/MDC/AEC/SEC/VAC/UEC/MSC/MC), `lecture_credits` (`L`), `tutorial_credits` (`T`), `practical_credits` (`P`), `total_credits` (`C`), `weekly_lectures`, `weekly_tutorials`, `weekly_practicals`, `practical_block_size` (default `2`), `ltpc_confirmed` (boolean), `time_preference` (`NONE`/`MORNING`/`AFTERNOON`/`FIXED`/`RESTRICTED`), `preference_mode` (`HARD`/`SOFT`), `preferred_periods_json`, `restricted_periods_json`, `fixed_slots_json`, `requires_lab` (boolean), `requires_supporting_faculty` (boolean).
- **`section_subject_assignments`**: `offering_id`, `supporting_faculty_id`, `room_id`, `session_type` (`THEORY`/`TUTORIAL`/`LAB`), `academic_term`.
- **`timetables`**: `generation_mode` (`SEMESTER`/`DEPARTMENT`), `semester_numbers_json`, `solver_status` (`OPTIMAL`/`FEASIBLE`/`INFEASIBLE`/`UNKNOWN`), `objective_score`, `config_snapshot_json`, `version_number` (default `1`), `parent_timetable_id`, `approval_status` (`DRAFT`/`PENDING_APPROVAL`/`APPROVED`/`REJECTED`/`PUBLISHED`), `approved_by`, `approved_at`, `approval_comments`, `published_at`.
- **`timetable_slots`**: `room_id`, `supporting_faculty_id`, `session_type` (`THEORY`/`TUTORIAL`/`LAB`/`FIXED_ACTIVITY`), `is_locked` (boolean), `lock_scope` (`CELL`/`SUBJECT`/`SECTION`), `is_fixed_activity` (boolean), `activity_label`.

### New Tables
1. `departments` (`id`, `code`, `name`, `hod_name`)
2. `programs` (`id`, `department_id`, `code`, `name`, `degree_type`)
3. `academic_regulations` (`id`, `code`, `name`, `effective_from_year`)
4. `academic_years` (`id`, `label`, `is_active`)
5. `semesters` (`id`, `academic_year_id`, `program_id`, `regulation_id`, `semester_number`, `label`, `is_active`)
6. `ltpc_conversion_rules` (`id`, `regulation_id`, `name`, `lecture_multiplier`, `tutorial_multiplier`, `practical_multiplier`, `practical_block_size`, `is_default`, `is_approved`)
7. `curriculum_courses` (`id`, `regulation_id`, `program_code`, `semester_number`, `course_code`, `course_title`, `category`, `level`, `l`, `t`, `p`, `c`, `declared_total_hours`, `prerequisites`, `description`, `outcomes_json`, `units_json`, `textbooks_json`, `references_json`, `minor_stream`, `source_pdf`, `source_page`, `extraction_confidence`, `is_verified`)
8. `course_offerings` (`id`, `semester_id`, `curriculum_course_id`, `subject_id`, `is_offered`, `ltpc_rule_id`, `weekly_lectures`, `weekly_tutorials`, `weekly_practicals`, `practical_block_size`, `time_preference`, `preference_mode`, `ltpc_status`)
9. `rooms` (`id`, `code`, `name`, `room_type` (`CLASSROOM`/`LABORATORY`/`SEMINAR`), `capacity`, `department_id`, `building`, `availability_matrix`, `equipment_tags_json`)
10. `time_slot_configs` (`id`, `name`, `day_count`, `periods_per_day`, `period_timings_json`, `lunch_period_index`, `breaks_json`, `is_default`)
11. `fixed_activities` (`id`, `semester_id`, `section_id`, `day_of_week`, `period_index`, `label`, `activity_type`, `blocks_room`)
12. `timetable_edit_logs` (`id`, `timetable_id`, `actor_role`, `actor_name`, `action_type`, `slot_id`, `before_json`, `after_json`, `created_at`)
13. `import_batches` (`id`, `import_type`, `filename`, `source_path`, `status`, `mapping_profile_json`, `summary_json`, `created_records_json`, `rolled_back_at`, `created_at`)

## 4. Rollback Safety

- `backups/timetable.db.orig` preserves the exact untouched original database.
- Every migration step is idempotent and transactional (`BEGIN ... COMMIT`).
- `import_batches` stores created record IDs so any import batch can be rolled back cleanly.

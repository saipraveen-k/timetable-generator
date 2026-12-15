# Database Schema

The workspace database [timetable.db](../timetable.db) is a SQLite database containing 8 tables and 7 explicit indexes. Every definition below is extracted directly from `sqlite_master` in `timetable.db`.

## Entity-Relationship Diagram

```mermaid
erDiagram
    faculty ||--o{ faculty_availability : "has slots"
    faculty ||--o{ section_subject_assignments : "assigned to"
    sections ||--o{ section_subject_assignments : "requires"
    subjects ||--o{ section_subject_assignments : "covered by"
    timetables ||--o{ timetable_slots : "contains"
    sections ||--o{ timetable_slots : "scheduled in"
    faculty ||--o{ timetable_slots : "teaches"
    subjects ||--o{ timetable_slots : "taught in"
    timetables ||--o{ infeasibility_reports : "diagnoses"

    faculty {
        char_36 id PK
        varchar_100 name
        varchar_120 email UK
        varchar_50 department
        int max_weekly_hours
        int max_consecutive_periods
        json availability_matrix
        char_36 magic_link_token UK
    }

    faculty_availability {
        int id PK
        char_36 faculty_id FK
        int day
        int period
        boolean is_available
    }

    sections {
        char_36 id PK
        varchar_50 name UK
        varchar_30 category
        boolean is_six_day
        json working_days
        int periods_per_day
    }

    subjects {
        char_36 id PK
        varchar_100 name
        varchar_20 code UK
        boolean is_heavy_analytical
        int preferred_max_daily_hours
    }

    section_subject_assignments {
        char_36 id PK
        char_36 section_id FK
        char_36 subject_id FK
        char_36 faculty_id FK
        int weekly_hours
        boolean allow_consecutive_double
    }

    timetables {
        char_36 id PK
        varchar_50 academic_term
        varchar_20 status
        float execution_time_ms
        datetime created_at
    }

    timetable_slots {
        char_36 id PK
        char_36 timetable_id FK
        char_36 section_id FK
        char_36 faculty_id FK
        char_36 subject_id FK
        int day_of_week
        int period_index
    }

    infeasibility_reports {
        char_36 id PK
        char_36 timetable_id FK
        varchar_50 bottleneck_type
        json diagnostic_payload
    }
```

## Table Inventory & Row Counts

Observed counts in `timetable.db`:

| Table | Row Count | Purpose |
| :--- | :---: | :--- |
| `faculty` | 7 | Faculty profiles, teaching limits, 6×7 availability JSON, and magic-link tokens |
| `faculty_availability` | 294 | Normalized per-day, per-period faculty availability (`7 × 6 × 7 = 294`) |
| `sections` | 8 | Student sections/cohorts and their working-day schedules |
| `subjects` | 8 | Course catalog entries and daily load metadata |
| `section_subject_assignments` | 32 | Subject-to-faculty assignments per section with weekly hour targets |
| `timetables` | 1 | Timetable generation runs and execution metadata |
| `timetable_slots` | 160 | Scheduled `(section, faculty, subject, day, period)` entries |
| `infeasibility_reports` | 0 | Diagnostic payloads recorded when timetable generation is infeasible |

---

## Table Definitions

### `faculty`

Stores instructor profiles, workload constraints, and availability data.

| Column | Type | Nullable | Constraints / Indexes |
| :--- | :--- | :---: | :--- |
| `id` | `CHAR(36)` | No | `PRIMARY KEY` |
| `name` | `VARCHAR(100)` | No | — |
| `email` | `VARCHAR(120)` | No | `UNIQUE (email)` |
| `department` | `VARCHAR(50)` | No | — |
| `max_weekly_hours` | `INTEGER` | No | Observed range: `24`–`32` |
| `max_consecutive_periods` | `INTEGER` | No | Observed value: `3` |
| `availability_matrix` | `JSON` | No | 6-day × 7-period boolean matrix (`bool[6][7]`) |
| `magic_link_token` | `CHAR(36)` | Yes | `UNIQUE INDEX ix_faculty_magic_link_token` |

### `faculty_availability`

Normalized relational representation of faculty availability per `(day, period)`.

| Column | Type | Nullable | Constraints / Indexes |
| :--- | :--- | :---: | :--- |
| `id` | `INTEGER` | No | `PRIMARY KEY` |
| `faculty_id` | `CHAR(36)` | No | `FOREIGN KEY` → `faculty(id) ON DELETE CASCADE`, `INDEX ix_faculty_availability_faculty_id` |
| `day` | `INTEGER` | No | Unique with `(faculty_id, period)` |
| `period` | `INTEGER` | No | Unique with `(faculty_id, day)` |
| `is_available` | `BOOLEAN` | No | — |

- **Unique constraint:** `uq_faculty_day_period UNIQUE (faculty_id, day, period)`

### `sections`

Defines student sections and their active day/period grids.

| Column | Type | Nullable | Constraints / Indexes |
| :--- | :--- | :---: | :--- |
| `id` | `CHAR(36)` | No | `PRIMARY KEY` |
| `name` | `VARCHAR(50)` | No | `UNIQUE (name)` (e.g., `CSE-Section-A`) |
| `category` | `VARCHAR(30)` | No | Observed: `NORMAL`, `THUB`, `SMART_INTERVIEWS`, `SPECIAL_6DAY` |
| `is_six_day` | `BOOLEAN` | No | `0` for `NORMAL`; `1` for 6-day categories |
| `working_days` | `JSON` | No | `[0, 1, 2, 3, 4]` (5-day) or `[0, 1, 2, 3, 4, 5]` (6-day) |
| `periods_per_day` | `INTEGER` | No | Observed value: `7` |

### `subjects`

Defines academic subjects and scheduling heuristics.

| Column | Type | Nullable | Constraints / Indexes |
| :--- | :--- | :---: | :--- |
| `id` | `CHAR(36)` | No | `PRIMARY KEY` |
| `name` | `VARCHAR(100)` | No | e.g., `Data Structures & Algorithms` |
| `code` | `VARCHAR(20)` | No | `UNIQUE (code)` (e.g., `CS301`) |
| `is_heavy_analytical` | `BOOLEAN` | No | `0` or `1` |
| `preferred_max_daily_hours` | `INTEGER` | No | Observed value: `2` |

### `section_subject_assignments`

Maps a subject taught to a section to a specific faculty member.

| Column | Type | Nullable | Constraints / Indexes |
| :--- | :--- | :---: | :--- |
| `id` | `CHAR(36)` | No | `PRIMARY KEY` |
| `section_id` | `CHAR(36)` | No | `FOREIGN KEY` → `sections(id) ON DELETE CASCADE`, `INDEX ix_section_subject_assignments_section_id` |
| `subject_id` | `CHAR(36)` | No | `FOREIGN KEY` → `subjects(id) ON DELETE CASCADE`, `INDEX ix_section_subject_assignments_subject_id` |
| `faculty_id` | `CHAR(36)` | No | `FOREIGN KEY` → `faculty(id) ON DELETE CASCADE`, `INDEX ix_section_subject_assignments_faculty_id` |
| `weekly_hours` | `INTEGER` | No | Observed value: `5` |
| `allow_consecutive_double` | `BOOLEAN` | No | Observed value: `0` |

- **Unique constraint:** `uq_section_subject UNIQUE (section_id, subject_id)`

### `timetables`

Tracks timetable generation runs.

| Column | Type | Nullable | Constraints / Indexes |
| :--- | :--- | :---: | :--- |
| `id` | `CHAR(36)` | No | `PRIMARY KEY` |
| `academic_term` | `VARCHAR(50)` | No | Observed value: `Fall 2026` |
| `status` | `VARCHAR(20)` | No | Observed value: `GENERATED` |
| `execution_time_ms` | `FLOAT` | Yes | Observed value: `213.4163750015432` |
| `created_at` | `DATETIME` | Yes | `DEFAULT CURRENT_TIMESTAMP` |

### `timetable_slots`

Stores the individual scheduled classes for a generated timetable.

| Column | Type | Nullable | Constraints / Indexes |
| :--- | :--- | :---: | :--- |
| `id` | `CHAR(36)` | No | `PRIMARY KEY` |
| `timetable_id` | `CHAR(36)` | No | `FOREIGN KEY` → `timetables(id) ON DELETE CASCADE`, `INDEX ix_timetable_slots_timetable_id` |
| `section_id` | `CHAR(36)` | No | `FOREIGN KEY` → `sections(id)`, `INDEX ix_timetable_slots_section_id` |
| `faculty_id` | `CHAR(36)` | No | `FOREIGN KEY` → `faculty(id)`, `INDEX ix_timetable_slots_faculty_id` |
| `subject_id` | `CHAR(36)` | No | `FOREIGN KEY` → `subjects(id)`, `INDEX ix_timetable_slots_subject_id` |
| `day_of_week` | `INTEGER` | No | Observed range: `0`–`5` |
| `period_index` | `INTEGER` | No | Observed range: `0`–`6` |

- **Unique constraints (hard conflict prevention):**
  - `uq_section_slot UNIQUE (timetable_id, section_id, day_of_week, period_index)` — prevents double-booking a section.
  - `uq_faculty_slot UNIQUE (timetable_id, faculty_id, day_of_week, period_index)` — prevents double-booking a faculty member.

### `infeasibility_reports`

Stores diagnostic details when a timetable run cannot satisfy all constraints.

| Column | Type | Nullable | Constraints / Indexes |
| :--- | :--- | :---: | :--- |
| `id` | `CHAR(36)` | No | `PRIMARY KEY` |
| `timetable_id` | `CHAR(36)` | No | `FOREIGN KEY` → `timetables(id) ON DELETE CASCADE` |
| `bottleneck_type` | `VARCHAR(50)` | No | Categorizes the infeasibility bottleneck |
| `diagnostic_payload` | `JSON` | No | Structured diagnostic details |

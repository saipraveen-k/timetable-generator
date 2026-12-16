# Data Requirements & Table Specifications

This document specifies all data required by the Timetable Generator database ([timetable.db](../timetable.db)) in tabular format, along with dependency and generation flow diagrams.

> **Scope Note:** Because `backend/` and `frontend/src/` are currently empty in this workspace, all table names, column names, data types, nullability (`NOT NULL`), and observed values below are verified directly from [timetable.db](../timetable.db) and [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

---

## Overview: Input vs. Output Tables

| Category | Table Name | Role |
| :--- | :--- | :--- |
| **Input (Master)** | `faculty` | Faculty profiles, teaching caps, and 6×7 availability matrix |
| **Input (Dependent)** | `faculty_availability` | Normalized per-day, per-period availability slots per faculty member |
| **Input (Master)** | `sections` | Student sections/cohorts and active working-day calendars |
| **Input (Master)** | `subjects` | Course catalog and daily load preferences |
| **Input (Mapping)** | `section_subject_assignments` | Assigns `(section, subject) -> faculty` with weekly hour targets |
| **Execution / Output** | `timetables` | Timetable generation run metadata (`academic_term` input + status/runtime) |
| **Output (Success)** | `timetable_slots` | Scheduled `(day_of_week, period_index)` placements |
| **Output (Failure)** | `infeasibility_reports` | Diagnostic bottlenecks recorded when generation is infeasible |

---

## Mermaid Diagrams

### 1. Data Dependency & Population Order

Master tables (`faculty`, `sections`, `subjects`) must exist before dependent availability and assignment tables can reference their primary keys.

```mermaid
flowchart TD
    subgraph P1["Phase 1: Independent Master Inputs"]
        F["1. faculty\n(profiles, limits, 6x7 availability_matrix)"]
        SEC["2. sections\n(name, category, working_days, periods_per_day)"]
        SUB["3. subjects\n(name, code, is_heavy_analytical, preferred_max_daily_hours)"]
    end

    subgraph P2["Phase 2: Dependent Inputs"]
        FA["4. faculty_availability\n(FK: faculty_id, day, period, is_available)"]
        SSA["5. section_subject_assignments\n(FKs: section_id, subject_id, faculty_id, weekly_hours)"]
    end

    subgraph P3["Phase 3: Timetable Generation Run"]
        TT["6. timetables\n(input: academic_term; tracks status & execution_time_ms)"]
    end

    subgraph P4["Phase 4: Generated Outputs"]
        TS["7. timetable_slots\n(scheduled day_of_week, period_index)"]
        IR["8. infeasibility_reports\n(bottleneck_type, diagnostic_payload)"]
    end

    F --> FA
    F --> SSA
    SEC --> SSA
    SUB --> SSA

    FA --> TT
    SSA --> TT

    TT -->|"Success"| TS
    TT -->|"Infeasible"| IR
    SEC --> TS
    F --> TS
    SUB --> TS
```

### 2. Entity-Relationship Diagram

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

### 3. Input-to-Output Generation Flow

```mermaid
sequenceDiagram
    actor User as Coordinator / Admin
    participant Inputs as Input Tables (faculty, sections, subjects, assignments)
    participant Engine as Scheduling Engine
    participant DB as Output Tables (timetables, timetable_slots, infeasibility_reports)

    User->>Inputs: Provide faculty profiles, availability, sections, subjects, and assignments
    User->>Engine: Trigger run with academic_term (e.g. Fall 2026)
    Engine->>Inputs: Read constraints (max_weekly_hours, working_days, weekly_hours, availability)
    Engine->>DB: Insert run row in timetables
    alt All constraints satisfied
        Engine->>DB: Write conflict-free rows to timetable_slots
        Engine->>DB: Update timetables status to GENERATED
    else Constraints cannot be satisfied
        Engine->>DB: Write bottleneck_type and diagnostic_payload to infeasibility_reports
    end
```

---

## Part 1: Input Data Tables (Required Before Generation)

### 1. `faculty`

Stores instructor profiles, teaching load caps, and a 6×7 availability grid.

| Column Name | Type | Required (`NOT NULL`) | Constraints & Observed Values |
| :--- | :--- | :---: | :--- |
| `id` | `CHAR(36)` | Yes | `PRIMARY KEY` (UUID string, e.g. `7be91368-20ae-4af8-8457-d981f2fa6cde`) |
| `name` | `VARCHAR(100)` | Yes | Full name (e.g. `Dr. Alan Turing`) |
| `email` | `VARCHAR(120)` | Yes | `UNIQUE (email)` (e.g. `turing@cs.edu`) |
| `department` | `VARCHAR(50)` | Yes | Department name (e.g. `Theoretical CS`) |
| `max_weekly_hours` | `INTEGER` | Yes | Weekly teaching hour cap (observed: `24`–`32`) |
| `max_consecutive_periods` | `INTEGER` | Yes | Max back-to-back periods (observed: `3`) |
| `availability_matrix` | `JSON` | Yes | 6×7 boolean array (`bool[6][7]`) for days `0`–`5` and periods `0`–`6` |
| `magic_link_token` | `CHAR(36)` | No | `UNIQUE` UUID token for faculty self-service links |

### 2. `faculty_availability`

Normalized per-slot availability rows for each faculty member (`7` faculty × `6` days × `7` periods = `294` rows in `timetable.db`).

| Column Name | Type | Required (`NOT NULL`) | Constraints & Observed Values |
| :--- | :--- | :---: | :--- |
| `id` | `INTEGER` | Yes | `PRIMARY KEY` |
| `faculty_id` | `CHAR(36)` | Yes | `FOREIGN KEY` → `faculty(id) ON DELETE CASCADE` |
| `day` | `INTEGER` | Yes | Day index (`0`–`5`), unique with `(faculty_id, period)` |
| `period` | `INTEGER` | Yes | Period index (`0`–`6`), unique with `(faculty_id, day)` |
| `is_available` | `BOOLEAN` | Yes | `1` (available) or `0` (unavailable) |

### 3. `sections`

Stores student sections/cohorts and their active weekly schedule grids.

| Column Name | Type | Required (`NOT NULL`) | Constraints & Observed Values |
| :--- | :--- | :---: | :--- |
| `id` | `CHAR(36)` | Yes | `PRIMARY KEY` (UUID string) |
| `name` | `VARCHAR(50)` | Yes | `UNIQUE (name)` (e.g. `CSE-Section-A`) |
| `category` | `VARCHAR(30)` | Yes | Observed: `NORMAL`, `THUB`, `SMART_INTERVIEWS`, `SPECIAL_6DAY` |
| `is_six_day` | `BOOLEAN` | Yes | `0` for 5-day (`NORMAL`), `1` for 6-day tracks |
| `working_days` | `JSON` | Yes | JSON array of day indices: `[0, 1, 2, 3, 4]` or `[0, 1, 2, 3, 4, 5]` |
| `periods_per_day` | `INTEGER` | Yes | Periods per working day (observed: `7`) |

### 4. `subjects`

Stores the course catalog and daily scheduling constraints per subject.

| Column Name | Type | Required (`NOT NULL`) | Constraints & Observed Values |
| :--- | :--- | :---: | :--- |
| `id` | `CHAR(36)` | Yes | `PRIMARY KEY` (UUID string) |
| `name` | `VARCHAR(100)` | Yes | Subject title (e.g. `Data Structures & Algorithms`) |
| `code` | `VARCHAR(20)` | Yes | `UNIQUE (code)` course code (e.g. `CS301`) |
| `is_heavy_analytical` | `BOOLEAN` | Yes | `1` or `0` |
| `preferred_max_daily_hours` | `INTEGER` | Yes | Preferred daily hour cap for the subject (observed: `2`) |

### 5. `section_subject_assignments`

Maps which faculty member teaches which subject to which section, along with required weekly hours.

| Column Name | Type | Required (`NOT NULL`) | Constraints & Observed Values |
| :--- | :--- | :---: | :--- |
| `id` | `CHAR(36)` | Yes | `PRIMARY KEY` (UUID string) |
| `section_id` | `CHAR(36)` | Yes | `FOREIGN KEY` → `sections(id) ON DELETE CASCADE`; unique with `subject_id` |
| `subject_id` | `CHAR(36)` | Yes | `FOREIGN KEY` → `subjects(id) ON DELETE CASCADE`; unique with `section_id` |
| `faculty_id` | `CHAR(36)` | Yes | `FOREIGN KEY` → `faculty(id) ON DELETE CASCADE` |
| `weekly_hours` | `INTEGER` | Yes | Required classes per week (observed: `5`) |
| `allow_consecutive_double` | `BOOLEAN` | Yes | `1` or `0` (whether two consecutive periods are allowed) |

---

## Part 2: Timetable Run & Output Tables

### 6. `timetables`

Tracks each timetable generation run (`academic_term` is provided as the run input; the remaining fields record run status and timing).

| Column Name | Type | Required (`NOT NULL`) | Constraints & Observed Values |
| :--- | :--- | :---: | :--- |
| `id` | `CHAR(36)` | Yes | `PRIMARY KEY` (UUID string) |
| `academic_term` | `VARCHAR(50)` | Yes | Term label (observed: `Fall 2026`) |
| `status` | `VARCHAR(20)` | Yes | Generation status (observed: `GENERATED`) |
| `execution_time_ms` | `FLOAT` | No | Solver runtime in milliseconds (observed: `213.4163750015432`) |
| `created_at` | `DATETIME` | No | Default: `CURRENT_TIMESTAMP` |

### 7. `timetable_slots`

Stores the generated schedule entries. Enforces hard conflict prevention via `uq_section_slot` and `uq_faculty_slot`.

| Column Name | Type | Required (`NOT NULL`) | Constraints & Observed Values |
| :--- | :--- | :---: | :--- |
| `id` | `CHAR(36)` | Yes | `PRIMARY KEY` (UUID string) |
| `timetable_id` | `CHAR(36)` | Yes | `FOREIGN KEY` → `timetables(id) ON DELETE CASCADE` |
| `section_id` | `CHAR(36)` | Yes | `FOREIGN KEY` → `sections(id)` |
| `faculty_id` | `CHAR(36)` | Yes | `FOREIGN KEY` → `faculty(id)` |
| `subject_id` | `CHAR(36)` | Yes | `FOREIGN KEY` → `subjects(id)` |
| `day_of_week` | `INTEGER` | Yes | Scheduled day index (`0`–`5`) |
| `period_index` | `INTEGER` | Yes | Scheduled period index (`0`–`6`) |

### 8. `infeasibility_reports`

Stores diagnostic payloads when scheduling constraints cannot be satisfied (`0` rows in `timetable.db`).

| Column Name | Type | Required (`NOT NULL`) | Constraints & Observed Values |
| :--- | :--- | :---: | :--- |
| `id` | `CHAR(36)` | Yes | `PRIMARY KEY` (UUID string) |
| `timetable_id` | `CHAR(36)` | Yes | `FOREIGN KEY` → `timetables(id) ON DELETE CASCADE` |
| `bottleneck_type` | `VARCHAR(50)` | Yes | Category of scheduling bottleneck |
| `diagnostic_payload` | `JSON` | Yes | Structured diagnostic details |

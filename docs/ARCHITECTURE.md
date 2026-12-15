# System Architecture

> **Source Availability Notice:** Both `backend/` and `frontend/src/` are currently empty in this workspace. This document describes the verified architectural wiring from [next.config.js](../frontend/next.config.js), [tailwind.config.js](../frontend/tailwind.config.js), intact `frontend/node_modules/` manifests, and the data model in [timetable.db](../timetable.db). Backend solver implementation details and frontend component hierarchy cannot be verified until the source files are restored.

## High-Level Topology

```mermaid
flowchart LR
    Browser["Browser Client"] --> Next["Next.js Frontend (14.2.35)"]
    Next -->|"/api/:path* rewrite"| Backend["Backend API Server (127.0.0.1:8000)"]
    Backend --> DB[("SQLite: timetable.db")]
```

### Verified Integration Points

1. **Frontend Reverse Proxy (`frontend/next.config.js`)**
   - `reactStrictMode: true` is enabled.
   - All requests matching `/api/:path*` are rewritten to `http://127.0.0.1:8000/api/:path*`, decoupling frontend API calls from CORS configuration during local development.
2. **Frontend Stack (`frontend/tailwind.config.js` & `frontend/node_modules/`)**
   - **Framework:** Next.js `14.2.35`, TypeScript `5.9.3`.
   - **UI & Icons:** Tailwind CSS (`src/`, `app/`, `pages/`, and `components/` configured in `content`) with custom `brand` green palette (`#f0fdf4` to `#15803d`), `lucide-react` (`0.395.0`), and `@dnd-kit` directories present in `node_modules`.
3. **Database Layer (`timetable.db`)**
   - SQLite persistence with UUID string primary keys (`CHAR(36)`) across domain entities and cascading deletes on child tables (`faculty_availability`, `section_subject_assignments`, `timetable_slots`, `infeasibility_reports`).

## Domain Model & Scheduling Constraints (Schema-Derived)

From the tables and constraints in [timetable.db](../timetable.db) (see [Database Schema](DATABASE_SCHEMA.md)), the scheduling engine enforces or tracks:

- **Hard Uniqueness Constraints (enforced at DB level):**
  - A section cannot have two classes in the same `(timetable_id, day_of_week, period_index)` (`uq_section_slot`).
  - A faculty member cannot teach two sections in the same `(timetable_id, day_of_week, period_index)` (`uq_faculty_slot`).
  - Each `(section_id, subject_id)` pair has at most one assignment (`uq_section_subject`).
- **Faculty Constraints:**
  - `max_weekly_hours`, `max_consecutive_periods`, and per-slot availability (`availability_matrix` 6×7 JSON + `faculty_availability` rows).
  - `magic_link_token` supports tokenized self-service availability updates or views per faculty member.
- **Section Working-Day Calendars:**
  - Supports 5-day (`NORMAL`) and 6-day (`THUB`, `SMART_INTERVIEWS`, `SPECIAL_6DAY`) schedules via `is_six_day`, `working_days`, and `periods_per_day`.
- **Subject & Assignment Rules:**
  - `is_heavy_analytical`, `preferred_max_daily_hours`, `weekly_hours`, and `allow_consecutive_double`.
- **Diagnostics:**
  - `timetables.execution_time_ms` records solver runtime; `infeasibility_reports` captures `bottleneck_type` and `diagnostic_payload` on failed runs.

## Pending Documentation (Requires Source Restoration)

Once `backend/` and `frontend/src/` are restored, this document should be expanded with:
- Backend framework, project layout, and solver implementation (e.g., CP-SAT / constraint solver details).
- Frontend App Router / Pages Router structure, drag-and-drop timetable editor (`@dnd-kit`), and magic-link portal pages.
- Verification test coverage (`test_full_suite.py`, `test_phase2_verification.py`, `test_phase3_verification.py`).

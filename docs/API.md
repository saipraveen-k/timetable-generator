# API Reference

> **Status:** The `backend/` directory is currently empty, so concrete route paths, HTTP methods, request/response schemas, and status codes cannot be verified from source code.

## Verified Proxy Configuration

Per [next.config.js](../frontend/next.config.js#L4-L11), the Next.js frontend forwards all `/api/*` requests to the backend server:

- **Frontend path:** `/api/:path*`
- **Backend destination:** `http://127.0.0.1:8000/api/:path*`

## Expected Resource Domains (Schema-Derived)

Based on the tables in [timetable.db](../timetable.db), the backend API manages the following entities *(exact endpoint URLs and payloads are pending restoration of `backend/`)*:

| Domain | Backing Table(s) | Observed Capabilities / Fields |
| :--- | :--- | :--- |
| Faculty | `faculty`, `faculty_availability` | Profile CRUD, `max_weekly_hours`, `max_consecutive_periods`, 6×7 `availability_matrix`, `magic_link_token` |
| Sections | `sections` | Section CRUD, `category` (`NORMAL`, `THUB`, `SMART_INTERVIEWS`, `SPECIAL_6DAY`), `working_days`, `periods_per_day` |
| Subjects | `subjects` | Course catalog CRUD (`code`, `name`, `is_heavy_analytical`, `preferred_max_daily_hours`) |
| Assignments | `section_subject_assignments` | Linking `(section_id, subject_id, faculty_id)` with `weekly_hours` and `allow_consecutive_double` |
| Timetables | `timetables`, `timetable_slots` | Generating/fetching term timetables (`academic_term`, `status`, `execution_time_ms`) and slot grids |
| Diagnostics | `infeasibility_reports` | Reporting `bottleneck_type` and `diagnostic_payload` when generation fails |

## Updating This Document

After restoring `backend/`, inspect the router definitions and OpenAPI schema (if provided by the backend server on `http://127.0.0.1:8000/docs` or `/openapi.json`) to populate exact endpoints and payload examples.

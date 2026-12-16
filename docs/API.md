# API Reference

The FastAPI backend serves all endpoints under `/api/*` on `127.0.0.1:8000` (proxied by Next.js `/api/:path*` in [next.config.js](../frontend/next.config.js)). Role permissions are enforced via the `X-User-Role` header (`HOD_ADMIN`, `COORDINATOR`, `FACULTY`, `PROCTOR`).

## Health & Dashboard
| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service health check |
| `GET` | `/api/dashboard/summary` | Entity counts and recent timetable runs |

## Academic Hierarchy, LTPC & Master Data
| Method | Path | Description |
| :--- | :--- | :--- |
| `GET`, `POST` | `/api/departments`, `/api/programs`, `/api/regulations`, `/api/academic-years`, `/api/semesters` | Academic configuration CRUD |
| `GET`, `POST` | `/api/ltpc/rules`, `/api/ltpc/preview` | Configurable LTPC conversion multipliers & period calculation preview |
| `GET` | `/api/time-slots` | Bell schedule / period timings |
| `GET`, `POST`, `DELETE` | `/api/fixed-activities` | Institutional breaks, lunch, and fixed classes |
| `GET`, `POST`, `PATCH`, `DELETE` | `/api/faculty`, `/api/faculty/{id}`, `/api/faculty/magic/{token}` | Faculty profiles, 6×7 availability matrix, magic links |
| `GET`, `POST`, `PATCH`, `DELETE` | `/api/sections`, `/api/sections/{id}` | Sections, 5/6-day calendars, parallel groups |
| `GET`, `POST`, `PATCH`, `DELETE` | `/api/subjects`, `/api/subjects/{id}` | Subjects, LTPC, HARD/SOFT time preferences, lab flags |
| `GET`, `POST`, `DELETE` | `/api/assignments`, `/api/assignments/{id}` | Section-subject-faculty (+ supporting lab faculty) allocations |
| `GET`, `POST`, `DELETE` | `/api/rooms`, `/api/rooms/{id}` | Classrooms and laboratories |
| `POST` | `/api/demo/seed-aiml-sample` | Seeds clearly labeled synthetic AIML Sem IV/VI sample data |

## Import Center & Curriculum
| Method | Path | Description |
| :--- | :--- | :--- |
| `POST` | `/api/imports/inspect` | Inspect Excel/CSV sheets, unmerge cells, auto-detect headers & suggest mapping |
| `POST` | `/api/imports/preview` | Normalize, validate, and detect duplicates before commit |
| `POST` | `/api/imports/commit` | Persist imported data and record `ImportBatch` |
| `GET`, `POST` | `/api/imports/history`, `/api/imports/{batch_id}/rollback` | Audit history and batch rollback |
| `GET`, `POST`, `PATCH` | `/api/curriculum/courses`, `/api/curriculum/import-aus24`, `/api/curriculum/courses/{id}/verify`, `/api/curriculum/courses/{id}/promote-subject` | AUS24 PDF curriculum extraction, verification, and promotion to subjects |

## Scheduling, Editing, Validation, Approval & Exports
| Method | Path | Description |
| :--- | :--- | :--- |
| `POST` | `/api/timetables/readiness` | Data readiness checklist before generation |
| `POST` | `/api/timetables/generate` | OR-Tools CP-SAT global solver (`SEMESTER` / `DEPARTMENT` / partial regeneration with locks) |
| `GET` | `/api/timetables`, `/api/timetables/{id}` | List runs and fetch full enriched schedule, validation, workload, diagnostics & edit logs |
| `PUT` | `/api/timetables/{id}/slots/{slot_id}` | Manual slot edit with strict hard-constraint validation |
| `POST` | `/api/timetables/{id}/locks` | Lock/unlock by `CELL`, `SUBJECT`, or `SECTION` |
| `POST` | `/api/timetables/{id}/undo` | Undo last manual slot edit |
| `GET` | `/api/timetables/{id}/validate`, `/api/timetables/{id}/workload` | Independent deterministic validation & faculty utilization report |
| `POST` | `/api/timetables/{id}/approval` | Workflow transitions (`REQUEST_APPROVAL`, `APPROVE`, `REJECT`, `PUBLISH`, `RESTORE`) |
| `GET` | `/api/timetables/{id}/export/excel`, `/api/timetables/{id}/export/pdf` | Download 6-sheet Excel workbook or printable landscape PDF |

# System Architecture

## 1. Architectural Separation

The Timetable Generator is organized into strict layered boundaries so the OR-Tools CP-SAT optimization engine, domain rules, and persistence are completely decoupled from the Next.js frontend:

```mermaid
flowchart LR
    UI["Next.js 14 Frontend\n(TypeScript, Tailwind, dnd-kit)"] -->|"/api/* rewrite"| API["FastAPI Backend\n(127.0.0.1:8000)"]
    API --> Auth["RBAC & Role Context\n(HOD, Coordinator, Faculty, Proctor)"]
    API --> Importer["Import & Normalization\n(Excel, CSV, AUS24 PDF)"]
    API --> Engine["OR-Tools CP-SAT Engine\n(LTPC, Hard/Soft Constraints, Diagnostics)"]
    API --> Editor["Manual Editor & Validator\n(Locking, Undo/Redo, Partial Regen)"]
    API --> Workflow["Approval, Versioning & Export\n(Excel, PDF)"]
    API --> Repo["Repository & SQLAlchemy Layer"]
    Repo --> DB[("SQLite: timetable.db")]
```

## 2. Backend Layers (`backend/app/`)

1. **`core/`** — Environment configuration (`DATABASE_URL`, solver timeouts, default weights), role definitions (`HOD_ADMIN`, `COORDINATOR`, `FACULTY`, `PROCTOR`), and security/audit helpers.
2. **`db/`** — SQLAlchemy models preserving all 8 legacy tables plus additive academic, room, LTPC, workflow, and import tables; session management; Alembic migrations.
3. **`schemas/`** — Pydantic v2 request/response DTOs and validation models.
4. **`services/ltpc.py`** — Configurable LTPC-to-weekly-periods conversion engine separating credits (`C`) from lecture/tutorial/practical contact hours (`L`, `T`, `P`) and practical block durations.
5. **`services/solver.py`** — OR-Tools CP-SAT global scheduling engine supporting Semester-wise and Full-Department generation modes, hard constraints (H1–H15), configurable weighted soft objectives, locked slots, supporting lab faculty, and structured infeasibility diagnostics.
6. **`services/validator.py`** — Independent deterministic timetable validator checking every hard constraint, soft warning, student continuity gaps, and faculty utilization metrics.
7. **`services/importers/`** — Flexible workbook inspector/column-mapper for Excel/CSV, plus `AUS24 curriculum.PDF` parser with page references, confidence scores, and rollback history.
8. **`services/exporters/`** — Multi-sheet Excel (`openpyxl`) and printable PDF (`reportlab`) generators for section, faculty, combined, lab, workload, and validation reports.
9. **`api/`** — Modular FastAPI routers under `/api/*` for academic master data, curriculum, imports, generation, manual editing, partial regeneration, approval/publishing, exports, and reports.

## 3. Frontend Layers (`frontend/src/`)

- **App Router (`src/app/`)**: Dedicated views for all 13 navigation areas (Dashboard, Academic Data, Import Center, Faculty, Subjects & LTPC, Sections & Groups, Rooms & Laboratories, Generate Timetable, Timetable Workspace, Faculty Workload, Validation Reports, Published Timetables, Settings).
- **API Client (`src/lib/api.ts`)**: Typed fetch wrapper targeting `/api/*` (proxied by `next.config.js` to `http://127.0.0.1:8000/api/*`).
- **Interactive Editor (`src/components/TimetableGrid.tsx`)**: `@dnd-kit` drag-and-drop grid with real-time hard-constraint conflict validation, period/subject/section locking, undo/redo stack, and light/dark academic theme.

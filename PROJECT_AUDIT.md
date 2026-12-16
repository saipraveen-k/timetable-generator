# Project Audit

**Audit Date:** 2026-12-17  
**Repository:** `https://github.com/saipraveen-k/timetable-generator`  
**Audit Branch:** `recovery/rebuild-scheduler` (branched from `main` at `dc9f47e`)

## 1. Repository & File Integrity Findings

| Path / Component | Status | Verified Details |
| :--- | :--- | :--- |
| `timetable.db` | Intact (`303,104` bytes) | SQLite database with 8 tables and `Fall 2026` sample data (`7` faculty, `294` availability rows, `8` sections, `8` subjects, `32` assignments, `1` timetable, `160` slots, `0` infeasibility reports). |
| `backups/timetable.db.orig`, `backups/timetable.db.bak` | Created | Exact byte-for-byte backups created prior to any schema migration. |
| `data/AUS24 curriculum.PDF` | Intact (`12,652,749` bytes) | Official B.Tech (AI&ML) Curriculum - 2024 (Version 3.0, `733` pages) containing course categories, L-T-P-C credits, Total Hours, prerequisites, and syllabus details. |
| `AIML_VISEM_TIMETABLES_07-12-26(1).xlsx`, `AIML_IVSEM_TIMETABLE_07-12-26(1).xlsx` | Not present on disk | Referenced in master prompt; not currently present in repo or local user folders. Flexible import parser and mapping profiles will support uploading them whenever supplied. |
| `backend/` | Empty directory | Source files missing; requires full rebuild (FastAPI + SQLAlchemy + Alembic + OR-Tools CP-SAT). |
| `frontend/src/`, `frontend/.next/` | Empty directories | Frontend source and build output missing; requires full rebuild (Next.js 14 + TypeScript + Tailwind + `@dnd-kit`). |
| `frontend/package.json`, `frontend/package-lock.json`, `frontend/tsconfig.json`, `frontend/postcss.config.js`, `frontend/next-env.d.ts` | Corrupted (`0x00` bytes) | Non-null byte count = `0`. Must be replaced and `frontend/node_modules/` reinstalled cleanly (`react`, `tailwindcss`, `@dnd-kit/*` manifests were also missing). |
| `frontend/next.config.js`, `frontend/tailwind.config.js` | Intact | Preserved: `/api/:path*` rewrite to `http://127.0.0.1:8000/api/:path*` and custom Tailwind `brand` palette. |
| `test_full_suite.py`, `test_phase2_verification.py`, `test_phase3_verification.py` | Corrupted (`0x00` bytes) | All 3 files contain only null bytes; will be replaced with a comprehensive working pytest suite. |
| `._*`, `.DS_Store` | macOS AppleDouble metadata | Leftover metadata files (`4,096` bytes each); should be excluded via `.gitignore`. |
| `docs/` | Intact | `ARCHITECTURE.md`, `DATABASE_SCHEMA.md`, `DATA_REQUIREMENTS.md`, `API.md`, `SETUP.md`. |

## 2. Environment & Toolchain Verification

- **Python:** `3.10.11` with `fastapi`, `uvicorn`, `pydantic`, `sqlalchemy` (`2.0.28`), `alembic` (`1.13.1`), `ortools` (`9.15.6755`, installed during setup), `openpyxl`, `pandas`, `pypdf`, `pdfplumber`, `reportlab`, `xlsxwriter`, `pytest`, `httpx`.
- **Node.js / npm:** Node `v22.14.0`, npm `10.9.2`.

## 3. Existing Database Preservation Strategy

The existing `timetable.db` contains 8 tables with UUID string primary keys (`CHAR(36)`) and relational constraints (`uq_faculty_day_period`, `uq_section_subject`, `uq_section_slot`, `uq_faculty_slot`). All 8 tables and existing `Fall 2026` rows will be preserved intact, with additive schema migrations (`alembic` + idempotent migration script) adding support for academic hierarchy, LTPC rules, rooms/labs, supporting faculty, locked slots, subject timing preferences, workflow approvals, and import history.

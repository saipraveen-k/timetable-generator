# Implementation Plan

## Phase 1 — Repository Recovery
- Audit workspace, create `backups/timetable.db.orig` & `backups/timetable.db.bak`, branch `recovery/rebuild-scheduler`.
- Restore `frontend/package.json`, `tsconfig.json`, `postcss.config.js`, `next-env.d.ts`, reinstall `frontend/node_modules/`.
- Create `backend/` FastAPI package structure and `.env.example`.

## Phase 2 — Database & Academic Models
- Preserve all 8 existing tables in `timetable.db` and run idempotent Alembic/SQLAlchemy additive migration `0001_academic_rebuild`.
- Implement SQLAlchemy models & repository layer for academic hierarchy, LTPC rules, curriculum, rooms/labs, time slots, fixed activities, assignments, timetables, locks, approvals, and imports.
- Seed default AUS24-aligned LTPC conversion rules, sample classrooms/labs (clearly labeled synthetic), and time-slot config while keeping all original `Fall 2026` data intact.
- Implement RBAC role context (`HOD_ADMIN`, `COORDINATOR`, `FACULTY`, `PROCTOR`) and full CRUD APIs.

## Phase 3 — Import Center & AUS24 PDF Integration
- Implement flexible Excel/CSV inspector (sheet selection, header row detection, column mapping profiles, normalization, preview, validation, duplicate detection, rollback).
- Implement `AUS24 curriculum.PDF` extractor using `pdfplumber` / `pypdf` extracting program, semester, course code, title, category, level, L-T-P-C, total hours, prerequisites, syllabus units/outcomes/textbooks, source page, and confidence.

## Phase 4 — OR-Tools CP-SAT Scheduling Engine
- Implement configurable LTPC calculation engine (`lecture_hours`, `tutorial_hours`, `practical_blocks`, pending-confirmation flagging).
- Implement global CP-SAT solver supporting Semester-wise & Full-Department modes with deterministic hard constraints (H1–H15): faculty/section/room/lab clashes, room capacity, availability, LTPC counts, consecutive lab blocks, fixed activities/lunch, faculty max weekly/consecutive workload, locked slots, supporting lab faculty (separate from teaching load), and working days/periods.
- Implement configurable multi-objective optimization (faculty utilization, student gap minimization, even weekly spread, morning/afternoon soft preferences, lab efficiency, workload balance, room utilization) and honest solver status reporting (`OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, `UNKNOWN`).
- Implement structured infeasibility analyzer and independent deterministic validator.

## Phase 5 & 6 — Generation Workspace, Manual Editing & Partial Regeneration
- Readiness checklist endpoint & UI preventing generation when critical inputs are incomplete.
- Interactive `@dnd-kit` timetable workspace with drag-and-drop move, slot/subject/faculty/room editing, real-time hard-constraint conflict checks, cell/subject/section locking, undo/redo history, and partial regeneration preserving locked slots.

## Phase 7 & 8 — Approval, Exports, Reports & Verification
- Review workflow (`GENERATE -> VALIDATE -> REVIEW -> EDIT -> APPROVE -> PUBLISH`) with version tracking and HOD comments.
- Multi-sheet Excel (`openpyxl`) and printable PDF (`reportlab`) exports.
- Comprehensive `pytest` suite (unit, integration, and all 15 scheduling scenarios) plus Next.js production build & live API verification.

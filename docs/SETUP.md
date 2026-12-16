# Setup, Running & Deployment Guide

## 1. Environment Configuration

Copy `.env.example` to `.env` if you want to customize database or solver settings:

```powershell
Copy-Item .env.example .env
```

Default SQLite database: `timetable.db` (original untouched backup preserved in `backups/timetable.db.orig`).

## 2. Backend Setup & Startup (FastAPI + OR-Tools CP-SAT)

```powershell
pip install -r backend/requirements.txt
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

## 3. Frontend Setup & Startup (Next.js 14)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:3000`. All `/api/*` requests are proxied automatically to `http://127.0.0.1:8000/api/*` via [next.config.js](../frontend/next.config.js).

## 4. Production Build & Automated Verification

```powershell
# Backend unit, integration & scheduling scenario tests
pytest -v tests/test_timetable_suite.py

# Frontend TypeScript check & production bundle
cd frontend
npm run build
npm run start
```

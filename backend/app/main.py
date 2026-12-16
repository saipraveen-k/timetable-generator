from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.academic import router as academic_router
from backend.app.api.imports import router as imports_router
from backend.app.api.timetables import router as timetables_router
from backend.app.core.config import settings
from backend.app.db.migrations import run_idempotent_migrations, seed_defaults
from backend.app.db.session import SessionLocal, engine


@asynccontextmanager
async def lifespan(_app: FastAPI):
    run_idempotent_migrations(engine)
    db = SessionLocal()
    try:
        seed_defaults(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Timetable Generator API",
    description="Configurable academic timetable generation with OR-Tools CP-SAT optimization, LTPC engine, imports, editing, approval, and exports.",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(academic_router, prefix="/api")
app.include_router(imports_router, prefix="/api")
app.include_router(timetables_router, prefix="/api")

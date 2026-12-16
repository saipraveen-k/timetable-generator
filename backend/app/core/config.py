import os
from pathlib import Path
from dataclasses import dataclass


BASE_DIR = Path(__file__).resolve().parents[3]


@dataclass
class Settings:
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'timetable.db').as_posix()}")
    backend_host: str = os.getenv("BACKEND_HOST", "127.0.0.1")
    backend_port: int = int(os.getenv("BACKEND_PORT", "8000"))
    cors_origins: list[str] = None  # type: ignore
    solver_max_time_seconds: float = float(os.getenv("SOLVER_MAX_TIME_SECONDS", "30"))
    solver_num_workers: int = int(os.getenv("SOLVER_NUM_WORKERS", "4"))
    upload_dir: Path = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))
    export_dir: Path = Path(os.getenv("EXPORT_DIR", str(BASE_DIR / "exports")))

    def __post_init__(self) -> None:
        raw = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
        self.cors_origins = [x.strip() for x in raw.split(",") if x.strip()]
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.export_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()

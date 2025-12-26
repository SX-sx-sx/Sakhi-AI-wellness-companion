import os
from pathlib import Path
from sqlmodel import SQLModel, create_engine, Session

from .config import settings


# Ensure data directory exists for SQLite (cross-platform safe).
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_DATABASE_URL = f"sqlite:///{DATA_DIR / 'app.db'}"
DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)

# SQLite needs check_same_thread disabled when used with a multithreaded server.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(
    DATABASE_URL,
    echo=False,
    connect_args=connect_args,
    pool_pre_ping=True,
)


def init_db() -> None:
    if settings.db_auto_create:
        SQLModel.metadata.create_all(engine)


def get_session() -> Session:
    return Session(engine)


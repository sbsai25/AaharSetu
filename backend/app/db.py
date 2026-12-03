"""Database connection. SQLite file by default; set DATABASE_URL to change it."""
import os
from pathlib import Path

from sqlmodel import Session, SQLModel, create_engine

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BACKEND_DIR / 'aaharsetu.db'}")

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})


def init_db(eng=engine) -> None:
    from app import models  # noqa: F401  (registers the tables)

    SQLModel.metadata.create_all(eng)


def get_session():
    with Session(engine) as session:
        yield session

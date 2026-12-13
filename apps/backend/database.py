import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def database_url(driver: str = "psycopg") -> str:
    value = os.getenv("DATABASE_URL", "").strip()
    if not value:
        raise RuntimeError("Set DATABASE_URL in the root .env file.")
    url = make_url(value)
    if url.get_backend_name() != "postgresql":
        raise RuntimeError("Deskline appointments require PostgreSQL.")
    return url.set(drivername=f"postgresql+{driver}").render_as_string(hide_password=False)


def make_engine() -> AsyncEngine:
    return create_async_engine(database_url("asyncpg"), pool_pre_ping=True, hide_parameters=True)

"""PostgreSQL + pgvector connection pool and schema bootstrap."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import psycopg
from dotenv import load_dotenv
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

ROOT_DIR = Path(__file__).resolve().parent.parent
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
DEFAULT_DATABASE_URL = "postgresql://goodfoods:goodfoods@localhost:5432/goodfoods"

load_dotenv(ROOT_DIR / ".env")

_pool: ConnectionPool | None = None


def get_database_url() -> str:
    return (os.environ.get("DATABASE_URL") or "").strip() or DEFAULT_DATABASE_URL


def _configure_conn(conn: psycopg.Connection) -> None:
    # Ensure pgvector extension exists before registering adapter on first boot.
    try:
        register_vector(conn)
    except psycopg.ProgrammingError:
        pass


def get_pool(min_size: int = 1, max_size: int = 8) -> ConnectionPool:
    global _pool
    if _pool is None or _pool.closed:
        _pool = ConnectionPool(
            conninfo=get_database_url(),
            min_size=min_size,
            max_size=max_size,
            kwargs={"row_factory": dict_row, "autocommit": False},
            configure=_configure_conn,
            open=True,
        )
    return _pool


def close_pool() -> None:
    global _pool
    if _pool is not None and not _pool.closed:
        _pool.close()
        _pool = None


@contextmanager
def get_conn(*, autocommit: bool = False) -> Iterator[psycopg.Connection]:
    """Yield a standalone psycopg dict-row connection with pgvector registered."""
    conn = psycopg.connect(
        get_database_url(),
        row_factory=dict_row,
        autocommit=autocommit,
    )
    try:
        try:
            register_vector(conn)
        except psycopg.ProgrammingError:
            pass
        yield conn
        if not autocommit:
            conn.commit()
    except Exception:
        if not autocommit:
            conn.rollback()
        raise
    finally:
        conn.close()


def ensure_message_columns() -> None:
    """Apply additive message columns idempotently on existing databases."""
    with get_conn(autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                ALTER TABLE messages
                    ADD COLUMN IF NOT EXISTS tool_context JSONB NOT NULL DEFAULT '[]'::jsonb,
                    ADD COLUMN IF NOT EXISTS model_id TEXT,
                    ADD COLUMN IF NOT EXISTS provider TEXT;
                """
            )


def init_schema() -> None:
    """Apply db/schema.sql idempotently."""
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_conn(autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
        register_vector(conn)
    ensure_message_columns()

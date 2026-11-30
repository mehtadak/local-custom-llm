from pathlib import Path

from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import settings

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "db" / "schema.sql"

pool = ConnectionPool(
    conninfo=settings.db_dsn,
    min_size=1,
    max_size=5,
    kwargs={"row_factory": dict_row},   # rows come back as dicts: row["title"]
    configure=register_vector,          # teaches psycopg the `vector` column type
    open=False,                         # opened explicitly in init_db()
)

def init_db() -> None:
    """Open the pool and create any missing tables. Safe to run on every startup."""
    pool.open(wait=True, timeout=30)
    with pool.connection() as conn:
        conn.execute(SCHEMA_PATH.read_text())

def close_db() -> None:
    pool.close()


def fetch_all(sql: str, params=None) -> list[dict]:
    with pool.connection() as conn:
        return conn.execute(sql, params).fetchall()

def fetch_one(sql: str, params=None) -> dict | None:
    with pool.connection() as conn:
        return conn.execute(sql, params).fetchone()

def execute(sql: str, params=None) -> None:
    with pool.connection() as conn:
        conn.execute(sql, params)

def get_setting(key: str, default: str | None = None) -> str | None:
    row = fetch_one("SELECT value FROM settings WHERE key = %s", (key,))
    return row["value"] if row else default

def set_setting(key: str, value:str) -> None:
    execute(
        """
        INSERT INTO settings (key, value) VALUES (%s, %s)
        ON CONFLICT (key) DO UPDAtE SET value = EXCLUDED.value
        """,
        (key, value),
    )
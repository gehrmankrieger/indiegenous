"""The Postgres connection (Neon), with pgvector's vector type registered."""

from __future__ import annotations

import psycopg
from pgvector.psycopg import register_vector

from app.config import API_DIR, database_url

MIGRATIONS_DIR = API_DIR / "migrations"


def connect() -> psycopg.Connection:
    conn = psycopg.connect(database_url(), autocommit=True)
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")  # the type must exist to register
    register_vector(conn)
    version = conn.execute(
        "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
    ).fetchone()[0]
    if tuple(int(x) for x in version.split(".")[:2]) >= (0, 8):
        # With a filter (one game's passages), keep walking the HNSW graph until enough
        # matches are found, instead of returning too few (pgvector 0.8 and later).
        conn.execute("SET hnsw.iterative_scan = relaxed_order")
    return conn


def migrate(conn: psycopg.Connection) -> list[str]:
    """Apply every migrations/*.sql in name order (each is safe to re-run)."""
    applied = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        conn.execute(path.read_text(encoding="utf-8"))
        applied.append(path.name)
    return applied

"""Paths and settings. Secrets come from the environment, never from files in git.

Where they're read from, first match wins:
1. the process's environment (the host's settings, in deployment);
2. api/.env (git-ignored, written by hand);
3. .env.local at the project root (git-ignored, written by `neon init`). Only the database URLs
   are taken from it: it also holds Neon storage and realtime keys this app doesn't use.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values, load_dotenv

API_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = API_DIR.parent
DATA_DIR = API_DIR / "data"  # git-ignored: everything here is rebuilt by the scripts
RAW_DIR = DATA_DIR / "raw"  # Steam's responses, one folder per app id
MODELS_DIR = DATA_DIR / "models"  # the embedding model's files

load_dotenv(API_DIR / ".env")
_neon = dotenv_values(PROJECT_DIR / ".env.local")
for _name in ("DATABASE_URL", "DATABASE_URL_UNPOOLED"):
    if _neon.get(_name):
        os.environ.setdefault(_name, _neon[_name])

# Windows can't make the file shortcuts the model cache prefers; it copies instead. Harmless.
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


def database_url() -> str:
    """The direct connection, not the pooled one. Neon's pooler (PgBouncer in transaction mode)
    hands each transaction to any server connection, so a session setting such as
    `hnsw.iterative_scan` (app/db.py) would not stick."""
    url = (os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL") or "").strip()
    if not url:
        raise RuntimeError(
            "No database URL: run `neon init` at the project root, or copy api/.env.example "
            "to api/.env and fill in DATABASE_URL"
        )
    # Copied from a .env file with its quotes, the URL can't be read, and the connection pool
    # only reports a timeout. Say what is wrong instead (without the URL, which has a password).
    if url[0] in "\"'" or url[-1] in "\"'":
        raise RuntimeError("The database URL starts or ends with a quote mark: remove the quotes")
    return url

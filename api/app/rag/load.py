"""Load the passages and their vectors into Postgres: a full rebuild, in one transaction
(readers see the old set or the new one, never half).

Run: uv run python -m app.rag.load   (needs the database URL: see app/config.py)
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime

import numpy as np
from psycopg.types.json import Jsonb

from app.db import connect, migrate
from app.rag.chunk import PASSAGES_FILE
from app.rag.embed import EMBEDDINGS_FILE

INSERT = """
INSERT INTO passages (id, appid, kind, source_id, title, url, published, version, heading,
                      text, meta, embedding)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""


def main() -> int:
    passages = [json.loads(line) for line in PASSAGES_FILE.read_text("utf-8").splitlines()]
    vectors = np.load(EMBEDDINGS_FILE)
    if len(passages) != len(vectors):
        raise SystemExit("passages and embeddings differ in length: run chunk, then embed")

    start = time.perf_counter()
    with connect() as conn:
        print("migrations:", ", ".join(migrate(conn)))
        with conn.transaction(), conn.cursor() as cur:
            cur.execute("DELETE FROM passages")
            games = {(p["appid"], p["game"]) for p in passages}
            cur.executemany(
                "INSERT INTO games (appid, name) VALUES (%s, %s) "
                "ON CONFLICT (appid) DO UPDATE SET name = excluded.name",
                sorted(games),
            )
            rows = [
                (
                    p["id"], p["appid"], p["kind"], p["source_id"], p["title"], p["url"],
                    datetime.fromtimestamp(p["published"], UTC) if p["published"] else None,
                    p["version"], p["heading"], p["text"], Jsonb(p["meta"]), vector,
                )
                for p, vector in zip(passages, vectors, strict=True)
            ]
            for i in range(0, len(rows), 1000):
                cur.executemany(INSERT, rows[i : i + 1000])
                print(f"  {min(i + 1000, len(rows))}/{len(rows)}", end="\r")
        count = conn.execute("SELECT count(*) FROM passages").fetchone()[0]
    print(f"\n{count} passages in {len(games)} games loaded in {time.perf_counter() - start:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

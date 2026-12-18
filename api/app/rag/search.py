"""Hybrid search: keyword search and vector search, merged by Reciprocal Rank Fusion.

- Keyword (Postgres full-text): good at exact tokens, such as "8.0.1", names, error codes.
  Any of the question's words may match (OR); passages with all of them rank first.
- Vector (pgvector, cosine): good at meaning, such as "frame drops" finding "stutter".
- RRF: each passage scores the sum of 1 / (K + rank) over the lists it appears in. Ranks,
  not raw scores, because the two kinds of score aren't on the same scale.

Run: uv run python -m app.rag.search "did the patch fix stutter" --game 553850 [--kind patch]
     [--mode hybrid|keyword|vector|compare]
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

import psycopg

from app.db import connect
from app.ingest.steam import versions_of
from app.rag.embed import embed_query

K = 60  # the RRF constant: dampens the gap between rank 1 and rank 2
CANDIDATES = 50  # how many each search contributes before fusion


@dataclass
class Hit:
    id: str
    kind: str
    title: str
    heading: str | None
    url: str
    text: str
    published: datetime | None = None
    score: float = 0.0
    ranks: dict[str, int] = field(default_factory=dict)  # {"keyword": 3, "vector": 1}


def rrf(rankings: dict[str, Sequence[str]], k: int = K) -> list[tuple[str, float, dict]]:
    """Merge ranked id lists: [(id, fused score, {list name: rank})], best first."""
    scores: dict[str, float] = defaultdict(float)
    ranks: dict[str, dict[str, int]] = defaultdict(dict)
    for name, ranking in rankings.items():
        for rank, pid in enumerate(ranking, start=1):
            scores[pid] += 1 / (k + rank)
            ranks[pid][name] = rank
    return [(pid, scores[pid], ranks[pid]) for pid in sorted(scores, key=lambda p: -scores[p])]


def _filters(appid: int | None, kinds: Sequence[str] | None) -> tuple[str, list]:
    clauses, params = [], []
    if appid is not None:
        clauses.append("appid = %s")
        params.append(appid)
    if kinds:
        clauses.append("kind = ANY(%s)")
        params.append(list(kinds))
    return (" AND ".join(clauses) or "TRUE"), params


def keyword_ids(conn: psycopg.Connection, query: str, appid=None, kinds=None,
                limit: int = CANDIDATES) -> list[str]:
    where, params = _filters(appid, kinds)
    # plainto_tsquery joins the stemmed words with AND (&); swapping in OR (|) lets a passage
    # match on some of the question's words. Passages with all the words come first:
    # ts_rank_cd has no IDF (a word in 4 passages counts no more than one in 188), so without
    # that a rare, decisive word such as "8.0.1" loses to passages repeating "crash" and "fix".
    sql = f"""
        WITH q AS (SELECT plainto_tsquery('english', %s) AS all_words),
        q2 AS (SELECT all_words,
                      NULLIF(replace(all_words::text, '&', '|'), '')::tsquery AS any_word
               FROM q)
        SELECT id FROM passages, q2
        WHERE q2.any_word IS NOT NULL AND search @@ q2.any_word AND {where}
        ORDER BY search @@ q2.all_words DESC, ts_rank_cd(search, q2.any_word, 1) DESC, id
        LIMIT %s"""
    return [row[0] for row in conn.execute(sql, [query, *params, limit])]


def vector_ids(conn: psycopg.Connection, vector, appid=None, kinds=None,
               limit: int = CANDIDATES) -> list[str]:
    where, params = _filters(appid, kinds)
    sql = f"SELECT id FROM passages WHERE {where} ORDER BY embedding <=> %s LIMIT %s"
    return [row[0] for row in conn.execute(sql, [*params, vector, limit])]


def versions_in(text: str) -> list[str]:
    """Versions named in a question: "8.0.1", "Ver. 1.043" -> ["8.0.1"], ["1.043"];
    "Hotfix #36" -> ["hotfix 36"], as passages store them."""
    return versions_of(text)


def version_ids(conn: psycopg.Connection, vector, versions: Sequence[str], appid=None,
                kinds=None, limit: int = CANDIDATES) -> list[str]:
    """Passages from the named versions, closest in meaning first. A version matches itself
    and anything under it ("1.043" matches "1.043.00.00"), as writers shorten versions."""
    where, params = _filters(appid, kinds)
    sql = (f"SELECT id FROM passages WHERE {where} "
           "AND (version = ANY(%s) OR version LIKE ANY(%s)) "
           "ORDER BY embedding <=> %s LIMIT %s")
    patterns = [f"{v}.%" for v in versions]
    return [row[0] for row in conn.execute(sql, [*params, list(versions), patterns, vector,
                                                 limit])]


def fetch(conn: psycopg.Connection, ids: Sequence[str]) -> dict[str, Hit]:
    rows = conn.execute(
        "SELECT id, kind, title, heading, url, text, published FROM passages "
        "WHERE id = ANY(%s)",
        [list(ids)],
    )
    return {r[0]: Hit(*r) for r in rows}


def search(conn: psycopg.Connection, query: str, *, appid: int | None = None,
           kinds: Sequence[str] | None = None, k: int = 8, mode: str = "hybrid",
           boost_versions: bool = True, instruction: bool = True) -> list[Hit]:
    """Top ``k`` passages for ``query``.

    boost_versions: when the query names a version, passages from that version form a third
    ranked list in the fusion. A boost, not a filter: "8.0.1 fixed X" can only be shown
    wrong by finding the 8.0.0 passage that fixed X.
    instruction: embed the query with the model's search instruction (embed.py).
    Both are on by default: each raised recall in the search checks (evals/run_evals.py).
    """
    rankings: dict[str, list[str]] = {}
    if mode in ("hybrid", "keyword"):
        rankings["keyword"] = keyword_ids(conn, query, appid, kinds)
    if mode in ("hybrid", "vector"):
        vector = embed_query(query, instruction=instruction)
        rankings["vector"] = vector_ids(conn, vector, appid, kinds)
        versions = versions_in(query) if boost_versions else []
        if versions:
            rankings["version"] = version_ids(conn, vector, versions, appid, kinds)
    fused = rrf(rankings)[:k]
    found = fetch(conn, [pid for pid, _, _ in fused])
    hits = []
    for pid, score, ranks in fused:
        hit = found[pid]
        hit.score, hit.ranks = score, ranks
        hits.append(hit)
    return hits


def _show(hits: list[Hit], width: int = 110) -> None:
    for n, hit in enumerate(hits, start=1):
        ranks = ", ".join(f"{name} #{rank}" for name, rank in hit.ranks.items())
        body = hit.text.split("\n", 1)[-1].replace("\n", " / ")
        print(f"  {n}. [{hit.kind}] {hit.title[:60]}"
              f"{' · ' + hit.heading[:40] if hit.heading else ''}  ({ranks})")
        print(f"     {body[:width]}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Search the passages.")
    parser.add_argument("query")
    parser.add_argument("--game", type=int, help="Steam app id")
    parser.add_argument("--kind", action="append", help="patch, review, announcement, ...")
    parser.add_argument("--mode", default="hybrid",
                        choices=["hybrid", "keyword", "vector", "compare"])
    parser.add_argument("-k", type=int, default=5)
    args = parser.parse_args(argv)
    with connect() as conn:
        modes = ["keyword", "vector", "hybrid"] if args.mode == "compare" else [args.mode]
        for mode in modes:
            print(f"\n== {mode} ==")
            _show(search(conn, args.query, appid=args.game, kinds=args.kind, k=args.k,
                         mode=mode))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

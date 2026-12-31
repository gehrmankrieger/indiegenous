"""Bring the database up to date with Steam: prices, patch notes, reviews, review scores and
the monthly review counts. No model calls.

One game at a time, each in its own transaction, so readers never see half a game and a
game Steam won't answer for keeps its old data. Only new or changed passages are embedded.
What disappears:
- reviews that left the sample (the newest and the most helpful ones);
- an announcement Steam no longer lists, or the leftover end of one that got shorter.
Announcements older than the ones Steam returned stay: patch history only grows.

The games are the fixed list (ingest/games.py), the new and upcoming ones
(ingest/releases.py, picked again every Monday) and any other game somebody wrote about.
A game that leaves the new and upcoming lists stays in the database.

Steam's answers go to a temporary folder, not data/raw, so the local snapshot the labelled
test drafts were written against stays as it was.

Run: uv run python -m app.refresh [--releases-only] [--only <appid>]
"""

from __future__ import annotations

import argparse
import json
import tempfile
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

import httpx
import psycopg
from psycopg.types.json import Jsonb

from app.digests.digest import save as save_months
from app.ingest.games import GAMES
from app.ingest.releases import new_and_upcoming, pick_due
from app.ingest.steam import SteamClient, SteamError, fetch_game
from app.rag.chunk import Passage, build_game
from app.rag.embed import embed_passages
from app.store import forget_departed

NEWS_KINDS = ("patch", "announcement")
USUAL_ART = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps"

UPSERT = """
INSERT INTO passages (id, appid, kind, source_id, title, url, published, version, heading,
                      text, meta, embedding)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (id) DO UPDATE SET
    title = excluded.title, url = excluded.url, published = excluded.published,
    version = excluded.version, heading = excluded.heading, text = excluded.text,
    meta = excluded.meta, embedding = excluded.embedding
"""


def gone(old: Sequence[tuple[str, str, str, datetime | None]], new: Sequence[Passage],
         news: Sequence[dict]) -> list[str]:
    """Ids to delete, from old rows of (id, kind, source_id, published)."""
    keep = {p.id for p in new}
    listed = {str(n["gid"]) for n in news}
    oldest = (datetime.fromtimestamp(min(n["date"] for n in news), UTC) if news
              else datetime.max.replace(tzinfo=UTC))
    out = []
    for pid, kind, source_id, published in old:
        if pid in keep:
            continue
        if kind in NEWS_KINDS and source_id not in listed and (
                published is None or published <= oldest):
            continue  # older than what Steam returned
        out.append(pid)
    return out


def find_art(client: SteamClient, appid: int, store: dict) -> dict[str, str]:
    """Addresses for the pictures a game doesn't have at Steam's usual ones: many games since
    2025 have some or all of theirs only where the app id doesn't tell."""
    header = store.get("header_image")
    shots = store.get("screenshots") or []
    wide = shots[0]["path_full"] if shots else store.get("background_raw") or header
    art = {}
    for name, file, other in (("header", "header.jpg", header),
                              ("capsule", "capsule_616x353.jpg", wide),
                              ("hero", "library_hero.jpg", wide)):
        status = client.http.head(f"{USUAL_ART}/{appid}/{file}").status_code
        if status == 404 and other:
            art[name] = other
    return art


def update_game(conn: psycopg.Connection, folder: Path,
                embed: Callable[[list[str]], Sequence] = embed_passages) -> dict[str, int]:
    """Save one game's freshly fetched folder; returns counts of what changed."""
    load = lambda name: json.loads((folder / name).read_text(encoding="utf-8"))  # noqa: E731
    news, months = load("news.json"), load("review_histogram.json")
    appid = int(folder.name)
    passages, _ = build_game(folder)
    old = conn.execute("SELECT id, kind, source_id, published, text FROM passages "
                       "WHERE appid = %s", [appid]).fetchall()
    # A game can have no news or reviews yet, above all before its release. But when we have
    # some and Steam sends none, that's a fault at Steam's end.
    had = {r[1] for r in old}
    if (not news and had & set(NEWS_KINDS)) or (
            not (months and load("reviews.json")["reviews"]) and "review" in had):
        raise SteamError("Steam returned an empty list")
    texts = {r[0]: r[4] for r in old}
    changed = [p for p in passages if texts.get(p.id) != p.text]
    vectors = embed([p.text for p in changed]) if changed else []
    dropped = gone([r[:4] for r in old], passages, news)

    with conn.transaction(), conn.cursor() as cur:
        cur.execute("INSERT INTO games (appid, name) VALUES (%s, %s) "
                    "ON CONFLICT (appid) DO UPDATE SET name = excluded.name",
                    [appid, load("store.json")["name"]])
        cur.execute("DELETE FROM passages WHERE id = ANY(%s)", [dropped])
        cur.executemany(UPSERT, [
            (p.id, p.appid, p.kind, p.source_id, p.title, p.url,
             datetime.fromtimestamp(p.published, UTC) if p.published else None,
             p.version, p.heading, p.text, Jsonb(p.meta), vector)
            for p, vector in zip(changed, vectors, strict=True)])
        # Every patch known, not only the ones Steam just returned.
        patches = [{"title": t, "url": u, "date": d.timestamp()} for t, u, d in cur.execute(
            "SELECT min(title), min(url), max(published) FROM passages "
            "WHERE appid = %s AND kind = 'patch' AND published IS NOT NULL "
            "GROUP BY source_id ORDER BY 3", [appid])]
        save_months(conn, appid, None, "", 0, months, patches)
    return {"new": sum(p.id not in texts for p in changed),
            "changed": sum(p.id in texts for p in changed), "removed": len(dropped)}


def main(argv: list[str] | None = None) -> int:
    from app.db import connect, migrate

    parser = argparse.ArgumentParser(description="Bring the database up to date with Steam.")
    parser.add_argument("--only", type=int, action="append", help="just this app id")
    parser.add_argument("--releases-only", action="store_true",
                        help="just the new and upcoming games")
    args = parser.parse_args(argv)

    try:
        with connect() as conn:
            migrate(conn)
            forget_departed(conn)
            written = [r[0] for r in conn.execute("SELECT DISTINCT appid FROM pieces")]
            picked = dict(conn.execute(
                "SELECT appid, listed_on FROM games WHERE listed_on IS NOT NULL").fetchall())
    except psycopg.Error as exc:  # no traceback: it could name the database's address
        print(f"Can't reach the database: {type(exc).__name__}")
        return 1
    client, failures = SteamClient(), 0
    today = datetime.now(UTC).date()
    pick: list[int] = []
    if not args.only and pick_due(max(picked.values(), default=None), today):
        try:
            pick = new_and_upcoming(client, today)
        except (httpx.HTTPError, SteamError, ValueError) as exc:
            failures += 1
            why = exc if isinstance(exc, SteamError) else type(exc).__name__
            print(f"New and upcoming games FAILED, old lists kept: {why}", flush=True)
    fixed = [] if args.releases_only else [*GAMES, *written]
    appids = args.only or list(dict.fromkeys([*(pick or picked), *fixed]))
    with tempfile.TemporaryDirectory() as tmp:
        for appid in appids:
            name = GAMES.get(appid, "")[:30]
            folder = Path(tmp) / str(appid)
            try:
                details = fetch_game(client, appid, folder)[0]
                name = details["name"][:30]
                art = find_art(client, appid, details)
                # A connection per game: the database may drop one left idle while fetching.
                with connect() as conn:
                    counts = update_game(conn, folder)
                    conn.execute("UPDATE games SET art = %s WHERE appid = %s",
                                 [Jsonb(art) if art else None, appid])
            except (httpx.HTTPError, SteamError, psycopg.Error, KeyError, ValueError) as exc:
                failures += 1
                # The type only: a database error's text could include the connection.
                why = exc if isinstance(exc, SteamError) else type(exc).__name__
                print(f"{appid:>8} {name:30} FAILED, old data kept: {why}", flush=True)
                continue
            print(f"{appid:>8} {name:30} "
                  + ", ".join(f"{n} {what}" for what, n in counts.items()), flush=True)
    if pick:
        try:
            with connect() as conn:
                conn.execute("UPDATE games SET listed_on = CASE WHEN appid = ANY(%s) "
                             "THEN %s::date END", [pick, today])
        except psycopg.Error as exc:
            failures += 1
            print(f"New and upcoming games FAILED, old lists kept: {type(exc).__name__}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

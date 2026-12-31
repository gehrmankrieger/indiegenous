"""The site's data in Postgres: writers, pieces, notes, votes, games and pages.

Plain SQL with psycopg; rows come back as dicts. Nothing here calls a model.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.graphs.factcheck import find_span
from app.ingest.releases import section, steam_day

NEW_WRITER_DAYS = 30  # new writers publish at most one piece a day for this long
FACT_LINE = re.compile(r"^([A-Za-z][^:]{0,40}): (.*)$")  # "Price on Steam (US): $29.99"


def rows(conn: psycopg.Connection, sql: str, params: Sequence[Any] = ()) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params).fetchall()


def row(conn: psycopg.Connection, sql: str, params: Sequence[Any] = ()) -> dict | None:
    found = rows(conn, sql, params)
    return found[0] if found else None


# --- Writers ------------------------------------------------------------------------------------

USER_COLUMNS = "id, name, avatar_url, industry, editor_on, created_at"


def account_hash(provider: str, provider_id: str) -> str:
    """Stands for a deleted account. Keyed, because sign-in ids are short enough to guess."""
    return hmac.new(os.environ.get("SITE_API_KEY", "").encode(),
                    f"{provider}:{provider_id}".encode(), hashlib.sha256).hexdigest()


def forget_departed(conn) -> None:
    """Drop what was kept of accounts deleted more than a day ago."""
    with conn.transaction():
        conn.execute("DELETE FROM departed WHERE left_at < now() - interval '1 day'")
        conn.execute("UPDATE ai_calls SET departed = NULL WHERE departed IS NOT NULL "
                     "AND departed NOT IN (SELECT account FROM departed)")


def upsert_user(conn, provider: str, provider_id: str, name: str,
                avatar_url: str | None) -> dict:
    """Create or update a writer. One who deleted their account in the past day gets that
    day's limits back, not a fresh set."""
    forget_departed(conn)
    account = account_hash(provider, provider_id)
    with conn.transaction():
        user = save_user(conn, provider, provider_id, name, avatar_url)
        back = row(conn, "DELETE FROM departed WHERE account = %s RETURNING last_published_at",
                   [account])
        if back:
            conn.execute("UPDATE users SET last_published_at = %s WHERE id = %s",
                         [back["last_published_at"], user["id"]])
            conn.execute("UPDATE ai_calls SET user_id = %s, departed = NULL WHERE departed = %s",
                         [user["id"], account])
    return user


def save_user(conn, provider: str, provider_id: str, name: str, avatar_url: str | None) -> dict:
    return row(conn, f"""
        INSERT INTO users (provider, provider_id, name, avatar_url) VALUES (%s, %s, %s, %s)
        ON CONFLICT (provider, provider_id)
        DO UPDATE SET name = excluded.name, avatar_url = excluded.avatar_url
        RETURNING {USER_COLUMNS}""", [provider, provider_id, name, avatar_url])


def get_user(conn, user_id: int) -> dict | None:
    return row(conn, f"SELECT {USER_COLUMNS} FROM users WHERE id = %s", [user_id])


def delete_user(conn, user_id: int) -> None:
    """Remove a writer and everything they made: their pieces (with those pieces' notes and
    votes) and their own votes. The AI spend log keeps its rows, without the writer's id or
    the deleted pieces' ids, so daily spend totals stay right. For a day, a hash of the
    account is kept so its daily limits still count if it comes back."""
    forget_departed(conn)
    with conn.transaction():
        user = row(conn, "SELECT provider, provider_id, last_published_at FROM users "
                         "WHERE id = %s FOR UPDATE", [user_id])
        if user is None:
            return
        account = account_hash(user["provider"], user["provider_id"])
        conn.execute("INSERT INTO departed (account, last_published_at) VALUES (%s, %s)",
                     [account, user["last_published_at"]])
        conn.execute("UPDATE ai_calls SET user_id = NULL, departed = CASE WHEN created_at > "
                     "now() - interval '1 day' THEN %s END WHERE user_id = %s",
                     [account, user_id])
        conn.execute("DELETE FROM votes WHERE user_id = %s", [user_id])
        conn.execute("DELETE FROM pieces WHERE author_id = %s", [user_id])  # notes, votes cascade
        conn.execute("DELETE FROM users WHERE id = %s", [user_id])


def update_user(conn, user_id: int, editor_on: bool | None, industry: str | None,
                clear_industry: bool = False) -> dict | None:
    return row(conn, f"""
        UPDATE users SET editor_on = coalesce(%s, editor_on),
                         industry = CASE WHEN %s THEN NULL ELSE coalesce(%s, industry) END
        WHERE id = %s RETURNING {USER_COLUMNS}""",
        [editor_on, clear_industry, industry, user_id])


def may_publish(conn, user: dict) -> bool:
    """New writers (first 30 days) publish one piece a day."""
    recent = row(conn, """
        SELECT created_at > now() - make_interval(days => %s) AS new,
               coalesce(last_published_at > now() - interval '1 day', false) AS today
        FROM users WHERE id = %s""", [NEW_WRITER_DAYS, user["id"]])
    return not (recent["new"] and recent["today"])


# --- Pieces ---------------------------------------------------------------------------------------

PIECE_FIELDS = ("appid", "kind", "title", "body", "verdict", "platform", "version_played",
                "patch_url", "source_urls", "rumor", "ai_drafted", "got_free", "sponsored",
                "affiliate")


def publish(conn, user: dict, data: dict) -> int | None:
    """Save a new piece and return its id, or None if the writer has to wait. The writer's
    row is locked, so pieces sent at the same moment are counted one after the other."""
    with conn.transaction():
        conn.execute("SELECT 1 FROM users WHERE id = %s FOR UPDATE", [user["id"]])
        return create_piece(conn, user["id"], data) if may_publish(conn, user) else None


def create_piece(conn, author_id: int, data: dict) -> int:
    columns = ", ".join(("author_id", *PIECE_FIELDS))
    marks = ", ".join(["%s"] * (len(PIECE_FIELDS) + 1))
    with conn.transaction():
        found = row(conn, f"INSERT INTO pieces ({columns}) VALUES ({marks}) RETURNING id",
                    [author_id, *(data.get(f) for f in PIECE_FIELDS)])
        conn.execute("UPDATE users SET last_published_at = now() WHERE id = %s", [author_id])
    return found["id"]


def update_piece(conn, piece_id: int, data: dict) -> bool:
    """Save a writer's edit; returns whether the text changed and needs a new fact check.

    Until that check is done, notes on claims still in the text stay, so an edit can't hide
    a note it didn't deal with. Notes on claims that are gone go with them."""
    with conn.transaction():
        old = row(conn, f"SELECT {', '.join(PIECE_FIELDS)} FROM pieces WHERE id = %s FOR UPDATE",
                  [piece_id])
        if old is None or all(old[f] == data.get(f) for f in PIECE_FIELDS):
            return False
        sets = ", ".join(f"{f} = %s" for f in PIECE_FIELDS)
        conn.execute(f"UPDATE pieces SET {sets}, edited_at = now() WHERE id = %s",
                     [*(data.get(f) for f in PIECE_FIELDS), piece_id])
        if old["body"] == data["body"]:
            return False
        conn.execute("UPDATE pieces SET revision = revision + 1, check_status = 'pending' "
                     "WHERE id = %s", [piece_id])
        for note in rows(conn, "SELECT id, claim FROM notes WHERE piece_id = %s", [piece_id]):
            start = find_span(data["body"], note["claim"])
            if start < 0:
                conn.execute("DELETE FROM notes WHERE id = %s", [note["id"]])
            else:
                conn.execute("UPDATE notes SET start = %s WHERE id = %s", [start, note["id"]])
    return True


def delete_piece(conn, piece_id: int) -> None:
    """Remove a piece with its notes, replies and votes."""
    conn.execute("DELETE FROM pieces WHERE id = %s", [piece_id])


LIST_COLUMNS = """
    p.id, p.appid, g.name AS game, g.art, p.kind, p.title, left(p.body, 280) AS excerpt, p.verdict,
    p.rumor, p.ai_drafted, p.got_free, p.sponsored, p.affiliate, p.check_status,
    p.published_at, p.edited_at, u.id AS author_id, u.name AS author, u.avatar_url AS author_avatar,
    u.industry AS author_industry,
    coalesce((SELECT sum(value) FROM votes v WHERE v.piece_id = p.id), 0)::int AS score,
    (SELECT count(*) FROM notes n WHERE n.piece_id = p.id)::int AS notes
"""


def feed(conn, sort: str = "new", limit: int = 20, offset: int = 0,
         appid: int | None = None, author_id: int | None = None) -> list[dict]:
    """New: newest first. Top: votes, sinking with age (score / (hours + 2) ^ 1.5)."""
    where, params = [], []
    if appid is not None:
        where.append("p.appid = %s")
        params.append(appid)
    if author_id is not None:
        where.append("p.author_id = %s")
        params.append(author_id)
    order = ("p.published_at DESC" if sort == "new" else
             "(coalesce((SELECT sum(value) FROM votes v WHERE v.piece_id = p.id), 0)) / "
             "power(extract(epoch FROM now() - p.published_at) / 3600 + 2, 1.5) DESC, "
             "p.published_at DESC")
    order += ", p.id DESC"  # a fixed order for ties, so pages don't overlap
    clause = f"WHERE {' AND '.join(where)}" if where else ""
    return rows(conn, f"""
        SELECT {LIST_COLUMNS} FROM pieces p JOIN users u ON u.id = p.author_id
        JOIN games g ON g.appid = p.appid {clause}
        ORDER BY {order} LIMIT %s OFFSET %s""", [*params, limit, offset])


def count_pieces(conn, author_id: int) -> int:
    return row(conn, "SELECT count(*)::int AS n FROM pieces WHERE author_id = %s", [author_id])["n"]


def get_piece(conn, piece_id: int, viewer_id: int | None = None) -> dict | None:
    piece = row(conn, f"""
        SELECT {LIST_COLUMNS}, p.body, p.platform, p.version_played, p.patch_url,
               p.source_urls, p.check_results,
               (SELECT value FROM votes v WHERE v.piece_id = p.id AND v.user_id = %s) AS my_vote
        FROM pieces p JOIN users u ON u.id = p.author_id JOIN games g ON g.appid = p.appid
        WHERE p.id = %s""", [viewer_id, piece_id])
    if piece is None:
        return None
    piece["notes_list"] = rows(conn, """
        SELECT id, claim, start, text, url, reply, reply_url, replied_at
        FROM notes WHERE piece_id = %s ORDER BY start, id""", [piece_id])
    found = (piece["check_results"] or {}).get("results", [])
    piece["unchecked"] = sum(r["verdict"] == "not_checked" for r in found)
    return piece


def save_check(conn, piece_id: int, revision: int, status: str, results: dict | None,
               notes: Sequence[dict] = ()) -> bool:
    """Save a fact check of one revision; returns False, saving nothing, if the piece was
    edited or deleted meanwhile.

    A check that didn't finish leaves the notes alone. A finished one replaces them, and the
    writer's reply stays on a note about the same claim from the same source."""
    with conn.transaction():
        now = row(conn, "SELECT revision FROM pieces WHERE id = %s FOR UPDATE", [piece_id])
        if now is None or now["revision"] != revision:
            return False
        if status != "done":
            conn.execute("UPDATE pieces SET check_status = %s WHERE id = %s", [status, piece_id])
            return True
        replies = {(r["claim"], r["url"]): (r["reply"], r["reply_url"], r["replied_at"])
                   for r in rows(conn, "SELECT * FROM notes WHERE piece_id = %s "
                                       "AND reply IS NOT NULL", [piece_id])}
        conn.execute("DELETE FROM notes WHERE piece_id = %s", [piece_id])
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO notes (piece_id, claim, start, text, url, reply, reply_url, "
                "replied_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                [(piece_id, n["claim"], n["start"], n["text"], n["url"],
                  *replies.get((n["claim"], n["url"]), (None, None, None))) for n in notes])
        conn.execute("UPDATE pieces SET check_status = %s, check_results = %s WHERE id = %s",
                     [status, Jsonb(results) if results is not None else None, piece_id])
    return True


def note_author(conn, note_id: int) -> int | None:
    """Who wrote the piece a note is on."""
    found = row(conn, "SELECT p.author_id FROM notes n JOIN pieces p ON p.id = n.piece_id "
                      "WHERE n.id = %s", [note_id])
    return found["author_id"] if found else None


def set_reply(conn, note_id: int, text: str | None, url: str | None) -> None:
    """The writer's reply under a fact note; no text removes it."""
    conn.execute("""
        UPDATE notes SET reply = %s::text, reply_url = %s,
                         replied_at = CASE WHEN %s::text IS NULL THEN NULL ELSE now() END
        WHERE id = %s""", [text, url, text, note_id])


def pending_pieces(conn, author_id: int) -> list[tuple[int, int]]:
    """(id, revision) of a writer's pieces that wait for a fact check."""
    return [(r["id"], r["revision"]) for r in rows(
        conn, "SELECT id, revision FROM pieces WHERE check_status = 'pending' "
              "AND author_id = %s ORDER BY id", [author_id])]


def writers_waiting(conn) -> list[int]:
    """Writers with a piece that waits for a fact check, the longest waiting first."""
    return [r["author_id"] for r in rows(
        conn, "SELECT author_id FROM pieces WHERE check_status = 'pending' "
              "GROUP BY author_id ORDER BY min(id)")]


def vote(conn, piece_id: int, user_id: int, value: int) -> int:
    if value == 0:
        conn.execute("DELETE FROM votes WHERE piece_id = %s AND user_id = %s",
                     [piece_id, user_id])
    else:
        conn.execute("""
            INSERT INTO votes (piece_id, user_id, value) VALUES (%s, %s, %s)
            ON CONFLICT (piece_id, user_id) DO UPDATE SET value = excluded.value""",
            [piece_id, user_id, value])
    return row(conn, "SELECT coalesce(sum(value), 0)::int AS score FROM votes "
                     "WHERE piece_id = %s", [piece_id])["score"]


# --- Games ----------------------------------------------------------------------------------------


PREVIEWS = 2  # pieces shown under a new or upcoming game


def list_games(conn) -> list[dict]:
    """Every game by name. ``released`` is set once it's out, ``coming`` before that;
    ``section`` ('new' or 'upcoming') marks the ones on the front page, which carry their
    best-voted pieces as ``previews``."""
    games = rows(conn, """
        SELECT g.appid, g.name, g.art, g.listed_on,
               (SELECT count(*) FROM pieces p WHERE p.appid = g.appid)::int AS pieces,
               (SELECT text FROM passages s WHERE s.id = g.appid || ':review_score:steam:0')
                 AS review_score,
               (SELECT substring(text FROM 'Release date: ([^\n]*)') FROM passages s
                 WHERE s.id = g.appid || ':store:store:0') AS released
        FROM games g ORDER BY g.name""")
    today = datetime.now(UTC).date()
    for g in games:
        day = steam_day(g["released"])
        out = day is not None and day <= today
        g["released"], g["coming"] = (day, None) if out else (None, day)
        g["section"] = section(day, today) if g.pop("listed_on") else None
        g["previews"] = []
    shown = {g["appid"]: g for g in games if g["section"]}
    for piece in rows(conn, f"""
            SELECT * FROM (
                SELECT {LIST_COLUMNS}, row_number() OVER (PARTITION BY p.appid ORDER BY
                    (SELECT coalesce(sum(value), 0) FROM votes v WHERE v.piece_id = p.id) DESC,
                    p.published_at DESC, p.id DESC) AS place
                FROM pieces p JOIN users u ON u.id = p.author_id JOIN games g ON g.appid = p.appid
                WHERE p.appid = ANY(%s)) ranked
            WHERE place <= %s ORDER BY place""", [list(shown), PREVIEWS]):
        del piece["place"]
        shown[piece["appid"]]["previews"].append(piece)
    return games


def facts(text: str) -> dict[str, str]:
    """'Key: value' lines of a store passage, as a dict."""
    out = {}
    for line in text.splitlines()[1:]:
        found = FACT_LINE.match(line.strip())
        if found:
            out[found.group(1)] = found.group(2)
    return out


def game_page(conn, appid: int) -> dict | None:
    game = row(conn, "SELECT appid, name, art FROM games WHERE appid = %s", [appid])
    if game is None:
        return None
    passages = {r["kind"]: r for r in rows(conn, """
        SELECT kind, text, url, published FROM passages
        WHERE id = ANY(%s)""", [[f"{appid}:store:store:0", f"{appid}:requirements:store:0",
                                f"{appid}:review_score:steam:0"]])}
    store = passages.get("store")
    score = passages.get("review_score")
    game["store"] = facts(store["text"]) if store else {}
    game["store_url"] = store["url"] if store else f"https://store.steampowered.com/app/{appid}/"
    game["store_as_of"] = store["published"] if store else None
    game["requirements"] = passages["requirements"]["text"] if "requirements" in passages else None
    game["review_score"] = facts(score["text"]) if score else {}
    game["patches"] = rows(conn, """
        SELECT min(title) AS title, min(url) AS url, max(published) AS published,
               max(version) AS version
        FROM passages WHERE appid = %s AND kind = 'patch'
        GROUP BY source_id ORDER BY max(published) DESC NULLS LAST LIMIT 8""", [appid])
    digest = row(conn, "SELECT body, model, created_at FROM digests WHERE appid = %s", [appid])
    game["digest"] = digest
    game["months"] = rows(conn, """
        SELECT to_char(month, 'YYYY-MM') AS month, up, down, patches FROM review_months
        WHERE appid = %s ORDER BY month""", [appid])
    game["pieces"] = feed(conn, appid=appid, limit=21)  # one over a page: is there more?
    return game


# --- Pages ----------------------------------------------------------------------------------


def get_page(conn, slug: str) -> dict | None:
    return row(conn, "SELECT slug, title, markdown, updated_at FROM site_pages WHERE slug = %s",
               [slug])


def set_page(conn, slug: str, title: str, markdown: str) -> None:
    conn.execute("""
        INSERT INTO site_pages (slug, title, markdown) VALUES (%s, %s, %s)
        ON CONFLICT (slug) DO UPDATE SET title = excluded.title, markdown = excluded.markdown,
                                         updated_at = now()""", [slug, title, markdown])

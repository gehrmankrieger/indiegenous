"""The site's data in Postgres: writers, pieces, notes, votes, games and pages.

Plain SQL with psycopg; rows come back as dicts. Nothing here calls a model.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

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


def upsert_user(conn, provider: str, provider_id: str, name: str,
                avatar_url: str | None) -> dict:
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
    the deleted pieces' ids, so daily spend totals stay right."""
    with conn.transaction():
        conn.execute("UPDATE ai_calls SET user_id = NULL WHERE user_id = %s", [user_id])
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
        SELECT (now() - %s::timestamptz) < make_interval(days => %s) AS new,
               (SELECT count(*) FROM pieces WHERE author_id = %s
                  AND published_at > now() - interval '1 day') AS today""",
        [user["created_at"], NEW_WRITER_DAYS, user["id"]])
    return not (recent["new"] and recent["today"] >= 1)


# --- Pieces ---------------------------------------------------------------------------------------

PIECE_FIELDS = ("appid", "kind", "title", "body", "verdict", "platform", "version_played",
                "patch_url", "source_urls", "rumor", "ai_drafted", "got_free", "sponsored",
                "affiliate")


def create_piece(conn, author_id: int, data: dict) -> int:
    columns = ", ".join(("author_id", *PIECE_FIELDS))
    marks = ", ".join(["%s"] * (len(PIECE_FIELDS) + 1))
    found = row(conn, f"INSERT INTO pieces ({columns}) VALUES ({marks}) RETURNING id",
                [author_id, *(data.get(f) for f in PIECE_FIELDS)])
    return found["id"]


LIST_COLUMNS = """
    p.id, p.appid, g.name AS game, p.kind, p.title, left(p.body, 280) AS excerpt, p.verdict,
    p.rumor, p.ai_drafted, p.got_free, p.sponsored, p.affiliate, p.check_status,
    p.published_at, u.id AS author_id, u.name AS author, u.avatar_url AS author_avatar,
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
    clause = f"WHERE {' AND '.join(where)}" if where else ""
    return rows(conn, f"""
        SELECT {LIST_COLUMNS} FROM pieces p JOIN users u ON u.id = p.author_id
        JOIN games g ON g.appid = p.appid {clause}
        ORDER BY {order} LIMIT %s OFFSET %s""", [*params, limit, offset])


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
        SELECT claim, start, text, url FROM notes WHERE piece_id = %s ORDER BY start""",
        [piece_id])
    return piece


def save_check(conn, piece_id: int, status: str, results: dict | None,
               notes: Sequence[dict] = ()) -> None:
    with conn.transaction():
        conn.execute("DELETE FROM notes WHERE piece_id = %s", [piece_id])
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO notes (piece_id, claim, start, text, url) "
                "VALUES (%s, %s, %s, %s, %s)",
                [(piece_id, n["claim"], n["start"], n["text"], n["url"]) for n in notes])
        conn.execute("UPDATE pieces SET check_status = %s, check_results = %s WHERE id = %s",
                     [status, Jsonb(results) if results is not None else None, piece_id])


def pending_pieces(conn) -> list[int]:
    return [r["id"] for r in rows(
        conn, "SELECT id FROM pieces WHERE check_status = 'pending' ORDER BY id")]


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


def list_games(conn) -> list[dict]:
    return rows(conn, """
        SELECT g.appid, g.name,
               (SELECT count(*) FROM pieces p WHERE p.appid = g.appid)::int AS pieces,
               (SELECT text FROM passages s WHERE s.id = g.appid || ':review_score:steam:0')
                 AS review_score
        FROM games g ORDER BY g.name""")


def facts(text: str) -> dict[str, str]:
    """'Key: value' lines of a store passage, as a dict."""
    out = {}
    for line in text.splitlines()[1:]:
        found = FACT_LINE.match(line.strip())
        if found:
            out[found.group(1)] = found.group(2)
    return out


def game_page(conn, appid: int) -> dict | None:
    game = row(conn, "SELECT appid, name FROM games WHERE appid = %s", [appid])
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
    game["pieces"] = feed(conn, appid=appid, limit=20)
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

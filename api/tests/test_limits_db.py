"""The daily limits against a real Postgres: accounts that leave and come back, and runs and
pieces sent at the same moment. Skipped unless TEST_DATABASE_URL is set; everything happens in
a schema of its own, dropped at the end. No model calls.
"""

from __future__ import annotations

import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from psycopg import sql

from app import checks, spend, store
from app.db import MIGRATIONS_DIR
from app.llm import Call

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

DATA = {"appid": 1, "kind": "opinion", "title": "Take", "body": "Text", "source_urls": [],
        "rumor": False, "ai_drafted": False, "got_free": False, "sponsored": False,
        "affiliate": False}


@pytest.fixture
def connect():
    schema, made = f"test_{uuid.uuid4().hex}", []

    def new():
        conn = psycopg.connect(URL, autocommit=True, options=f"-c search_path={schema}")
        made.append(conn)
        return conn

    conn = new()
    conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    # 001 needs pgvector, for passages these tests don't use; the rest needs only its games.
    conn.execute("CREATE TABLE games (appid integer PRIMARY KEY, name text NOT NULL)")
    files = [p for p in sorted(MIGRATIONS_DIR.glob("*.sql")) if not p.name.startswith("001")]
    for path in files * 2:  # twice: the API runs every migration at each start
        conn.execute(path.read_text(encoding="utf-8"))
    conn.execute("INSERT INTO games VALUES (1, 'A game')")
    yield new
    conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
    for c in made:
        c.close()


def sign_in(conn, provider_id="s1"):
    return store.upsert_user(conn, "steam", provider_id, "Player", None)


def spent(conn, user, cost, purpose="editor", step="edit"):
    spend.record(conn, [Call(step, "m", 1, 1, 0, 0, 0, 0.1, cost)], purpose, user["id"])


def test_leaving_and_coming_back_keeps_the_days_limits(connect):
    conn = connect()
    user = sign_in(conn)
    assert store.publish(conn, user, DATA)
    spent(conn, user, 0.30)
    store.delete_user(conn, user["id"])
    kept = conn.execute("SELECT account FROM departed").fetchall()
    assert len(kept) == 1 and "s1" not in kept[0][0]

    other = sign_in(conn, "s2")
    assert spend.under_writer_budget(conn, other["id"])
    assert store.publish(conn, other, DATA)

    back = sign_in(conn)
    assert back["id"] != user["id"]
    assert not spend.under_writer_budget(conn, back["id"])
    assert spend.editor_runs_today(conn, back["id"]) == 1
    assert store.publish(conn, back, DATA) is None
    assert conn.execute("SELECT count(*) FROM departed").fetchone()[0] == 0


def test_a_deleted_account_is_forgotten_after_a_day(connect):
    conn = connect()
    user = sign_in(conn)
    spent(conn, user, 0.30)
    store.delete_user(conn, user["id"])
    conn.execute("UPDATE departed SET left_at = now() - interval '25 hours'")
    store.forget_departed(conn)
    assert conn.execute("SELECT count(*) FROM departed").fetchone()[0] == 0
    assert conn.execute("SELECT count(*), count(departed), count(user_id) FROM ai_calls "
                        ).fetchone() == (1, 0, 0)  # the spend stays, tied to nobody


def test_pieces_sent_at_once_count_as_more_than_one(connect):
    conn = connect()
    user = sign_in(conn)
    conns, start = [connect() for _ in range(5)], threading.Barrier(5)

    def send(c):
        start.wait()
        return store.publish(c, user, DATA)

    with ThreadPoolExecutor(5) as pool:
        ids = list(pool.map(send, conns))
    assert sum(i is not None for i in ids) == 1


def test_one_run_of_each_kind_per_writer(connect):
    a, b = connect(), connect()
    with spend.writer_lock(a, 7, "editor") as first:
        assert first
        for user, purpose, free in ((7, "editor", False), (7, "factcheck", True),
                                    (8, "editor", True)):
            with spend.writer_lock(b, user, purpose) as got:
                assert got is free
    with spend.writer_lock(b, 7, "editor") as again:
        assert again


def test_a_piece_sent_during_a_check_is_checked_by_that_run(connect, monkeypatch):
    a, b = connect(), connect()
    user = sign_in(a)
    first = store.create_piece(a, user["id"], DATA)
    order = []

    def check(conn, piece_id):
        order.append(piece_id)
        if piece_id == first:  # another piece arrives; its own run finds the lock taken
            second = store.create_piece(b, user["id"], DATA)
            assert checks.check_writer(b, user["id"]) == {}
            order.append(("sent", second))
        conn.execute("UPDATE pieces SET check_status = 'done' WHERE id = %s", [piece_id])
        return "done"

    monkeypatch.setattr(checks, "check_and_save", check)
    done = checks.check_writer(a, user["id"])
    assert order == [first, ("sent", order[1][1]), order[1][1]]
    assert set(done.values()) == {"done"} and len(done) == 2


def test_a_writer_over_budget_waits_instead_of_failing(connect, monkeypatch):
    conn = connect()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(checks, "new_model", lambda *_: pytest.fail("called the model"))
    user = sign_in(conn)
    piece = store.create_piece(conn, user["id"], DATA)
    spent(conn, user, 0.30)
    assert spend.under_daily_budget(conn)
    assert checks.check_writer(conn, user["id"]) == {(piece, 1): "pending"}
    assert store.writers_waiting(conn) == [user["id"]]

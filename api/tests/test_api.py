"""The API's access rules and the publish form, without a database."""

from __future__ import annotations

from contextlib import nullcontext

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import main
from app.main import PieceIn

BODY = "A long enough piece body. " * 5
DISCLOSED = {"ai_drafted": False, "got_free": False, "sponsored": False, "affiliate": False}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("SITE_API_KEY", "test-key")
    main.app.dependency_overrides[main.db] = lambda: None  # no database in these tests
    monkeypatch.setattr(main.spend, "writer_lock", lambda *args: nullcontext(True))
    monkeypatch.setattr(main.spend, "under_writer_budget", lambda *args: True)
    yield TestClient(main.app)  # not entered: the lifespan (pools) doesn't run
    main.app.dependency_overrides.clear()


def test_health_needs_no_key(client):
    assert client.get("/health").json() == {"ok": True}


def test_the_generated_api_docs_are_not_public(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_every_other_route_needs_the_site_key(client):
    assert client.get("/feed").status_code == 401
    assert client.get("/feed", headers={"X-Site-Key": "wrong"}).status_code == 401


def test_publishing_needs_a_signed_in_writer(client):
    response = client.post("/pieces", headers={"X-Site-Key": "test-key"},
                           json={"appid": 1, "kind": "opinion", "title": "Hi", "body": BODY,
                                 **DISCLOSED})
    assert response.status_code == 401


def test_no_site_key_configured_means_closed(client, monkeypatch):
    monkeypatch.delenv("SITE_API_KEY")
    assert client.get("/feed", headers={"X-Site-Key": ""}).status_code == 503


class FakeSaver:
    def __init__(self):
        self.deleted = []

    def delete_thread(self, thread_id):
        self.deleted.append(thread_id)


def test_deleting_an_account_drops_its_editor_sessions_then_the_writer(client, monkeypatch):
    fake, done = FakeSaver(), []
    main.app.dependency_overrides[main.signed_in] = lambda: {"id": 7, "editor_on": True}
    monkeypatch.setattr(main, "saver", lambda: fake)
    monkeypatch.setattr(main.sessions, "of_user", lambda conn, uid: [f"{uid}-a", f"{uid}-b"])
    monkeypatch.setattr(main.store, "delete_user",
                        lambda conn, uid: done.append((uid, list(fake.deleted))))
    response = client.delete("/me", headers={"X-Site-Key": "test-key"})
    assert response.status_code == 204
    assert done == [(7, ["7-a", "7-b"])]  # the sessions went first


def test_an_account_isnt_deleted_while_ai_works_for_it(client, monkeypatch):
    main.app.dependency_overrides[main.signed_in] = lambda: {"id": 7, "editor_on": True}
    monkeypatch.setattr(main.spend, "writer_lock",
                        lambda conn, uid, purpose: nullcontext(purpose != "factcheck"))
    monkeypatch.setattr(main.store, "delete_user", lambda *args: pytest.fail("deleted"))
    assert client.delete("/me", headers={"X-Site-Key": "test-key"}).status_code == 409


def test_the_editor_runs_once_at_a_time_and_within_the_writers_budget(client, monkeypatch):
    main.app.dependency_overrides[main.signed_in] = lambda: {"id": 7, "editor_on": True}
    monkeypatch.setattr(main.editor, "start", lambda *a, **k: pytest.fail("ran"))
    monkeypatch.setattr(main.spend, "editor_runs_today", lambda conn, uid: 0)
    ask = lambda: client.post("/editor", headers={"X-Site-Key": "test-key"},  # noqa: E731
                              json={"appid": 1, "body": BODY})
    monkeypatch.setattr(main.spend, "under_writer_budget", lambda *args: False)
    assert ask().status_code == 429
    monkeypatch.setattr(main.spend, "under_writer_budget", lambda *args: True)
    monkeypatch.setattr(main.spend, "writer_lock", lambda *args: nullcontext(False))
    assert "last draft" in ask().json()["detail"]


def test_a_finished_editor_session_is_deleted(client, monkeypatch):
    fake = FakeSaver()
    main.app.dependency_overrides[main.signed_in] = lambda: {"id": 7, "editor_on": True}
    monkeypatch.setattr(main, "saver", lambda: fake)
    monkeypatch.setattr(main, "editor_graph", lambda conn, ledger: None)
    monkeypatch.setattr(main.editor, "finish", lambda graph, session, accepted:
                        {"revised": "text", "applied": accepted})
    response = client.post("/editor/7-abc/finish", headers={"X-Site-Key": "test-key"},
                           json={"accepted": ["e1"]})
    assert response.status_code == 200
    assert fake.deleted == ["7-abc"]

    def unknown(graph, session, accepted):
        raise KeyError(session)

    monkeypatch.setattr(main.editor, "finish", unknown)
    response = client.post("/editor/7-gone/finish", headers={"X-Site-Key": "test-key"},
                           json={"accepted": []})
    assert response.status_code == 404
    assert fake.deleted == ["7-abc"]  # nothing deleted for a session that didn't finish


def test_the_editor_says_so_when_the_model_api_is_down(client, monkeypatch):
    def unreachable(*_args, **_kwargs):
        raise anthropic.APIConnectionError(
            request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))

    recorded = []
    main.app.dependency_overrides[main.signed_in] = lambda: {"id": 7, "editor_on": True}
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(main.spend, "editor_runs_today", lambda conn, uid: 0)
    monkeypatch.setattr(main.spend, "under_daily_budget", lambda conn: True)
    monkeypatch.setattr(main.spend, "record", lambda *args, **kwargs: recorded.append(args))
    monkeypatch.setattr(main.store, "row", lambda *args: {"name": "A game"})
    monkeypatch.setattr(main, "editor_graph", lambda conn, ledger: None)
    monkeypatch.setattr(main.editor, "start", unreachable)
    response = client.post("/editor", headers={"X-Site-Key": "test-key"},
                           json={"appid": 1, "body": BODY})
    assert response.status_code == 503
    assert "publishing still works" in response.json()["detail"]
    assert recorded  # what the run spent before the error is still saved


def test_each_kind_needs_its_fields():
    with pytest.raises(ValidationError, match="verdict"):
        PieceIn(appid=1, kind="review", title="Review", body=BODY, **DISCLOSED)
    with pytest.raises(ValidationError, match="patch notes"):
        PieceIn(appid=1, kind="patch", title="Patch", body=BODY, **DISCLOSED)
    with pytest.raises(ValidationError, match="source link"):
        PieceIn(appid=1, kind="news", title="News", body=BODY, **DISCLOSED)
    ok = PieceIn(appid=1, kind="opinion", title="Take", body=BODY, verdict="buy", **DISCLOSED)
    assert ok.verdict is None  # only reviews carry a verdict


def test_the_disclosure_form_has_no_defaults():
    with pytest.raises(ValidationError):
        PieceIn(appid=1, kind="opinion", title="Take", body=BODY)


# --- Editing, deleting and replying ---------------------------------------------------------

KEY = {"X-Site-Key": "test-key"}
OPINION = {"appid": 1, "kind": "opinion", "title": "Take", "body": BODY, **DISCLOSED}


@pytest.fixture
def writer(client, monkeypatch):
    """Writer 7 signed in, with piece 3 by writer 7; returns (client, piece, calls)."""
    calls = []
    piece = {"id": 3, "author_id": 7, "appid": 1, "kind": "opinion", "body": BODY}
    main.app.dependency_overrides[main.signed_in] = lambda: {"id": 7, "editor_on": True}
    monkeypatch.setattr(main.store, "row", lambda *args: piece)
    monkeypatch.setattr(main.store, "update_piece",
                        lambda conn, pid, data: data["body"] != piece["body"])
    monkeypatch.setattr(main.store, "delete_piece", lambda conn, pid: calls.append(("gone", pid)))
    monkeypatch.setattr(main.store, "set_reply", lambda conn, *args: calls.append(args))
    monkeypatch.setattr(main.spend, "fact_checks_today", lambda conn, uid: 0)
    monkeypatch.setattr(main, "run_check", lambda uid: calls.append(("check", uid)))
    return client, piece, calls


def test_only_changed_text_is_checked_again(writer):
    client, _, calls = writer
    assert client.put("/pieces/3", headers=KEY, json={**OPINION, "title": "New"}).status_code == 200
    assert calls == []
    edited = {**OPINION, "body": BODY + "More."}
    assert client.put("/pieces/3", headers=KEY, json=edited).status_code == 200
    assert calls == [("check", 7)]  # the writer's waiting pieces


def test_an_edit_keeps_the_game_and_kind(writer):
    client, _, _ = writer
    assert client.put("/pieces/3", headers=KEY, json={**OPINION, "appid": 2}).status_code == 422


def test_text_edits_are_capped_but_other_fixes_are_not(writer, monkeypatch):
    client, _, _ = writer
    monkeypatch.setattr(main.spend, "fact_checks_today", lambda conn, uid: 10)
    edited = {**OPINION, "body": BODY + "More."}
    assert client.put("/pieces/3", headers=KEY, json=edited).status_code == 429
    assert client.put("/pieces/3", headers=KEY, json={**OPINION, "got_free": True}).is_success


def test_text_edits_stop_at_the_writers_budget(writer, monkeypatch):
    client, _, calls = writer
    monkeypatch.setattr(main.spend, "under_writer_budget", lambda *args: False)
    edited = {**OPINION, "body": BODY + "More."}
    assert client.put("/pieces/3", headers=KEY, json=edited).status_code == 429
    assert client.put("/pieces/3", headers=KEY, json={**OPINION, "got_free": True}).is_success
    assert calls == []


def test_nobody_changes_someone_elses_piece(writer):
    client, piece, calls = writer
    piece["author_id"] = 8
    assert client.put("/pieces/3", headers=KEY, json=OPINION).status_code == 403
    assert client.delete("/pieces/3", headers=KEY).status_code == 403
    assert calls == []


def test_a_writer_deletes_their_piece(writer):
    client, _, calls = writer
    assert client.delete("/pieces/3", headers=KEY).status_code == 204
    assert calls == [("gone", 3)]


def test_replies_are_for_the_pieces_writer(writer, monkeypatch):
    client, _, calls = writer
    authors = {1: 7, 2: 8}
    monkeypatch.setattr(main.store, "note_author", lambda conn, nid: authors.get(nid))
    reply = {"text": "  See the patch notes. ", "url": "https://example.com/a"}
    assert client.put("/notes/1/reply", headers=KEY, json=reply).status_code == 204
    assert calls == [(1, "See the patch notes.", "https://example.com/a")]
    assert client.put("/notes/2/reply", headers=KEY, json=reply).status_code == 403
    assert client.put("/notes/9/reply", headers=KEY, json=reply).status_code == 404
    for bad in ({"text": "   "}, {"text": "Hi", "url": "javascript:alert(1)"}):
        assert client.put("/notes/1/reply", headers=KEY, json=bad).status_code == 422
    assert client.delete("/notes/1/reply", headers=KEY).status_code == 204
    assert calls[1:] == [(1, None, None)]


def test_the_feed_can_be_one_games_or_one_writers(client, monkeypatch):
    asked = []
    monkeypatch.setattr(main.store, "feed", lambda conn, **kwargs: asked.append(kwargs) or [])
    assert client.get("/feed?appid=5&offset=20&limit=21", headers=KEY).json() == []
    assert client.get("/feed?author_id=7&limit=999&offset=-1&sort=top", headers=KEY).is_success
    assert asked == [
        {"sort": "new", "limit": 21, "offset": 20, "appid": 5, "author_id": None},
        {"sort": "top", "limit": 50, "offset": 0, "appid": None, "author_id": 7}]

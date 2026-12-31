"""The HTTP API, for the web site's server (never called from browsers directly).

Every route but /health needs the X-Site-Key header to match SITE_API_KEY. The site signs
writers in and passes their id in X-User-Id; the API trusts it because only the site holds
the key.

Run locally from api/:  uv run uvicorn app.main:app --reload --port 8000
"""

from __future__ import annotations

import hmac
import logging
import os
import uuid
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import anthropic
from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, Header, HTTPException
from langgraph.checkpoint.postgres import PostgresSaver
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field, HttpUrl, StringConstraints, model_validator

from app import checks, sessions, spend, store
from app.config import database_url
from app.db import migrate
from app.graphs import editor
from app.graphs.factcheck import DbSources
from app.llm import Claude, Ledger

log = logging.getLogger(__name__)
POOLS: dict[str, ConnectionPool] = {}


def configure(conn) -> None:
    register_vector(conn)
    # One game's passages: keep walking the vector index until enough match (pgvector 0.8+).
    conn.execute("SET hnsw.iterative_scan = relaxed_order")


def saver() -> PostgresSaver:
    """The checkpointer that keeps paused editor sessions."""
    return PostgresSaver(POOLS["graphs"])


@asynccontextmanager
async def lifespan(app: FastAPI):
    url = database_url()
    # The database closes idle connections when it suspends, so each pool checks a
    # connection before lending it out and replaces it if it has been closed.
    check = ConnectionPool.check_connection
    POOLS["db"] = ConnectionPool(url, min_size=1, max_size=6, configure=configure, check=check,
                                 kwargs={"autocommit": True}, open=True)
    POOLS["graphs"] = ConnectionPool(url, min_size=1, max_size=3, check=check, open=True,
                                     kwargs={"autocommit": True, "prepare_threshold": 0,
                                             "row_factory": dict_row})
    saver().setup()  # the editor's paused sessions live here
    with POOLS["db"].connection() as conn:
        migrate(conn)
        store.forget_departed(conn)
        dropped = sessions.drop(saver(), sessions.unused_for(conn))
    if dropped:
        log.info("dropped %s editor sessions unused for %s days", dropped, sessions.SESSION_DAYS)
    yield
    for pool in POOLS.values():
        pool.close()


# The generated API docs (/docs, /redoc, /openapi.json) would be public, so they are off
# unless API_DOCS=1 (for local development).
_docs = os.environ.get("API_DOCS") == "1"
app = FastAPI(title="Player newsroom API", lifespan=lifespan,
              docs_url="/docs" if _docs else None, redoc_url="/redoc" if _docs else None,
              openapi_url="/openapi.json" if _docs else None)


@app.get("/health")
def health() -> dict:
    return {"ok": True}


# --- Access --------------------------------------------------------------------------------


def site_key(x_site_key: Annotated[str | None, Header()] = None) -> None:
    expected = os.environ.get("SITE_API_KEY")
    if not expected:
        raise HTTPException(503, "SITE_API_KEY is not set on the API")
    if not x_site_key or not hmac.compare_digest(x_site_key, expected):
        raise HTTPException(401, "bad site key")


def db():
    with POOLS["db"].connection() as conn:
        yield conn


Conn = Annotated[object, Depends(db)]


def viewer_id(x_user_id: Annotated[int | None, Header()] = None) -> int | None:
    return x_user_id


def signed_in(conn: Conn, user_id: Annotated[int | None, Depends(viewer_id)]) -> dict:
    user = store.get_user(conn, user_id) if user_id else None
    if user is None:
        raise HTTPException(401, "sign in first")
    return user


User = Annotated[dict, Depends(signed_in)]
api = APIRouter(dependencies=[Depends(site_key)])


# --- Writers ---------------------------------------------------------------------------------


class SignIn(BaseModel):
    provider: str = Field(max_length=40)
    provider_id: str = Field(max_length=100)
    name: str = Field(min_length=1, max_length=80)
    avatar_url: str | None = Field(default=None, max_length=500)


@api.post("/users")
def sign_in(body: SignIn, conn: Conn) -> dict:
    return store.upsert_user(conn, body.provider, body.provider_id, body.name, body.avatar_url)


@api.get("/users/{user_id}")
def profile(user_id: int, conn: Conn) -> dict:
    user = store.get_user(conn, user_id)
    if user is None:
        raise HTTPException(404, "no such writer")
    return {**user, "pieces": store.feed(conn, author_id=user_id, limit=21),
            "piece_count": store.count_pieces(conn, user_id)}


class Settings(BaseModel):
    editor_on: bool | None = None
    industry: str | None = Field(default=None, max_length=120)
    clear_industry: bool = False


@api.patch("/me")
def settings(body: Settings, user: User, conn: Conn) -> dict:
    industry = body.industry.strip() if body.industry and body.industry.strip() else None
    return store.update_user(conn, user["id"], body.editor_on, industry, body.clear_industry)


@api.get("/me")
def me(user: User, conn: Conn) -> dict:
    return {**user, "editor_runs_today": spend.editor_runs_today(conn, user["id"]),
            "editor_runs_per_day": spend.editor_runs_per_day(),
            "may_publish": store.may_publish(conn, user)}


@api.delete("/me", status_code=204)
def delete_me(user: User, conn: Conn) -> None:
    """Delete the writer's account: their editor sessions (which hold drafts) first, then
    the writer with their pieces, notes and votes. Not while AI works for them: that run's
    cost is saved when it ends, and would no longer count as theirs."""
    with (spend.writer_lock(conn, user["id"], "editor") as no_editor,
          spend.writer_lock(conn, user["id"], "factcheck") as no_check):
        if not (no_editor and no_check):
            raise HTTPException(409, "AI is still working on your text; try again in a minute")
        sessions.drop(saver(), sessions.of_user(conn, user["id"]))
        store.delete_user(conn, user["id"])


# --- Games and pages ---------------------------------------------------------------------------


@api.get("/games")
def games(conn: Conn) -> list[dict]:
    return store.list_games(conn)


@api.get("/games/{appid}")
def game(appid: int, conn: Conn) -> dict:
    page = store.game_page(conn, appid)
    if page is None:
        raise HTTPException(404, "no such game")
    return page


@api.get("/pages/{slug}")
def page(slug: str, conn: Conn) -> dict:
    found = store.get_page(conn, slug)
    if found is None:
        raise HTTPException(404, "no such page")
    return found


# --- Pieces ------------------------------------------------------------------------------------


class PieceIn(BaseModel):
    appid: int
    kind: Literal["review", "patch", "news", "opinion"]
    title: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=100, max_length=30000)
    verdict: Literal["buy", "wait", "skip"] | None = None
    platform: str | None = Field(default=None, max_length=60)
    version_played: str | None = Field(default=None, max_length=60)
    patch_url: HttpUrl | None = None
    source_urls: list[HttpUrl] = Field(default_factory=list, max_length=10)
    rumor: bool = False
    # The disclosure form and the AI-drafted label: required, no defaults.
    ai_drafted: bool
    got_free: bool
    sponsored: bool
    affiliate: bool

    @model_validator(mode="after")
    def fields_of_each_kind(self) -> PieceIn:
        if self.kind == "review" and not (self.verdict and self.platform and self.version_played):
            raise ValueError("a review needs a verdict, the platform and the version played")
        if self.kind == "patch" and not self.patch_url:
            raise ValueError("a patch take needs a link to the patch notes")
        if self.kind == "news" and not self.source_urls:
            raise ValueError("a news report needs at least one source link")
        if self.kind != "review":
            self.verdict = self.platform = self.version_played = None
        return self


def piece_data(body: PieceIn) -> dict:
    """The form as store.py takes it: links as plain text."""
    return {**body.model_dump(), "patch_url": str(body.patch_url) if body.patch_url else None,
            "source_urls": [str(u) for u in body.source_urls]}


def own_piece(piece_id: int, user: User, conn: Conn) -> dict:
    """The piece, if the signed-in writer wrote it."""
    found = store.row(conn, "SELECT id, author_id, appid, kind, body FROM pieces WHERE id = %s",
                      [piece_id])
    if found is None:
        raise HTTPException(404, "no such piece")
    if found["author_id"] != user["id"]:
        raise HTTPException(403, "only the writer can change a piece")
    return found


OwnPiece = Annotated[dict, Depends(own_piece)]


def run_check(author_id: int) -> None:
    with POOLS["db"].connection() as conn:
        checks.check_writer(conn, author_id)


@api.post("/pieces", status_code=201)
def publish(body: PieceIn, user: User, conn: Conn, background: BackgroundTasks) -> dict:
    if store.row(conn, "SELECT 1 FROM games WHERE appid = %s", [body.appid]) is None:
        raise HTTPException(422, "no such game")
    piece_id = store.publish(conn, user, piece_data(body))
    if piece_id is None:
        raise HTTPException(429, "new writers can publish one piece a day")
    background.add_task(run_check, user["id"])  # fact notes run on every published piece
    return {"id": piece_id}


@api.get("/feed")
def feed(conn: Conn, sort: Literal["new", "top"] = "new", limit: int = 20, offset: int = 0,
         appid: int | None = None, author_id: int | None = None) -> list[dict]:
    return store.feed(conn, sort=sort, limit=max(1, min(limit, 50)), offset=max(0, offset),
                      appid=appid, author_id=author_id)


@api.get("/pieces/{piece_id}")
def piece(piece_id: int, conn: Conn,
          user_id: Annotated[int | None, Depends(viewer_id)] = None) -> dict:
    found = store.get_piece(conn, piece_id, user_id)
    if found is None:
        raise HTTPException(404, "no such piece")
    return found


@api.put("/pieces/{piece_id}")
def edit(body: PieceIn, piece: OwnPiece, conn: Conn, background: BackgroundTasks) -> dict:
    """Change a published piece. New text is fact-checked again."""
    if (body.appid, body.kind) != (piece["appid"], piece["kind"]):
        raise HTTPException(422, "a piece's game and kind can't change")
    writer = piece["author_id"]
    if body.body != piece["body"] and (
            spend.fact_checks_today(conn, writer) >= spend.fact_checks_per_day()
            or not spend.under_writer_budget(conn, writer)):
        raise HTTPException(429, "too many text edits today; try again tomorrow")
    if store.update_piece(conn, piece["id"], piece_data(body)):
        background.add_task(run_check, writer)
    return {"id": piece["id"]}


@api.delete("/pieces/{piece_id}", status_code=204)
def delete_piece(piece: OwnPiece, conn: Conn) -> None:
    store.delete_piece(conn, piece["id"])


# --- Replies to fact notes ---------------------------------------------------------------------


class ReplyIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    url: HttpUrl | None = None


def own_note(note_id: int, user: User, conn: Conn) -> int:
    """The note's id, if it is on the signed-in writer's piece."""
    author = store.note_author(conn, note_id)
    if author is None:
        raise HTTPException(404, "this note is gone: the piece was checked again")
    if author != user["id"]:
        raise HTTPException(403, "only the piece's writer can reply to its notes")
    return note_id


OwnNote = Annotated[int, Depends(own_note)]


@api.put("/notes/{note_id}/reply", status_code=204)
def reply(body: ReplyIn, note: OwnNote, conn: Conn) -> None:
    store.set_reply(conn, note, body.text, str(body.url) if body.url else None)


@api.delete("/notes/{note_id}/reply", status_code=204)
def delete_reply(note: OwnNote, conn: Conn) -> None:
    store.set_reply(conn, note, None, None)


class VoteIn(BaseModel):
    value: Literal[-1, 0, 1]


@api.post("/pieces/{piece_id}/vote")
def vote(piece_id: int, body: VoteIn, user: User, conn: Conn) -> dict:
    if store.row(conn, "SELECT 1 FROM pieces WHERE id = %s", [piece_id]) is None:
        raise HTTPException(404, "no such piece")
    return {"score": store.vote(conn, piece_id, user["id"], body.value)}


# --- The AI editor --------------------------------------------------------------------------------


class EditorIn(BaseModel):
    appid: int
    body: str = Field(min_length=100, max_length=30000)


class Choices(BaseModel):
    accepted: list[str] = Field(default_factory=list, max_length=50)


def editor_graph(conn, ledger: Ledger):
    return editor.build_editor(Claude(ledger=ledger), DbSources(conn), saver())


@api.post("/editor")
def editor_start(body: EditorIn, user: User, conn: Conn) -> dict:
    if not user["editor_on"]:
        raise HTTPException(403, "the AI editor is off in your settings")
    with spend.writer_lock(conn, user["id"], "editor") as mine:
        if not mine:
            raise HTTPException(429, "the editor is still reading your last draft")
        return run_editor(body, user, conn)


def run_editor(body: EditorIn, user: dict, conn) -> dict:
    if (spend.editor_runs_today(conn, user["id"]) >= spend.editor_runs_per_day()
            or not spend.under_writer_budget(conn, user["id"])):
        raise HTTPException(429, "editor limit for today reached")
    if not os.environ.get("ANTHROPIC_API_KEY") or not spend.under_daily_budget(conn):
        raise HTTPException(503, "AI help is paused for today; publishing still works")
    game_row = store.row(conn, "SELECT name FROM games WHERE appid = %s", [body.appid])
    if game_row is None:
        raise HTTPException(422, "no such game")
    ledger = Ledger(budget=spend.RUN_BUDGET)
    session = f"{user['id']}-{uuid.uuid4().hex}"
    try:
        paused = editor.start(editor_graph(conn, ledger), body.body, body.appid,
                              game_row["name"], session=session)
    except anthropic.APIError as exc:
        raise HTTPException(503, "AI help is unavailable right now; publishing still works") \
            from exc
    finally:
        spend.record(conn, ledger.calls, "editor", user["id"])
    return paused


@api.post("/editor/{session}/finish")
def editor_finish(session: str, body: Choices, user: User, conn: Conn) -> dict:
    if not session.startswith(f"{user['id']}-"):
        raise HTTPException(404, "no such editor session")
    try:
        out = editor.finish(editor_graph(conn, Ledger(budget=0)), session, body.accepted)
    except KeyError as exc:
        raise HTTPException(404, "no such editor session") from exc
    sessions.drop(saver(), [session])  # done: the draft isn't kept
    return out


app.include_router(api)

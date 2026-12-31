"""The fact-checker, as two LangGraph graphs.

Main graph, one run per piece:

    extract -> screen -> check (one branch per claim, in parallel) -> notes

Per-claim graph, run inside each `check` branch:

    route by kind -> store | patch | players | news -> judge -> verify
                                  ^                                  |
                                  +-------- rewrite <----------------+  (thin evidence:
                                                                        at most 2 retries)

The model does four jobs: extract (find the claims), search (the web, for news), rewrite (a
new search when the first found nothing) and judge (weigh the evidence). Code does the rest
and checks the model's work twice:
- every claim must be found word for word in the piece, so the AI never adds claims;
- every quote must be found word for word in the passage it cites, so a citation is never
  invented. Web passages are the text the API itself cites from the pages.
Notes are written by code from verified quotes only, and only for contradicted claims.

Draw the graphs: uv run python -m app.graphs.factcheck
"""

from __future__ import annotations

import operator
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Annotated, Literal, Protocol, TypedDict

import psycopg
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from pydantic import BaseModel, Field

from app.graphs import prompts
from app.llm import BudgetExceeded, Model, ModelError, WebFindings
from app.rag import search as rag
from app.rag.search import Hit

Kind = Literal["patch", "store", "players", "news", "opinion"]
EXTRACT_EFFORT: str | None = None  # None: the model's default effort
JUDGE_EFFORT: str | None = None
MAX_CONCURRENCY = 8  # claims checked at once
MIN_QUOTE = 8  # characters: a citation must quote more than a word or two
MAX_RETRIES = 2  # new searches after the first, when the evidence is thin
MAX_SEARCHES = 3  # web searches per news claim
MAX_WEB_PAGES = 8

# --- What the model returns (structured output) ---------------------------------------


class ExtractedClaim(BaseModel):
    text: str = Field(description="The claim copied word for word from the piece.")
    kind: Kind
    standalone: str = Field(description="The claim rewritten to make sense on its own.")


class Extraction(BaseModel):
    claims: list[ExtractedClaim]


class Judgement(BaseModel):
    # The model writes the fields in this order, so the evidence and the reason come first
    # and the verdict follows from them, rather than being decided before them.
    passage: str = Field(
        description="Label of the passage that settles the claim, like P2. Empty if none does.")
    quote: str = Field(
        description="Words copied exactly from that passage. Empty if no passage settles it.")
    reason: str = Field(description="One short, neutral sentence on what the source says.")
    verdict: Literal["supported", "contradicted", "not_enough_evidence"]


class Rewrite(BaseModel):
    query: str = Field(description="A new search query, at most 12 words.")


# --- What the graph produces --------------------------------------------------------------


class Result(BaseModel):
    claim: str
    kind: str
    start: int  # where the claim starts in the piece
    standalone: str
    verdict: Literal["supported", "contradicted", "not_enough_evidence", "not_checked"]
    judged: str | None = None  # the judge's verdict before the quote check
    passage_id: str | None = None
    quote: str | None = None
    source: str | None = None
    url: str | None = None
    date: str | None = None
    reason: str = ""
    citation_ok: bool | None = None  # None when nothing was cited
    retrieved: list[str] = Field(default_factory=list)
    queries: list[str] = Field(default_factory=list)  # searches tried, in order
    error: str | None = None


class Dropped(BaseModel):
    text: str
    kind: str
    reason: str


class Note(BaseModel):
    claim: str
    start: int
    text: str
    url: str | None


class Sources(Protocol):
    """Where evidence comes from; tests pass a fake."""

    def game_name(self, appid: int) -> str: ...
    def lookup(self, ids: Sequence[str]) -> list[Hit]: ...
    def search(self, query: str, appid: int, kinds: Sequence[str], k: int) -> list[Hit]: ...


class PieceState(TypedDict, total=False):
    piece: str
    appid: int
    game: str
    claims: list[ExtractedClaim]
    kept: list[dict]
    dropped: list[Dropped]
    results: Annotated[list[Result], operator.add]  # parallel branches append here
    notes: list[Note]


class ClaimState(TypedDict, total=False):
    claim: ExtractedClaim
    start: int
    appid: int
    game: str
    query: str  # set by rewrite; the first search uses the standalone claim
    queries: list[str]
    hits: list[Hit]
    judgement: Judgement | None
    error: str | None
    stop: bool
    result: Result


# --- Word-for-word checks -------------------------------------------------------------------

# One character for one, so positions in the plain text match the original.
PLAIN = str.maketrans({"‹": "<", "‘": "'", "’": "'", "“": '"', "”": '"',
                       "–": "-", "—": "-", " ": " "})


def find_span(haystack: str, needle: str) -> int:
    """Where ``needle`` starts in ``haystack``, word for word, or -1. Forgives only case,
    runs of whitespace, curly vs straight quotes and the prompts' stand-in for "<"."""
    words = needle.translate(PLAIN).split()
    if not words:
        return -1
    pattern = r"\s+".join(re.escape(w) for w in words)
    found = re.search(pattern, haystack.translate(PLAIN), re.IGNORECASE)
    return found.start() if found else -1


def by_label(hits: Sequence[Hit], label: str) -> Hit | None:
    number = re.search(r"\d+", label or "")
    if not number:
        return None
    n = int(number.group())
    return hits[n - 1] if 1 <= n <= len(hits) else None


# --- Evidence -------------------------------------------------------------------------------


class DbSources:
    """Sources backed by the passages in Postgres."""

    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def game_name(self, appid: int) -> str:
        row = self.conn.execute("SELECT name FROM games WHERE appid = %s", [appid]).fetchone()
        if not row:
            raise ValueError(f"unknown game {appid}")
        return row[0]

    def lookup(self, ids: Sequence[str]) -> list[Hit]:
        found = rag.fetch(self.conn, ids)
        return [found[i] for i in ids if i in found]

    def search(self, query: str, appid: int, kinds: Sequence[str], k: int) -> list[Hit]:
        return rag.search(self.conn, query, appid=appid, kinds=kinds, k=k)


DATE_FORMATS = ("%B %d, %Y", "%b %d, %Y", "%Y-%m-%d", "%d %B %Y", "%d %b %Y")


def page_date(age: str | None) -> datetime | None:
    """A page's date from the search engine's page_age, when it is a calendar date.
    Relative ages ("3 days ago") give None rather than a guess."""
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime((age or "").strip(), fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def web_hits(found: WebFindings) -> list[Hit]:
    """One passage per page, made of the excerpts the API cited from it."""
    pages: dict[str, Hit] = {}
    for cite in found.citations:
        hit = pages.get(cite.url)
        if hit is None:
            if len(pages) >= MAX_WEB_PAGES:
                continue
            pages[cite.url] = Hit(id=f"web:{cite.url}", kind="web", title=cite.title,
                                  heading=None, url=cite.url, text=cite.cited_text,
                                  published=page_date(found.page_ages.get(cite.url)))
        else:
            hit.text += "\n[...]\n" + cite.cited_text
    return list(pages.values())


# --- The graphs -------------------------------------------------------------------------------

ROUTES = {"store": "store", "patch": "patch", "players": "players", "news": "news"}
RETRIED = {"patch", "players"}  # routes whose search a rewrite can improve


def build(model: Model, sources: Sources):
    """The main graph, compiled; the per-claim graph is built inside it."""

    def base(state: ClaimState, hits: Sequence[Hit] = ()) -> dict:
        claim = state["claim"]
        return {"claim": claim.text, "kind": claim.kind, "start": state["start"],
                "standalone": claim.standalone, "retrieved": [h.id for h in hits],
                "queries": state.get("queries", [])}

    # Per-claim graph.
    def route(state: ClaimState) -> str:
        return ROUTES.get(state["claim"].kind, "unchecked")

    def query_of(state: ClaimState) -> tuple[str, list[str]]:
        query = state.get("query") or state["claim"].standalone
        return query, state.get("queries") or [query]

    def store(state: ClaimState) -> dict:
        appid = state["appid"]
        return {"hits": sources.lookup([f"{appid}:store:store:0",
                                        f"{appid}:requirements:store:0"])}

    def patch(state: ClaimState) -> dict:
        query, queries = query_of(state)
        return {"hits": sources.search(query, state["appid"], ["patch", "announcement"], 8),
                "queries": queries}

    def players(state: ClaimState) -> dict:
        appid = state["appid"]
        query, queries = query_of(state)
        score = sources.lookup([f"{appid}:review_score:steam:0"])
        return {"hits": score + sources.search(query, appid, ["review"], 6),
                "queries": queries}

    def news(state: ClaimState) -> dict:
        claim = state["claim"]
        try:
            found = model.search_web(
                "search", prompts.SEARCH_SYSTEM,
                prompts.search_user(state["game"], claim.text, claim.standalone),
                max_uses=MAX_SEARCHES)
        except (ModelError, BudgetExceeded) as exc:
            return {"hits": [], "error": str(exc)}
        return {"hits": web_hits(found), "queries": [claim.standalone]}

    def unchecked(state: ClaimState) -> dict:
        return {"result": Result(**base(state), verdict="not_checked",
                                 reason="No source for this kind of claim yet.")}

    def judge(state: ClaimState) -> dict:
        claim, hits = state["claim"], state["hits"]
        if not hits:
            return {"judgement": None}
        try:
            judgement = model.parse(
                "judge", Judgement, prompts.JUDGE_SYSTEM,
                prompts.judge_user(state["game"], claim.text, claim.standalone, hits),
                effort=JUDGE_EFFORT, max_tokens=4000,
            )
        except (ModelError, BudgetExceeded) as exc:
            return {"judgement": None, "error": str(exc)}
        return {"judgement": judgement, "error": None}

    def verify(state: ClaimState) -> dict:
        hits, judgement = state["hits"], state.get("judgement")
        common = base(state, hits)
        if judgement is None:
            if state.get("error"):
                return {"result": Result(**common, verdict="not_checked",
                                         error=state["error"])}
            return {"result": Result(**common, verdict="not_enough_evidence",
                                     reason="No matching source was found.")}
        if judgement.verdict == "not_enough_evidence":
            return {"result": Result(**common, verdict="not_enough_evidence",
                                     judged=judgement.verdict, reason=judgement.reason)}
        hit = by_label(hits, judgement.passage)
        quoted = (hit is not None and len(judgement.quote.strip()) >= MIN_QUOTE
                  and find_span(prompts.render_passage(hit), judgement.quote) >= 0)
        if not quoted:
            return {"result": Result(
                **common, verdict="not_enough_evidence", judged=judgement.verdict,
                quote=judgement.quote, reason=judgement.reason, citation_ok=False,
                error="the quote was not found in the cited passage")}
        return {"result": Result(
            **common, verdict=judgement.verdict, judged=judgement.verdict,
            passage_id=hit.id, quote=judgement.quote, source=hit.title, url=hit.url,
            date=f"{hit.published:%Y-%m-%d}" if hit.published else None,
            reason=judgement.reason, citation_ok=True)}

    def after_verify(state: ClaimState) -> str:
        """Retry with a new search only when the evidence was thin: the judge found nothing
        that settles the claim, or the search found no passage at all."""
        result = state["result"]
        thin = result.verdict == "not_enough_evidence" and result.citation_ok is None
        tries = len(state.get("queries", []))
        if thin and route(state) in RETRIED and tries <= MAX_RETRIES and not state.get("error"):
            return "rewrite"
        return END

    def rewrite(state: ClaimState) -> dict:
        claim, tried = state["claim"], state.get("queries", [])
        where = ("Steam player reviews" if route(state) == "players"
                 else "Steam patch notes and announcements")
        try:
            new = model.parse(
                "rewrite", Rewrite, prompts.REWRITE_SYSTEM,
                prompts.rewrite_user(state["game"], claim.text, claim.standalone, where,
                                     tried, [h.title for h in state.get("hits", [])]),
                max_tokens=2000,
            ).query.strip()
        except (ModelError, BudgetExceeded):
            return {"stop": True}
        if not new or new.lower() in {q.lower() for q in tried}:
            return {"stop": True}
        return {"query": new, "queries": [*tried, new], "judgement": None}

    def after_rewrite(state: ClaimState) -> str:
        return END if state.get("stop") else route(state)

    one = StateGraph(ClaimState)
    for name, step in (("store", store), ("patch", patch), ("players", players),
                       ("news", news), ("unchecked", unchecked), ("judge", judge),
                       ("verify", verify), ("rewrite", rewrite)):
        one.add_node(name, step)
    one.add_conditional_edges(START, route, ["store", "patch", "players", "news", "unchecked"])
    for name in ("store", "patch", "players", "news"):
        one.add_edge(name, "judge")
    one.add_edge("judge", "verify")
    one.add_conditional_edges("verify", after_verify, ["rewrite", END])
    one.add_conditional_edges("rewrite", after_rewrite, ["patch", "players", END])
    one.add_edge("unchecked", END)
    claim_graph = one.compile()

    # Main graph.
    def extract(state: PieceState) -> dict:
        found = model.parse(
            "extract", Extraction, prompts.EXTRACT_SYSTEM,
            prompts.extract_user(state["game"], state["piece"]),
            effort=EXTRACT_EFFORT, max_tokens=8000,
        )
        return {"claims": found.claims}

    def screen(state: PieceState) -> dict:
        kept, dropped, seen = [], [], set()
        for claim in state["claims"]:
            start = find_span(state["piece"], claim.text)
            if start < 0:
                reason = "not found word for word in the piece"
            elif claim.kind == "opinion":
                reason = "opinion: never checked"
            elif (start, len(claim.text)) in seen:
                reason = "duplicate"
            else:
                seen.add((start, len(claim.text)))
                kept.append({"claim": claim, "start": start})
                continue
            dropped.append(Dropped(text=claim.text, kind=claim.kind, reason=reason))
        return {"kept": kept, "dropped": dropped}

    def fan_out(state: PieceState):
        if not state["kept"]:
            return "notes"
        # News last: web searches cost the most. If the budget runs out, the claims left are
        # marked not checked and every finished one keeps its result.
        kept = sorted(state["kept"], key=lambda item: item["claim"].kind == "news")
        return [Send("check", {**item, "appid": state["appid"], "game": state["game"]})
                for item in kept]

    def check(task: ClaimState) -> dict:
        return {"results": [claim_graph.invoke(task)["result"]]}

    def notes(state: PieceState) -> dict:
        out = [Note(claim=r.claim, start=r.start, url=r.url, text=note_text(r))
               for r in sorted(state.get("results", []), key=lambda r: r.start)
               if r.verdict == "contradicted" and r.citation_ok]
        return {"notes": out}

    main = StateGraph(PieceState)
    for name, step in (("extract", extract), ("screen", screen), ("check", check),
                       ("notes", notes)):
        main.add_node(name, step)
    main.add_edge(START, "extract")
    main.add_edge("extract", "screen")
    main.add_conditional_edges("screen", fan_out, ["check", "notes"])
    main.add_edge("check", "notes")
    main.add_edge("notes", END)
    graph = main.compile()
    graph.claim_graph = claim_graph  # kept for drawing
    return graph


def note_text(r: Result) -> str:
    """A note says what the source says, never that the writer is wrong."""
    when = f" ({r.date})" if r.date else ""
    return f'{r.source}{when} says: "{r.quote}"'


def check_piece(piece: str, appid: int, model: Model, sources: Sources) -> PieceState:
    graph = build(model, sources)
    return graph.invoke(
        {"piece": piece, "appid": appid, "game": sources.game_name(appid), "results": []},
        config={"max_concurrency": MAX_CONCURRENCY},
    )


def main() -> int:
    graph = build(model=None, sources=None)  # type: ignore[arg-type]  drawing needs neither
    print("Main graph:\n" + graph.get_graph().draw_mermaid())
    print("Per-claim graph:\n" + graph.claim_graph.get_graph().draw_mermaid())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

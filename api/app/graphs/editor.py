"""The AI editor, a LangGraph graph that pauses for the writer.

    START -> suggest   --+
          -> factcheck --+-> review (pauses: the writer accepts or rejects each item) -> apply
          -> disclose  --+

- suggest: the model proposes edits (typo, clarity, structure, length), headlines and tags.
  Code keeps an edit only if its original text is in the piece word for word, it adds no
  number, it doesn't overlap another edit, and it is a small change.
- factcheck: the fact-check graph, run on the draft.
- disclose: plain pattern matching, no AI. Mentions of review keys, sponsorships or
  affiliate links prompt the writer to fill in the disclosure form.
- review: the graph stops here (a LangGraph interrupt) and its state is saved by the
  checkpointer, so the writer can answer later, even after the server restarts.
- apply: code applies only the accepted edits, from the end of the text to the start so
  earlier positions stay valid. The writer's text is never rewritten as a whole.

State holds plain dicts and strings, so any checkpointer can store it.
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, Field

from app.graphs import factcheck, prompts
from app.graphs.factcheck import Sources, find_span
from app.llm import BudgetExceeded, Model, ModelError

EDIT_EFFORT: str | None = None
MAX_EDITS = 12
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


class Edit(BaseModel):
    original: str = Field(description="Copied word for word from the piece.")
    replacement: str
    kind: Literal["typo", "clarity", "structure", "length"]
    why: str


class EditorReply(BaseModel):
    edits: list[Edit]
    headlines: list[str]
    tags: list[str]


class EditorState(TypedDict, total=False):
    piece: str
    appid: int
    game: str
    edits: list[dict]
    rejected: list[dict]
    headlines: list[str]
    tags: list[str]
    flags: list[dict]
    disclosures: list[dict]
    error: str | None
    decision: dict
    revised: str
    applied: list[str]


# --- Code checks on the model's edits --------------------------------------------------------


def screen_edits(piece: str, edits: list[Edit]) -> tuple[list[dict], list[dict]]:
    """Keep edits that are safe to offer; return (kept, rejected), each as dicts."""
    kept: list[dict] = []
    rejected: list[dict] = []
    taken: list[tuple[int, int]] = []
    for edit in edits[:MAX_EDITS]:
        start = find_span(piece, edit.original)
        end = start + len(edit.original) if start >= 0 else -1
        reason = None
        if start < 0 or piece[start:end].lower() != edit.original.lower():
            # find_span forgives spacing and quote style; applying needs the exact span.
            reason = "original text not found exactly in the piece"
        elif edit.original == edit.replacement:
            reason = "no change"
        elif set(NUMBER.findall(edit.replacement)) - set(NUMBER.findall(edit.original)):
            reason = "adds a number"
        elif len(edit.replacement) > 2 * len(edit.original) + 80:
            reason = "too large a change"
        elif any(start < e and s < end for s, e in taken):
            reason = "overlaps another edit"
        if reason:
            rejected.append({**edit.model_dump(), "reason": reason})
            continue
        taken.append((start, end))
        kept.append({**edit.model_dump(), "id": f"e{len(kept) + 1}", "start": start,
                     "original": piece[start:end]})
    kept.sort(key=lambda e: e["start"])
    return kept, rejected


def apply_edits(piece: str, edits: list[dict], accepted: set[str]) -> tuple[str, list[str]]:
    """Apply the accepted edits, last first, each only if its text is still in place."""
    out, applied = piece, []
    for edit in sorted(edits, key=lambda e: e["start"], reverse=True):
        start, original = edit["start"], edit["original"]
        if edit["id"] in accepted and out[start:start + len(original)] == original:
            out = out[:start] + edit["replacement"] + out[start + len(original):]
            applied.append(edit["id"])
    return out, sorted(applied, key=lambda i: int(i[1:]))


# --- Disclosure prompts: pattern matching, no AI ------------------------------------------------

DISCLOSURE_PATTERNS = {
    "review_key": (
        r"\b(review (key|code|copy)|press (key|copy|build)|(key|code|copy) (was )?"
        r"(provided|sent|given)|free (key|copy|code)|provided (a|with a|me a) (key|code|copy))",
        "Did you get the game free (a review key)? Say so in the disclosure form."),
    "sponsored": (
        r"\b(sponsor(ed|ship)?|paid (promotion|partnership)|in partnership with|#ad\b)",
        "Were you paid or sponsored for this piece? Say so in the disclosure form."),
    "affiliate": (
        r"(\baffiliate\b|\breferral link|\bcommission\b|[?&](tag|ref|aff|affiliate|aff_id)=)",
        "Does the piece contain affiliate links? Say so in the disclosure form."),
}


def disclosure_prompts(piece: str) -> list[dict]:
    out = []
    for topic, (pattern, question) in DISCLOSURE_PATTERNS.items():
        found = re.search(pattern, piece, re.IGNORECASE)
        if found:
            out.append({"topic": topic, "question": question, "found": found.group(0)})
    return out


# --- The graph ------------------------------------------------------------------------------------


def build_editor(model: Model, sources: Sources, checkpointer: Any):
    fact_graph = factcheck.build(model, sources)

    def suggest(state: EditorState) -> dict:
        try:
            reply = model.parse("edit", EditorReply, prompts.EDITOR_SYSTEM,
                                prompts.editor_user(state["game"], state["piece"]),
                                effort=EDIT_EFFORT, max_tokens=8000)
        except (ModelError, BudgetExceeded) as exc:
            return {"edits": [], "rejected": [], "headlines": [], "tags": [],
                    "error": str(exc)}
        kept, rejected = screen_edits(state["piece"], reply.edits)
        return {"edits": kept, "rejected": rejected, "headlines": reply.headlines[:3],
                "tags": [t.strip().lower() for t in reply.tags[:5] if t.strip()]}

    def check(state: EditorState) -> dict:
        try:
            out = fact_graph.invoke(
                {"piece": state["piece"], "appid": state["appid"], "game": state["game"],
                 "results": []},
                config={"max_concurrency": factcheck.MAX_CONCURRENCY})
        except (ModelError, BudgetExceeded) as exc:
            return {"flags": [{"error": str(exc)}]}
        notes = {n.start: n for n in out.get("notes", [])}
        return {"flags": [
            {"claim": r.claim, "start": r.start, "verdict": r.verdict,
             "note": notes[r.start].text if r.start in notes else None, "url": r.url}
            for r in sorted(out.get("results", []), key=lambda r: r.start)
            if r.verdict == "contradicted" and r.start in notes]}

    def disclose(state: EditorState) -> dict:
        return {"disclosures": disclosure_prompts(state["piece"])}

    def review(state: EditorState) -> dict:
        decision = interrupt({
            "edits": state.get("edits", []), "headlines": state.get("headlines", []),
            "tags": state.get("tags", []), "flags": state.get("flags", []),
            "disclosures": state.get("disclosures", []), "error": state.get("error"),
        })
        return {"decision": decision or {}}

    def apply(state: EditorState) -> dict:
        accepted = set((state.get("decision") or {}).get("accepted", []))
        revised, applied = apply_edits(state["piece"], state.get("edits", []), accepted)
        return {"revised": revised, "applied": applied}

    g = StateGraph(EditorState)
    for name, step in (("suggest", suggest), ("factcheck", check), ("disclose", disclose),
                       ("review", review), ("apply", apply)):
        g.add_node(name, step)
    for name in ("suggest", "factcheck", "disclose"):
        g.add_edge(START, name)
        g.add_edge(name, "review")
    g.add_edge("review", "apply")
    g.add_edge("apply", END)
    return g.compile(checkpointer=checkpointer)


def start(graph, piece: str, appid: int, game: str, session: str | None = None) -> dict:
    """Run until the pause; return the session id and what the writer must decide."""
    session = session or uuid.uuid4().hex
    out = graph.invoke({"piece": piece, "appid": appid, "game": game},
                       config={"configurable": {"thread_id": session},
                               "max_concurrency": factcheck.MAX_CONCURRENCY})
    paused = out.get("__interrupt__") or []
    return {"session": session, **(paused[0].value if paused else {})}


def finish(graph, session: str, accepted: list[str]) -> dict:
    """Resume a paused session with the writer's choices; return the revised text. A session
    that doesn't exist or isn't paused raises KeyError."""
    config = {"configurable": {"thread_id": session}}
    if "review" not in (graph.get_state(config).next or ()):
        raise KeyError(session)
    out = graph.invoke(Command(resume={"accepted": accepted}), config=config)
    return {"session": session, "revised": out["revised"], "applied": out["applied"]}


def main() -> int:
    from langgraph.checkpoint.memory import InMemorySaver

    graph = build_editor(model=None, sources=None, checkpointer=InMemorySaver())  # type: ignore[arg-type]
    print(graph.get_graph().draw_mermaid())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

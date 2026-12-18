"""The editor graph with a fake model: code checks on edits, the pause, and applying choices."""

from __future__ import annotations

from datetime import UTC, datetime

from langgraph.checkpoint.memory import InMemorySaver

from app.graphs import editor
from app.graphs.editor import Edit, EditorReply, apply_edits, disclosure_prompts, screen_edits
from app.graphs.factcheck import ExtractedClaim, Extraction, Judgement
from app.rag.search import Hit

PIECE = ("I got a review key from the publisher. Its realy fun and the the combat slaps. "
         "It costs $19.99 on Steam.")
STORE = Hit(id="1:store:store:0", kind="store", title="Game on the Steam store", heading=None,
            url="https://store.example/1", text="Price on Steam (US): $29.99",
            published=datetime(2026, 12, 18, tzinfo=UTC))
EDITS = [
    Edit(original="Its realy fun", replacement="It's really fun", kind="typo", why="spelling"),
    Edit(original="the the combat", replacement="the combat", kind="typo", why="doubled word"),
    Edit(original="the combat slaps", replacement="the combat is great", kind="clarity",
         why="overlaps the edit before and softens the slang"),
    Edit(original="It costs $19.99", replacement="It costs $29.99", kind="clarity",
         why="adds a number"),
    Edit(original="The story is short.", replacement="Short story.", kind="length",
         why="not in the piece"),
]


class FakeModel:
    def __init__(self):
        self.calls = []

    def parse(self, step, schema, system, user, effort=None, max_tokens=4000):
        self.calls.append(step)
        if step == "edit":
            return EditorReply(edits=EDITS, headlines=["A", "B", "C", "D"], tags=[" Review "])
        if step == "extract":
            return Extraction(claims=[ExtractedClaim(
                text="It costs $19.99 on Steam.", kind="store",
                standalone="Game costs $19.99 on Steam.")])
        return Judgement(verdict="contradicted", passage="P1",
                         quote="Price on Steam (US): $29.99", reason="")

    def search_web(self, *args, **kwargs):
        raise AssertionError("no news claims here")


class FakeSources:
    def game_name(self, appid):
        return "Game"

    def lookup(self, ids):
        return [STORE]

    def search(self, query, appid, kinds, k):
        return []


def test_only_safe_edits_are_offered():
    kept, rejected = screen_edits(PIECE, EDITS)
    assert [e["original"] for e in kept] == ["Its realy fun", "the the combat"]
    assert [e["id"] for e in kept] == ["e1", "e2"]
    assert {r["why"]: r["reason"] for r in rejected} == {
        "overlaps the edit before and softens the slang": "overlaps another edit",
        "adds a number": "adds a number",
        "not in the piece": "original text not found exactly in the piece",
    }


def test_the_graph_pauses_then_applies_only_accepted_edits():
    saver = InMemorySaver()
    graph = editor.build_editor(FakeModel(), FakeSources(), saver)
    paused = editor.start(graph, PIECE, 1, "Game", session="s1")
    assert [e["id"] for e in paused["edits"]] == ["e1", "e2"]
    assert paused["headlines"] == ["A", "B", "C"] and paused["tags"] == ["review"]
    assert [d["topic"] for d in paused["disclosures"]] == ["review_key"]
    assert paused["flags"][0]["note"] == (
        'Game on the Steam store (2026-12-18) says: "Price on Steam (US): $29.99"')

    # A new graph on the same saved state stands in for a server restart.
    restarted = editor.build_editor(FakeModel(), FakeSources(), saver)
    done = editor.finish(restarted, "s1", accepted=["e2"])
    assert done["applied"] == ["e2"]
    assert done["revised"] == PIECE.replace("the the combat", "the combat")


def test_an_unknown_or_finished_session_is_refused():
    graph = editor.build_editor(FakeModel(), FakeSources(), InMemorySaver())
    for session in ("nobody",):
        try:
            editor.finish(graph, session, accepted=[])
        except KeyError:
            continue
        raise AssertionError("an unknown session was resumed")
    editor.start(graph, PIECE, 1, "Game", session="s2")
    editor.finish(graph, "s2", accepted=[])
    try:
        editor.finish(graph, "s2", accepted=["e1"])  # already finished
    except KeyError:
        return
    raise AssertionError("a finished session was resumed twice")


def test_an_edit_whose_text_moved_is_skipped():
    kept, _ = screen_edits(PIECE, EDITS[:2])
    changed = PIECE.replace("Its realy fun", "Its really fun")
    revised, applied = apply_edits(changed, kept, {"e1", "e2"})
    assert applied == [] and revised == changed  # e2's position moved too: both skipped


def test_disclosure_prompts_need_no_ai():
    text = "Thanks to the sponsor! Buy it here: https://shop.example/item?tag=me-20"
    assert [p["topic"] for p in disclosure_prompts(text)] == ["sponsored", "affiliate"]
    assert disclosure_prompts("Bought it with my own money.") == []

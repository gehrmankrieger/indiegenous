"""The fact-check graph, with a fake model and fake sources: the code-side guarantees."""

from __future__ import annotations

import re
from datetime import UTC, datetime

from app.graphs import factcheck
from app.graphs.factcheck import (
    ExtractedClaim,
    Extraction,
    Judgement,
    Rewrite,
    check_piece,
    find_span,
    page_date,
    web_hits,
)
from app.llm import BudgetExceeded, ModelError, WebCitation, WebFindings
from app.rag.search import Hit

STORE = Hit(id="1:store:store:0", kind="store", title="Game on the Steam store",
            heading="Store facts", url="https://store.example/1",
            text="Game · Steam store facts (as of 2026-12-18)\nDeveloper: Studio\n"
                 "Price on Steam (US): $29.99\nPlatforms: windows",
            published=datetime(2026, 12, 18, tzinfo=UTC))
PATCH = Hit(id="1:patch:9:1", kind="patch", title="Update 1.2", heading="Fixes",
            url="https://news.example/9", text="Game · Update 1.2 · Fixes\n"
            "- Fixed a crash on the map screen.", published=datetime(2026, 12, 1, tzinfo=UTC))
WEB = WebFindings(text="", page_ages={"https://a.example/jobs": "March 3, 2026"}, citations=[
    WebCitation("https://a.example/jobs", "Studio jobs", "The studio is hiring for three roles.")])

PIECE = ("Game costs $19.99 on Steam. Update 1.2 fixed a crash on the map screen. "
         "Honestly it rules. The studio is hiring.")
CLAIMS = [
    ExtractedClaim(text="Game costs $19.99 on Steam.", kind="store",
                   standalone="Game costs $19.99 on Steam."),
    ExtractedClaim(text="Update 1.2 fixed a crash on the map screen.", kind="patch",
                   standalone="Game update 1.2 fixed a crash on the map screen."),
    ExtractedClaim(text="Honestly it rules.", kind="opinion", standalone="Game rules."),
    ExtractedClaim(text="The studio is hiring.", kind="news", standalone="Studio is hiring."),
    ExtractedClaim(text="Game has 500 levels.", kind="store", standalone="Game has 500 levels."),
]
PRICE, FIX, HIRING = (c.text for c in (CLAIMS[0], CLAIMS[1], CLAIMS[3]))
THIN = Judgement(verdict="not_enough_evidence", passage="", quote="", reason="Not found.")
GOOD = {
    PRICE: Judgement(verdict="contradicted", passage="P1", quote="Price on Steam (US): $29.99",
                     reason="The store lists $29.99."),
    FIX: Judgement(verdict="supported", passage="P1", quote="Fixed a crash on the map screen.",
                   reason="The notes list this fix."),
    HIRING: Judgement(verdict="supported", passage="P1",
                      quote="The studio is hiring for three roles.", reason="A job page."),
}


class FakeModel:
    """Judgements by claim text: one, or a list used in order across retries."""

    def __init__(self, judgements, fail=(), rewrites=()):
        self.judgements = {k: v if isinstance(v, list) else [v] for k, v in judgements.items()}
        self.fail, self.rewrites, self.calls = set(fail), list(rewrites), []

    def parse(self, step, schema, system, user, effort=None, max_tokens=4000):
        self.calls.append(step)
        if step == "extract":
            return Extraction(claims=CLAIMS)
        if step == "rewrite":
            return Rewrite(query=self.rewrites.pop(0))
        claim = re.search(r"<claim>(.*?)</claim>", user, re.S).group(1)
        if claim in self.fail:
            raise ModelError("judge: the model declined")
        queue = self.judgements[claim]
        return queue.pop(0) if len(queue) > 1 else queue[0]

    def search_web(self, step, system, user, max_uses=3, max_tokens=4000):
        self.calls.append(step)
        return WEB


class FakeSources:
    def __init__(self):
        self.looked_up, self.searched = [], []

    def game_name(self, appid):
        return "Game"

    def lookup(self, ids):
        self.looked_up.append(list(ids))
        return [h for h in (STORE,) if h.id in ids]

    def search(self, query, appid, kinds, k):
        self.searched.append((query, tuple(kinds)))
        return [PATCH]


def run(judgements, fail=(), rewrites=()):
    model, sources = FakeModel(judgements, fail, rewrites), FakeSources()
    return check_piece(PIECE, 1, model, sources), model, sources


def result_for(out, claim):
    return next(r for r in out["results"] if r.claim == claim)


def test_claims_are_routed_judged_and_noted():
    out, model, sources = run(GOOD)
    by_claim = {r.claim: r for r in out["results"]}
    assert set(by_claim) == {PRICE, FIX, HIRING}
    assert [by_claim[c].verdict for c in (PRICE, FIX, HIRING)] == [
        "contradicted", "supported", "supported"]
    # Store facts are looked up by id; patch claims are searched with the standalone text;
    # news goes to the web.
    assert sources.looked_up == [["1:store:store:0", "1:requirements:store:0"]]
    assert sources.searched == [("Game update 1.2 fixed a crash on the map screen.",
                                 ("patch", "announcement"))]
    assert model.calls.count("search") == 1 and model.calls.count("judge") == 3
    assert "rewrite" not in model.calls  # nothing was thin, so nothing was retried


def test_opinions_and_invented_claims_are_dropped():
    out, _, _ = run(GOOD)
    reasons = {d.text: d.reason for d in out["dropped"]}
    assert reasons["Honestly it rules."] == "opinion: never checked"
    assert reasons["Game has 500 levels."] == "not found word for word in the piece"


def test_notes_are_written_by_code_from_the_verified_quote():
    out, _, _ = run(GOOD)
    assert [n.text for n in out["notes"]] == [
        'Game on the Steam store (2026-12-18) says: "Price on Steam (US): $29.99"']
    assert out["notes"][0].start == 0


def test_an_invented_quote_is_discarded_and_never_becomes_a_note():
    invented = {**GOOD, PRICE: Judgement(
        verdict="contradicted", passage="P1", quote="Price on Steam (US): $9.99", reason="")}
    out, _, _ = run(invented)
    price = result_for(out, PRICE)
    assert (price.verdict, price.judged, price.citation_ok) == (
        "not_enough_evidence", "contradicted", False)
    assert out["notes"] == []


def test_a_quote_from_another_passage_number_is_discarded():
    wrong_label = {**GOOD, PRICE: Judgement(
        verdict="contradicted", passage="P3", quote="Price on Steam (US): $29.99", reason="")}
    out, _, _ = run(wrong_label)
    assert out["notes"] == []


def test_a_model_error_leaves_the_claim_unchecked():
    out, _, _ = run(GOOD, fail={PRICE})
    price = result_for(out, PRICE)
    assert price.verdict == "not_checked" and "declined" in price.error


def test_a_news_note_cites_the_web_page_and_its_date():
    contradicted = {**GOOD, HIRING: Judgement(
        verdict="contradicted", passage="P1", quote="hiring for three roles", reason="")}
    out, _, _ = run(contradicted)
    assert 'Studio jobs (2026-03-03) says: "hiring for three roles"' in [
        n.text for n in out["notes"]]


def test_thin_evidence_gets_a_new_search_at_most_twice():
    out, model, sources = run({**GOOD, FIX: [THIN, THIN, THIN]},
                              rewrites=["Fixed crash map screen", "map crash fix"])
    fix = result_for(out, FIX)
    assert fix.verdict == "not_enough_evidence"
    assert fix.queries == ["Game update 1.2 fixed a crash on the map screen.",
                           "Fixed crash map screen", "map crash fix"]
    assert [q for q, _ in sources.searched] == fix.queries
    assert model.calls.count("rewrite") == 2


def test_a_retry_can_find_the_evidence():
    out, _, sources = run({**GOOD, FIX: [THIN, GOOD[FIX]]}, rewrites=["Fixed crash map"])
    assert result_for(out, FIX).verdict == "supported"
    assert len(sources.searched) == 2


def test_store_claims_are_never_retried():
    out, model, sources = run({**GOOD, PRICE: THIN})
    assert result_for(out, PRICE).verdict == "not_enough_evidence"
    assert len(sources.looked_up) == 1 and "rewrite" not in model.calls


def test_a_repeated_query_ends_the_retries():
    out, model, _ = run({**GOOD, FIX: [THIN, THIN]},
                        rewrites=["game update 1.2 fixed a crash on the map screen."])
    assert len(result_for(out, FIX).queries) == 1 and model.calls.count("rewrite") == 1


def test_web_excerpts_are_grouped_by_page():
    found = WebFindings(text="", page_ages={"https://b.example": "2 days ago"}, citations=[
        WebCitation("https://b.example", "B", "First line."),
        WebCitation("https://b.example", "B", "Second line."),
        WebCitation("https://c.example", "C", "Other page.")])
    hits = web_hits(found)
    assert [h.url for h in hits] == ["https://b.example", "https://c.example"]
    assert hits[0].text == "First line.\n[...]\nSecond line." and hits[0].published is None


def test_page_dates_are_read_only_when_they_are_calendar_dates():
    assert page_date("March 3, 2026") == datetime(2026, 3, 3, tzinfo=UTC)
    assert page_date("2026-03-03") == datetime(2026, 3, 3, tzinfo=UTC)
    assert page_date("3 days ago") is None and page_date(None) is None


def test_find_span_forgives_only_case_spacing_and_quote_style():
    text = "Larian’s notes say:  Fixed several crashes."
    assert find_span(text, "Larian's notes say: fixed several crashes.") == 0
    assert find_span(text, "notes say") == 9
    assert find_span(text, "Fixed every crash") == -1
    assert find_span(text, "") == -1


class SpentModel(FakeModel):
    """The budget runs out after ``allowed`` calls."""

    def __init__(self, allowed):
        super().__init__(GOOD)
        self.allowed = allowed

    def _spend(self):
        if self.allowed == 0:
            raise BudgetExceeded("budget of $0.15 spent")
        self.allowed -= 1

    def parse(self, step, *args, **kwargs):
        self._spend()
        return super().parse(step, *args, **kwargs)

    def search_web(self, step, *args, **kwargs):
        self._spend()
        return super().search_web(step, *args, **kwargs)


def test_a_spent_budget_keeps_the_finished_claims(monkeypatch):
    monkeypatch.setattr(factcheck, "MAX_CONCURRENCY", 1)  # a fixed order, to count calls
    for allowed in (1, 2, 3, 4):  # extract, then 0 to 3 more calls
        out = check_piece(PIECE, 1, SpentModel(allowed), FakeSources())
        assert len(out["results"]) == 3
        assert "budget" in result_for(out, HIRING).error  # news waits until last
        done = [r for r in out["results"] if r.verdict != "not_checked"]
        assert len(done) == min(allowed - 1, 2)
        assert len(out["notes"]) == sum(r.verdict == "contradicted" for r in done)

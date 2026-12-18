"""Pairing labelled claims with extracted ones: if this is wrong, every score is wrong."""

from __future__ import annotations

from app.graphs.factcheck import Dropped, Result
from evals.cases import Case, Claim
from evals.run_evals import match, outcome, overlap

CASE = Case(id="c", appid=1, text="", claims=[
    Claim(text="Its usual price is $24.99, and during the sale it's even cheaper.",
          label="false", kind="store", evidence=["1:store:store:0"], why="x"),
    Claim(text="The combat is the best in the genre.", label="opinion", kind="opinion"),
    Claim(text="It runs on Windows and Linux.", label="false", kind="store",
          evidence=["1:store:store:0"], why="x"),
])


def result(text, verdict="contradicted"):
    return Result(claim=text, kind="store", start=0, standalone=text, verdict=verdict)


def test_a_shorter_extracted_span_still_matches_its_sentence():
    assert overlap("Its usual price is $24.99, and during the sale it's even cheaper.",
                   "Its usual price is $24.99") == 1.0
    assert overlap("It runs on Windows and Linux.", "The combat is the best") < 0.6


def test_each_label_gets_its_own_extracted_claim_or_none():
    out = {"results": [result("Its usual price is $24.99"),
                       result("It runs on Windows and Linux.", "supported")],
           "dropped": [Dropped(text="The combat is the best in the genre.", kind="opinion",
                               reason="opinion: never checked")]}
    outcomes = [outcome(c, found) for c, found in match(CASE, out)]
    assert outcomes == ["contradicted", "dropped (opinion: never checked)", "supported"]


def test_a_claim_nobody_extracted_is_reported_as_such():
    outcomes = [outcome(c, found) for c, found in match(CASE, {"results": [], "dropped": []})]
    assert outcomes == ["not extracted"] * 3

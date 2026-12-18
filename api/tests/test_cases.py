"""The labelled test set is checked like code: a wrong label quietly corrupts every score."""

from __future__ import annotations

import json

import pytest

from app.rag.chunk import PASSAGES_FILE
from evals.cases import KINDS, LABELS, load_cases

CASES = load_cases()


def test_ids_are_unique_and_labels_known():
    assert len({c.id for c in CASES}) == len(CASES)
    for case in CASES:
        for claim in case.claims:
            assert claim.label in LABELS, claim.text
            assert claim.kind in KINDS, claim.text


def test_every_claim_appears_word_for_word_in_its_draft():
    for case in CASES:
        for claim in case.claims:
            assert claim.text in case.text, f"{case.id}: {claim.text}"


def test_true_and_false_claims_name_their_evidence():
    for case in CASES:
        for claim in case.claims:
            if claim.label in ("true", "false"):
                assert claim.evidence, f"{case.id}: {claim.text}"
                assert all(e.startswith(f"{case.appid}:") for e in claim.evidence)
            if claim.label == "false":
                assert claim.why, f"{case.id}: say what was changed"


@pytest.mark.skipif(not PASSAGES_FILE.exists(), reason="passages not built on this machine")
def test_evidence_ids_exist_in_the_passages():
    ids = {json.loads(line)["id"] for line in PASSAGES_FILE.read_text("utf-8").splitlines()}
    missing = [e for case in CASES for claim in case.claims for e in claim.evidence
               if e not in ids]
    assert missing == []

"""Reciprocal Rank Fusion, checked by hand (no database)."""

from __future__ import annotations

import pytest

from app.rag.search import K, rrf, versions_in


def test_a_passage_both_searches_find_beats_one_only_one_finds():
    fused = rrf({"keyword": ["a", "b", "c"], "vector": ["b", "d", "a"]})
    order = [pid for pid, _, _ in fused]
    # b: 1/(60+2) + 1/(60+1); a: 1/(60+1) + 1/(60+3); c and d appear once each.
    assert order[:2] == ["b", "a"]
    assert set(order[2:]) == {"c", "d"}


def test_scores_and_ranks_are_kept():
    fused = dict((pid, (score, ranks)) for pid, score, ranks in
                 rrf({"keyword": ["x"], "vector": ["y", "x"]}))
    assert fused["x"][0] == pytest.approx(1 / (K + 1) + 1 / (K + 2))
    assert fused["x"][1] == {"keyword": 1, "vector": 2}
    assert fused["y"][1] == {"vector": 1}


def test_one_list_keeps_its_order():
    assert [pid for pid, _, _ in rrf({"vector": ["p", "q", "r"]})] == ["p", "q", "r"]


def test_versions_are_read_from_a_question():
    assert versions_in("Patch 8.0.1 also fixed a crash") == ["8.0.1"]
    assert versions_in("Capcom's December update, Ver. 1.043, landed") == ["1.043"]
    assert versions_in("Balatro 1.0.1f fixed it, unlike 1.0.1f-beta") == ["1.0.1f"]
    assert versions_in("It needs about 2.0GB of space") == []


def test_numbered_releases_are_versions_too():
    assert versions_in("Hotfix #36 arrived in January 2026") == ["hotfix 36"]
    assert versions_in("the hot-fix 4 and Patch 8") == ["hotfix 4", "patch 8"]
    assert versions_in("Update 012 is out") == ["update 12"]
    # A dotted version is not also read as a numbered one, and years are not versions.
    assert versions_in("Patch 8.0.1 is live") == ["8.0.1"]
    assert versions_in("The Update 2026 roadmap") == []

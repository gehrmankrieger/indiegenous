"""The Steam fetcher, tested against a fake Steam (no network)."""

from __future__ import annotations

import json

import httpx

from app.ingest.games import same_name
from app.ingest.steam import (
    REVIEWS_URL,
    SteamClient,
    cached,
    classify,
    fetch_review_summary,
    fetch_reviews,
    fetch_store,
    fetched_at,
)


def fake_steam(handler) -> SteamClient:
    return SteamClient(delay=0, transport=httpx.MockTransport(handler))


def test_classify_patch_notes():
    assert classify({"title": "Devoid of Liberty: 7.2.3", "tags": ["patchnotes"]}) == "patch"
    # Big patch posts often lack the tag: the version number decides.
    assert classify({"title": "Wings of Annihilation: 8.0.0", "tags": None}) == "patch"
    assert classify({"title": "Hotfix for crashes on launch", "tags": []}) == "patch"
    assert classify({"title": "Developer Blog: December 2026", "tags": None}) == "announcement"
    assert classify({"title": "New Hades II Merchandise!", "tags": []}) == "announcement"


def test_names_compare_loosely():
    assert same_name("HELLDIVERS™ 2", "Helldivers 2")
    assert same_name("Baldur's Gate 3", "Baldurs Gate 3")
    assert not same_name("Hades", "Hades II")


def test_store_details_unknown_app_is_an_error():
    client = fake_steam(lambda request: httpx.Response(200, json={"1": {"success": False}}))
    try:
        fetch_store(client, 1)
    except Exception as exc:  # SteamError
        assert "no store details" in str(exc)
    else:
        raise AssertionError("expected an error")


def test_reviews_page_through_both_sorts_without_duplicates():
    pages = {
        # newest first: two pages, then an empty one
        (1, "*"): {"reviews": [{"recommendationid": "a"}, {"recommendationid": "b"}],
                   "cursor": "c1",
                   "query_summary": {"num_reviews": 2, "total_reviews": 10,
                                     "review_score_desc": "Mostly Positive"}},
        (1, "c1"): {"reviews": [{"recommendationid": "c"}], "cursor": "c2",
                    "query_summary": {"num_reviews": 1}},
        (1, "c2"): {"reviews": [], "cursor": "c2", "query_summary": {"num_reviews": 0}},
        # most helpful: one page that repeats review "a"
        (0, "*"): {"reviews": [{"recommendationid": "a"}, {"recommendationid": "d"}],
                   "cursor": "h1", "query_summary": {"num_reviews": 2, "total_reviews": 10}},
        (0, "h1"): {"reviews": [], "cursor": "h1", "query_summary": {"num_reviews": 0}},
    }
    asked = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url).startswith(REVIEWS_URL)
        query = json.loads(request.url.params["input_json"])
        asked.append(query)
        return httpx.Response(200, json={"response": pages[(query["filter"], query["cursor"])]})

    result = fetch_reviews(fake_steam(handler), 42, recent=10, helpful=10)

    ids = [r["recommendationid"] for r in result["reviews"]]
    assert ids == ["a", "b", "c", "d"]  # "a" kept once, from the first sort that found it
    assert result["reviews"][0]["found_by"] == "recent"
    assert result["summary"]["review_score_desc"] == "Mostly Positive"
    assert all(q["languages"] == ["english"] and q["appid"] == 42 for q in asked)
    assert [q for q in asked if q["filter"] == 0][0]["day_range"] == 0  # all time


def test_reviews_stop_at_the_limit():
    def handler(request: httpx.Request) -> httpx.Response:
        query = json.loads(request.url.params["input_json"])
        batch = [{"recommendationid": f"{query['filter']}-{query['cursor']}-{i}"}
                 for i in range(query["num_per_page"])]
        return httpx.Response(200, json={"response": {
            "reviews": batch, "cursor": query["cursor"] + "x", "query_summary": {}}})

    result = fetch_reviews(fake_steam(handler), 7, recent=150, helpful=0)
    assert len(result["reviews"]) == 150  # 100, then 50: never more than asked


def test_cache_is_read_instead_of_fetching(tmp_path):
    path = tmp_path / "x.json"
    calls = []

    def fetch():
        calls.append(1)
        return {"v": 1}

    assert cached(path, fetch, refresh=False) == {"v": 1}
    assert cached(path, fetch, refresh=False) == {"v": 1}
    assert len(calls) == 1  # the second read came from disk
    cached(path, fetch, refresh=True)
    assert len(calls) == 2


def test_fetch_time_is_logged_and_old_files_fall_back_to_their_date(tmp_path):
    cached(tmp_path / "new.json", lambda: {"v": 1}, refresh=False)
    log = json.loads((tmp_path / "fetched.json").read_text(encoding="utf-8"))
    assert fetched_at(tmp_path / "new.json") == log["new.json"]

    old = tmp_path / "old.json"  # saved before the log existed
    old.write_text("{}", encoding="utf-8")
    assert fetched_at(old) == int(old.stat().st_mtime)


def test_review_summary_asks_for_every_language():
    asked = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(json.loads(request.url.params["input_json"]))
        return httpx.Response(200, json={"response": {"reviews": [], "query_summary": {
            "total_reviews": 126733, "total_positive": 121330}}})

    summary = fetch_review_summary(fake_steam(handler), 1145350)
    assert summary["total_reviews"] == 126733
    assert asked[0]["languages"] == ["all"]

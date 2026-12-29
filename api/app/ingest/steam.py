"""Steam's public data for a game: store details, official announcements (patch notes among
them) and player reviews.

Every response is cached on disk under data/raw/<appid>/, so a re-run reads the cache
instead of asking Steam again (pass --refresh to fetch anew). Requests are spaced out and
back off when Steam says "too many requests" (HTTP 429).

Run: uv run python -m app.ingest.steam [--refresh] [--only <appid>]
"""

from __future__ import annotations

import argparse
import json
import re
import time
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any

import httpx

from app.config import RAW_DIR
from app.ingest.games import GAMES, same_name

STORE_URL = "https://store.steampowered.com/api/appdetails"
NEWS_URL = "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/"
# Replaces store.steampowered.com/appreviews/<appid>?json=1, which Valve retired in October
# 2026 (it now redirects to the store's home page). A "Service" API: every filter goes
# inside one input_json parameter, and the options are numbers (Valve's docs, read
# 2026-12-18).
REVIEWS_URL = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/"
# The store's review chart: recommendations up and down per month over the game's life, in
# every language. Public, no key.
HISTOGRAM_URL = "https://store.steampowered.com/appreviewhistogram/{appid}"

FILTER_HELPFUL = 0  # most helpful first
FILTER_RECENT = 1  # newest first
REVIEW_TYPE_ALL = 0  # positive and negative; page 1 then carries the score summary
PURCHASE_ALL = 1  # bought on Steam or elsewhere

# An announcement is a patch note when Steam tags it so, or when its title carries a
# version number or a patch word. Big patch posts often lack the tag (seen on Helldivers 2).
# A version may end in one lowercase letter, as Balatro's do ("1.0.1f").
VERSION = re.compile(r"\b\d+\.\d+(?:\.\d+)*[a-z]?\b")
PATCH_WORDS = re.compile(r"\b(patch|hotfix|update notes|changelog|bug ?fix(es)?)\b", re.I)
# Some games number their releases instead: "Hotfix #36", "Patch 8", "Update 12". Up to
# three digits, so a year ("Update 2026") is not read as one.
NUMBERED = re.compile(r"\b(hot[- ]?fix|patch|update)\s*#?\s*(\d{1,3})\b(?![.\d])", re.I)


def versions_of(text: str) -> list[str]:
    """Versions a title or question names, in order: dotted ones ("8.0.1") as written,
    numbered releases as "hotfix 36", "patch 8" or "update 12"."""
    found = VERSION.findall(text)
    for word, number in NUMBERED.findall(text):
        found.append(f"{re.sub(r'[- ]', '', word.lower())} {int(number)}")
    return list(dict.fromkeys(found))


class SteamError(Exception):
    """Steam answered, but not with what we asked for."""


class SteamClient:
    """One HTTP connection to Steam, with a pause between requests and backoff on 429."""

    def __init__(self, delay: float = 1.0, transport: httpx.BaseTransport | None = None):
        self.delay = delay
        self._last = 0.0
        # The library's own generic user agent: no project names in outside requests.
        self.http = httpx.Client(timeout=30, transport=transport)

    def get_json(self, url: str, params: dict[str, Any]) -> Any:
        for attempt in range(4):
            wait = self.delay - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            response = self.http.get(url, params=params)
            self._last = time.monotonic()
            if response.status_code == 429 and attempt < 3:
                time.sleep(10 * (attempt + 1))  # 10 s, 20 s, 30 s
                continue
            response.raise_for_status()
            return response.json()
        raise SteamError(f"still rate-limited after retries: {url}")


def classify(item: dict[str, Any]) -> str:
    """'patch' or 'announcement'."""
    tags = item.get("tags") or []
    title = item.get("title") or ""
    if "patchnotes" in tags or VERSION.search(title) or PATCH_WORDS.search(title):
        return "patch"
    return "announcement"


def fetch_store(client: SteamClient, appid: int) -> dict[str, Any]:
    body = client.get_json(STORE_URL, {"appids": appid, "l": "english", "cc": "us"})
    entry = body.get(str(appid)) or {}
    if not entry.get("success"):
        raise SteamError(f"no store details for app {appid}")
    return entry["data"]


def fetch_news(client: SteamClient, appid: int, count: int = 100) -> list[dict[str, Any]]:
    """The game's official announcements, newest first, full text, each marked by kind."""
    body = client.get_json(
        NEWS_URL,
        {"appid": appid, "count": count, "maxlength": 0, "feeds": "steam_community_announcements"},
    )
    items = body["appnews"]["newsitems"]
    for item in items:
        item["kind"] = classify(item)
    return items


def fetch_reviews(
    client: SteamClient, appid: int, *, recent: int = 300, helpful: int = 200
) -> dict[str, Any]:
    """English reviews: the newest (what players say now) and the most helpful of all time
    (the most substantive), without duplicates, plus Steam's score summary."""
    summary: dict[str, Any] | None = None
    found: dict[str, dict[str, Any]] = {}
    for sort, limit, label in (
        (FILTER_RECENT, recent, "recent"),
        (FILTER_HELPFUL, helpful, "helpful"),
    ):
        cursor, taken = "*", 0
        while taken < limit:
            query: dict[str, Any] = {
                "appid": appid,
                "filter": sort,
                "languages": ["english"],
                "num_per_page": min(100, limit - taken),
                "cursor": cursor,
                "review_type": REVIEW_TYPE_ALL,
                "purchase_type": PURCHASE_ALL,
            }
            if sort == FILTER_HELPFUL:
                query["day_range"] = 0  # all time, not just the last 30 days
            body = client.get_json(REVIEWS_URL, {"input_json": json.dumps(query)})["response"]
            if summary is None and "total_reviews" in body.get("query_summary", {}):
                summary = body["query_summary"]
            page = body.get("reviews") or []
            if not page:
                break
            for review in page:
                found.setdefault(review["recommendationid"], {**review, "found_by": label})
            taken += len(page)
            next_cursor = body.get("cursor")
            if not next_cursor or next_cursor == cursor:
                break
            cursor = next_cursor
    return {"summary": summary, "reviews": list(found.values())}


def fetch_review_summary(client: SteamClient, appid: int) -> dict[str, Any]:
    """Steam's score over reviews in every language. fetch_reviews asks for English reviews,
    so its summary counts English ones only (Hades II: 71,639 of 126,733)."""
    query = {
        "appid": appid,
        "filter": FILTER_RECENT,
        "languages": ["all"],
        "num_per_page": 1,
        "cursor": "*",
        "review_type": REVIEW_TYPE_ALL,
        "purchase_type": PURCHASE_ALL,
    }
    body = client.get_json(REVIEWS_URL, {"input_json": json.dumps(query)})["response"]
    summary = body.get("query_summary") or {}
    if "total_reviews" not in summary:
        raise SteamError(f"no review summary for app {appid}")
    return summary


def fetch_histogram(client: SteamClient, appid: int) -> list[dict[str, Any]]:
    """Recommendations up and down per month, oldest first: [{month, up, down}, ...].
    For some games Steam counts by week instead; each week is added to the month it starts
    in."""
    body = client.get_json(HISTOGRAM_URL.format(appid=appid),
                           {"l": "english", "review_score_preference": 0})
    results = body.get("results") or {}
    if not body.get("success") or results.get("rollup_type") not in ("month", "week"):
        raise SteamError(f"no review chart for app {appid}")
    months: dict[str, dict[str, Any]] = {}
    for r in results.get("rollups") or []:
        month = datetime.fromtimestamp(r["date"], UTC).strftime("%Y-%m")
        row = months.setdefault(month, {"month": month, "up": 0, "down": 0})
        row["up"] += r["recommendations_up"]
        row["down"] += r["recommendations_down"]
    return sorted(months.values(), key=lambda r: r["month"])


FETCHED_FILE = "fetched.json"  # per game folder: file name -> when it was downloaded


def cached(path: Path, fetch: Callable[[], Any], refresh: bool) -> Any:
    """Read ``path`` if it exists (and ``refresh`` is off); otherwise fetch, save, and note
    when it was fetched, so passages can say "as of" a date."""
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    data = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    log = path.parent / FETCHED_FILE
    times = json.loads(log.read_text(encoding="utf-8")) if log.exists() else {}
    times[path.name] = int(time.time())
    log.write_text(json.dumps(times, indent=1), encoding="utf-8")
    return data


def fetched_at(path: Path) -> int:
    """When ``path`` was downloaded (unix seconds): from the folder's log, or for files saved
    before the log existed, the file's own modification time."""
    log = path.parent / FETCHED_FILE
    if log.exists():
        times = json.loads(log.read_text(encoding="utf-8"))
        if path.name in times:
            return int(times[path.name])
    return int(path.stat().st_mtime)


def day(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, UTC).strftime("%Y-%m-%d")


def fetch_game(client: SteamClient, appid: int, folder: Path, refresh: bool = False) -> tuple:
    """Everything about one game, saved in ``folder``: (store, news, reviews, summary)."""
    def get(name: str, fetch: Callable[[SteamClient, int], Any]) -> Any:
        return cached(folder / name, partial(fetch, client, appid), refresh)

    found = (get("store.json", fetch_store), get("news.json", fetch_news),
             get("reviews.json", fetch_reviews),
             get("review_summary_all.json", fetch_review_summary))
    get("review_histogram.json", fetch_histogram)
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch Steam data into data/raw/.")
    parser.add_argument("--refresh", action="store_true", help="ignore the cache, fetch again")
    parser.add_argument("--only", type=int, action="append", help="just this app id")
    args = parser.parse_args(argv)

    client = SteamClient()
    appids = args.only or list(GAMES)
    print(f"{'appid':>8}  {'name on Steam':30} {'match':5} {'patch':>5} {'other':>5} "
          f"{'reviews':>7}  Steam's score (all languages)")
    failures = 0
    for appid in appids:
        folder = RAW_DIR / str(appid)
        try:
            store, news, reviews, summary = fetch_game(client, appid, folder, args.refresh)
        except (httpx.HTTPError, SteamError) as exc:
            failures += 1
            print(f"{appid:>8}  FAILED: {exc}")
            continue
        expected = GAMES.get(appid)
        match = "yes" if expected is None or same_name(store["name"], expected) else "NO"
        patches = sum(1 for item in news if item["kind"] == "patch")
        score = f"{summary.get('review_score_desc', '?')} ({summary.get('total_reviews', '?')})"
        print(f"{appid:>8}  {store['name'][:30]:30} {match:5} {patches:>5} "
              f"{len(news) - patches:>5} {len(reviews['reviews']):>7}  {score}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

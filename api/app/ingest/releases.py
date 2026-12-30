"""New and upcoming games, from the Steam store's own search: the best sellers released in
the past 12 months, and the most wishlisted games due in the next 3.

Only games with an exact release date count: "Q1 2027" or "Coming soon" could be any day.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timedelta

from app.ingest.steam import SteamClient, SteamError

SEARCH_URL = "https://store.steampowered.com/search/results/"
BEST_SELLERS, MOST_WISHLISTED = "topsellers", "popularwishlist"
GAMES_ONLY = 998  # Steam's category number: no DLC, soundtracks or software
PAGE, MAX_PAGES = 100, 5
PER_LIST = 10
MONTHS_BACK, MONTHS_AHEAD = 12, 3

ROW = re.compile(r"<a [^>]*search_result_row.*?</a>", re.S)
APPID = re.compile(r'data-ds-appid="(\d+)"')  # a bundle has several ids, so it doesn't match
RELEASED = re.compile(r'search_released[^>]*>\s*([^<]*?)\s*<')
CONTENT = re.compile(r'data-ds-descids="\[([\d,]*)\]"')
ADULT = {"3", "4"}  # Steam's "adult only sexual content" and "frequent nudity"


def steam_day(text: str | None) -> date | None:
    """Steam's "Jul 9, 2026" as a date; None for "Coming soon", "Q1 2027" and the like."""
    try:
        return datetime.strptime((text or "").strip(), "%b %d, %Y").date()
    except ValueError:
        return None


def add_months(day: date, months: int) -> date:
    """The same day some months away, or that month's last day (Nov 30 + 3 is Feb 28)."""
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def section(released: date | None, today: date) -> str | None:
    """'new', 'upcoming', or None for a date outside both windows."""
    if released is None:
        return None
    if add_months(today, -MONTHS_BACK) <= released <= today:
        return "new"
    return "upcoming" if today < released <= add_months(today, MONTHS_AHEAD) else None


def parse_results(html: str) -> list[tuple[int, date | None]]:
    """(app id, release date) of each search result, in Steam's order, adult games left out."""
    out = []
    for row in ROW.findall(html):
        appid, released, content = (p.search(row) for p in (APPID, RELEASED, CONTENT))
        if appid and not (content and ADULT & set(content[1].split(","))):
            out.append((int(appid[1]), steam_day(released[1]) if released else None))
    return out


def ranked(client: SteamClient, ranking: str, wanted: str, today: date) -> list[int]:
    """The first PER_LIST games of a Steam ranking whose release date is in the window."""
    found: list[int] = []
    for page in range(MAX_PAGES):
        body = client.get_json(SEARCH_URL, {
            "query": "", "start": page * PAGE, "count": PAGE, "infinite": 1, "cc": "us",
            "l": "english", "category1": GAMES_ONLY, "filter": ranking})
        results = parse_results(body.get("results_html") or "")
        if not results:
            break
        found += [a for a, day in results if section(day, today) == wanted and a not in found]
        if len(found) >= PER_LIST:
            break
    if not found:
        # Steam always has some: nothing at all means its page changed.
        raise SteamError(f"no {wanted} games in Steam's search")
    return found[:PER_LIST]


def pick_due(last: date | None, today: date) -> bool:
    """Whether to pick the games again: once a week, on Monday, or at the first refresh after
    it if Monday's failed."""
    return last is None or last < today - timedelta(days=today.weekday())


def new_and_upcoming(client: SteamClient, today: date) -> list[int]:
    return (ranked(client, BEST_SELLERS, "new", today)
            + ranked(client, MOST_WISHLISTED, "upcoming", today))

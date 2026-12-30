"""Which games count as new or upcoming."""

from datetime import date

import pytest

from app.ingest.releases import (
    MOST_WISHLISTED,
    add_months,
    parse_results,
    pick_due,
    ranked,
    section,
)
from app.ingest.steam import SteamError

TODAY = date(2026, 12, 30)


def result(appid, released, content=""):
    marks = f' data-ds-descids="[{content}]"' if content else ""
    return (f'<a href="x" data-ds-appid="{appid}"{marks} class="search_result_row ds">'
            f'<div class="search_released responsive_secondrow">\n  {released}\n </div></a>')


class Steam:
    def __init__(self, *pages):
        self.pages, self.asked = pages, 0

    def get_json(self, url, params):
        self.asked += 1
        n = params["start"] // params["count"]
        return {"results_html": self.pages[n] if n < len(self.pages) else ""}


def test_the_windows_are_twelve_months_back_and_three_ahead():
    assert section(date(2025, 12, 30), TODAY) == "new"
    assert section(date(2025, 12, 29), TODAY) is None
    assert section(TODAY, TODAY) == "new"  # out today
    assert section(date(2026, 12, 31), TODAY) == "upcoming"
    assert section(date(2027, 3, 30), TODAY) == "upcoming"
    assert section(date(2027, 3, 31), TODAY) is None
    assert section(None, TODAY) is None
    assert add_months(date(2026, 11, 30), 3) == date(2027, 2, 28)


def test_results_skip_bundles_and_adult_games():
    html = "".join([result(1, "Jan 14, 2027"), result("2,3", "Jan 14, 2027"),
                    result(4, "Jan 14, 2027", "1,3,5"), result(5, "Q1 2027", "2,5")])
    assert parse_results(html) == [(1, date(2027, 1, 14)), (5, None)]


def test_a_list_keeps_steams_order_and_reads_on_until_it_is_full():
    first = "".join(result(n, "Jan 14, 2027" if n % 2 else "Coming soon") for n in range(12))
    second = "".join(result(n, "Feb 4, 2027") for n in range(20, 30))
    steam = Steam(first, second, first)
    assert ranked(steam, MOST_WISHLISTED, "upcoming", TODAY) == [
        1, 3, 5, 7, 9, 11, 20, 21, 22, 23]
    assert steam.asked == 2


def test_no_games_at_all_is_an_error_not_an_empty_list():
    with pytest.raises(SteamError):
        ranked(Steam("<p>changed</p>"), MOST_WISHLISTED, "upcoming", TODAY)


def test_games_are_picked_on_mondays_or_after_a_missed_one():
    monday, sunday, wednesday = date(2027, 1, 4), date(2027, 1, 3), date(2027, 1, 6)
    assert pick_due(None, wednesday)  # never picked
    assert not pick_due(date(2026, 12, 30), sunday)
    assert pick_due(date(2026, 12, 30), monday)
    assert not pick_due(monday, monday)
    assert not pick_due(monday, wednesday)
    assert pick_due(date(2026, 12, 30), wednesday)  # Monday's refresh failed

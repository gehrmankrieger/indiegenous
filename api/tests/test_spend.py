import datetime as dt
from decimal import Decimal

from app.spend import format_report


def test_the_report_says_when_nothing_was_spent():
    text = format_report({"by_day": [], "by_step": [], "per_run": []}, 7, 1.0)
    assert "No model calls in this period." in text
    assert "daily budget $1.00" in text


def test_the_report_lists_days_steps_and_pieces():
    rows = {
        "by_day": [(dt.date(2026, 12, 18), 9, Decimal(20000), Decimal(7000), Decimal("0.0055"))],
        "by_step": [("factcheck", "judge", "claude-haiku-5-5", 8, 16000, 6000, Decimal("0.0040")),
                    ("factcheck", "extract", "claude-haiku-5-5", 1, 4000, 1000, Decimal("0.0015"))],
        "per_run": [("factcheck", 1, Decimal("0.0055"), Decimal("0.0055"))],
    }
    text = format_report(rows, 7, 1.0)
    assert "2026-12-18" in text and "20,000" in text
    assert "judge" in text and "0.00050" in text  # 0.004 over 8 calls
    assert "per piece" in text

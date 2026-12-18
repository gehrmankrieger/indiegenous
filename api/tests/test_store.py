"""Reading store facts back out of a store passage for the game page."""

from app.store import facts


def test_store_fact_lines_become_a_dict():
    text = ("Game · Steam store facts (as of 2026-12-18)\nDeveloper: Studio\n"
            "Price on Steam (US): $29.99 on sale, 25% off the usual price of $39.99\n"
            "About: A game: with colons.")
    assert facts(text) == {
        "Developer": "Studio",
        "Price on Steam (US)": "$29.99 on sale, 25% off the usual price of $39.99",
        "About": "A game: with colons.",
    }

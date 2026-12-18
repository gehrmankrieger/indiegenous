"""Chunking: cleaning Steam's markup, cutting at headings, packing without splitting bullets."""

from __future__ import annotations

from app.rag.chunk import (
    MAX_WORDS,
    clean_markup,
    news_passages,
    pack,
    review_passages,
    sections,
    words,
)

# Shaped like a real Helldivers 2 patch note (BBCode, bold lines as subheadings).
BBCODE = (
    "[p][b]Release Captain Morris[/b] here to report.[/p]"
    '[p][img src="{STEAM_CLAN_IMAGE}/1/x.jpg"][/img][/p]'
    "[h2]🔧 [b]Fixes[/b][/h2][p][b]Crash Fixes[/b][/p]"
    "[list][*][p]Fixed a crash when switching tabs in the Control Center.[/p][/*][/list]"
    "[p][b]Missions[/b][/p][list][*][p]Fixed an invisible hazard near the cannon.[/p][/*]"
    "[*][p]See [url=https://example.com]the known issues[/url].[/p][/*][/list]"
)
# Shaped like Stardew Valley's (Markdown).
MARKDOWN = "The 1.6.15 patch is now available.\n\n## Balance changes\n- Fish ponds produce roe."


def test_bbcode_becomes_headings_and_bullets():
    clean = clean_markup(BBCODE)
    assert "[" not in clean and "STEAM_CLAN_IMAGE" not in clean
    assert "## 🔧 Fixes" in clean
    assert "## Crash Fixes" in clean
    assert "- Fixed a crash when switching tabs in the Control Center." in clean
    assert "the known issues" in clean and "example.com" not in clean


def test_markdown_is_kept():
    clean = clean_markup(MARKDOWN)
    assert "## Balance changes" in clean
    assert "- Fish ponds produce roe." in clean


def test_sections_nest_a_heading_directly_under_a_heading():
    cut = sections(clean_markup(BBCODE))
    headings = [h for h, _ in cut]
    assert headings == [None, "🔧 Fixes > Crash Fixes", "Missions"]
    assert cut[2][1][0] == "- Fixed an invisible hazard near the cannon."


def test_pack_keeps_bullets_whole_and_near_the_target():
    bullets = [f"- Fixed bug number {i} " + "word " * 20 for i in range(30)]
    packed = pack(bullets, target=100)
    assert len(packed) > 1
    for passage in packed:
        assert all(line.startswith("- Fixed bug number") for line in passage.splitlines())
        assert words(passage) <= 100 or len(passage.splitlines()) == 1


def test_one_huge_block_is_split_at_sentences():
    block = " ".join(f"Sentence {i} has a few words in it." for i in range(120))
    packed = pack([block])
    assert len(packed) > 1
    assert all(words(p) <= MAX_WORDS for p in packed)


def test_inline_dot_bullets_become_list_items():
    clean = clean_markup("· Fixed the first thing · Fixed the second thing")
    assert clean.splitlines() == ["- Fixed the first thing", "- Fixed the second thing"]


def test_a_block_without_full_stops_is_still_split():
    rant = "and then rebuild it " * 200  # 800 words, no sentence end
    packed = pack([rant])
    assert len(packed) >= 3
    assert all(words(p) <= MAX_WORDS for p in packed)


def test_patch_passages_carry_their_context():
    item = {"gid": "99", "title": "Wings of Annihilation: 8.0.1", "kind": "patch",
            "date": 1797296825, "contents": BBCODE}
    out = news_passages(553850, "HELLDIVERS™ 2", item)
    assert [p.id for p in out] == [f"553850:patch:99:{n}" for n in range(len(out))]
    crash = next(p for p in out if p.heading == "🔧 Fixes > Crash Fixes")
    assert crash.text.startswith("HELLDIVERS™ 2 · Wings of Annihilation: 8.0.1 · 🔧 Fixes")
    assert crash.version == "8.0.1"
    assert crash.url == "https://store.steampowered.com/news/app/553850/view/99"


def test_reviews_get_a_header_and_short_ones_are_skipped():
    review = {"recommendationid": "123", "review": "Runs great on the Deck after the patch, "
              "no more stutter in the big fights.", "voted_up": True, "votes_up": 4,
              "timestamp_created": 1, "author": {"steamid": "7656", "playtime_at_review": 600}}
    out = review_passages(1145350, "Hades II", review)
    assert len(out) == 1
    assert out[0].text.startswith("Hades II · player review · recommended · 10.0 hours")
    assert out[0].meta["hours_at_review"] == 10.0
    assert review_passages(1145350, "Hades II", {**review, "review": "good game"}) == []

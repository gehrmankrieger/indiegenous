"""Chunking: Steam's raw data cut into passages, the units search returns and cites.

- Store details: one passage of facts, one of PC requirements.
- Announcements and patch notes: cleaned of markup (Steam's BBCode or Markdown), cut at
  their headings, then packed into passages of about TARGET_WORDS words without ever
  splitting a bullet point.
- Reviews: one passage each (long ones split); reviews under MIN_REVIEW_WORDS are skipped.

Every passage starts with a context header (game, document, section) so a bare bullet like
"Fixed a crash when switching tabs" still says which game and patch it belongs to: a
"contextual chunk header", which helps both keyword and vector search.

Run: uv run python -m app.rag.chunk   (reads data/raw/, writes data/passages.jsonl)
"""

from __future__ import annotations

import html
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from app.config import DATA_DIR, RAW_DIR
from app.ingest.steam import day, fetched_at, versions_of

TARGET_WORDS = 200  # a passage is packed up to about this many words
MAX_WORDS = 300  # a single block longer than this is split at sentences
MIN_REVIEW_WORDS = 8
PASSAGES_FILE = DATA_DIR / "passages.jsonl"


@dataclass(frozen=True)
class Passage:
    id: str  # stable, for citations: "<appid>:<kind>:<source id>:<n>"
    appid: int
    game: str
    kind: str  # "store" | "requirements" | "patch" | "announcement" | "review"
    source_id: str  # news gid, review id, or "store"
    title: str  # the document's title
    url: str  # where a reader can check it
    published: int | None  # unix time
    version: str | None  # a patch's version number, from its title
    heading: str | None  # the section within the document
    text: str  # what gets embedded and searched: context header + content
    meta: dict[str, Any] = field(default_factory=dict)


# --- Cleaning -------------------------------------------------------------------------

_DROP = [
    re.compile(r"\[img[^\]]*\].*?\[/img\]", re.S | re.I),
    re.compile(r"\[previewyoutube[^\]]*\].*?\[/previewyoutube\]", re.S | re.I),
    re.compile(r"\[video[^\]]*\].*?\[/video\]", re.S | re.I),
    re.compile(r"\{STEAM_CLAN_IMAGE\}\S*"),
]
# A paragraph that is only bold text, e.g. [p][b]Crash Fixes[/b][/p], is a subheading.
_BOLD_LINE = re.compile(r"\[p[^\]]*\]\s*\[b\]([^\[\]]{1,80}?)\[/b\]\s*\[/p\]", re.I)
_HEADING = re.compile(r"\[h[1-6][^\]]*\](.*?)\[/h[1-6]\]", re.S | re.I)
_URL = re.compile(r"\[url=[^\]]*\](.*?)\[/url\]", re.S | re.I)
_ANY_TAG = re.compile(r"\[/?[a-z0-9*]+(?:[= ][^\]]*)?\]", re.I)
_HTML_TAG = re.compile(r"<[^>]+>")


def clean_markup(text: str) -> str:
    """Steam BBCode, Markdown or HTML -> plain text where headings are '## ...' lines and
    list items are '- ...' lines."""
    for pattern in _DROP:
        text = pattern.sub("", text)
    text = _BOLD_LINE.sub(lambda m: f"\n## {m.group(1).strip()}\n", text)
    text = _HEADING.sub(lambda m: f"\n## {_ANY_TAG.sub('', m.group(1)).strip()}\n", text)
    text = _URL.sub(r"\1", text)
    # A list item is often [*][p]text[/p]: the bullet and its paragraph are one line.
    text = re.sub(r"\[\*\]\s*\[p[^\]]*\]", "\n- ", text, flags=re.I)
    text = re.sub(r"\[\*\]", "\n- ", text)
    # Some studios write items inline, "· item · item" (Hades II's patch notes do).
    text = re.sub(r"(?:^|\s)[·•]\s+", "\n- ", text)
    text = re.sub(r"\[/?p[^\]]*\]", "\n", text, flags=re.I)
    text = _ANY_TAG.sub("", text)
    text = re.sub(r"<br\s*/?>|</?(p|li|ul|ol|h\d)[^>]*>", "\n", text, flags=re.I)
    text = _HTML_TAG.sub("", text)
    text = html.unescape(text)
    lines = []
    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        line = re.sub(r"^#{1,6}\s*", "## ", line) if line.startswith("#") else line
        line = re.sub(r"^[*•]\s+", "- ", line)
        if line in {"-", "##"}:
            continue
        lines.append(line)
    out = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", out).strip()


# --- Cutting and packing --------------------------------------------------------------


def words(text: str) -> int:
    return len(text.split())


def sections(clean: str) -> list[tuple[str | None, list[str]]]:
    """Cut at '## ' lines into (heading, blocks). A block is a list item or a paragraph;
    a heading directly under another becomes 'Parent > Child'."""
    result: list[tuple[str | None, list[str]]] = []
    heading: str | None = None
    parent: str | None = None
    blocks: list[str] = []
    paragraph: list[str] = []

    def flush_paragraph() -> None:
        if paragraph:
            blocks.append(" ".join(paragraph))
            paragraph.clear()

    for line in clean.splitlines():
        if line.startswith("## "):
            flush_paragraph()
            title = line[3:].strip()
            if blocks or heading is None:
                if blocks:
                    result.append((heading, blocks))
                parent = title
                heading = title
            else:  # a heading straight under a heading: nest it
                heading = f"{parent} > {title}" if parent else title
            blocks = []
        elif line.startswith("- "):
            flush_paragraph()
            blocks.append(line)
        elif not line:
            flush_paragraph()
        else:
            paragraph.append(line)
    flush_paragraph()
    if blocks:
        result.append((heading, blocks))
    return result


def split_long(block: str, limit: int = MAX_WORDS) -> list[str]:
    """A block over ``limit`` words, cut at sentence ends into pieces under it. A "sentence"
    that is itself over the limit (no full stops at all) is cut by word count."""
    if words(block) <= limit:
        return [block]
    sentences: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", block):
        tokens = sentence.split()
        sentences += [" ".join(tokens[i : i + limit]) for i in range(0, len(tokens), limit)]
    pieces, current = [], []
    for sentence in sentences:
        if current and words(" ".join(current + [sentence])) > limit:
            pieces.append(" ".join(current))
            current = []
        current.append(sentence)
    if current:
        pieces.append(" ".join(current))
    return pieces


def pack(blocks: list[str], target: int = TARGET_WORDS) -> list[str]:
    """Whole blocks packed into passages of about ``target`` words; a block is never cut
    unless it alone is over MAX_WORDS."""
    passages, current = [], []
    for block in blocks:
        for piece in split_long(block):
            if current and words("\n".join(current + [piece])) > target:
                passages.append("\n".join(current))
                current = []
            current.append(piece)
    if current:
        passages.append("\n".join(current))
    return passages


# --- Passages per source --------------------------------------------------------------


def news_url(appid: int, gid: str) -> str:
    return f"https://store.steampowered.com/news/app/{appid}/view/{gid}"


def news_passages(appid: int, game: str, item: dict[str, Any]) -> list[Passage]:
    kind = item["kind"]
    title = item.get("title") or ""
    named = versions_of(title)  # a dotted version first, if the title has one
    version = named[0] if named and kind == "patch" else None
    out = []
    n = 0
    for heading, blocks in sections(clean_markup(item.get("contents") or "")):
        for body in pack(blocks):
            header = " · ".join(x for x in (game, title, heading) if x)
            out.append(Passage(
                id=f"{appid}:{kind}:{item['gid']}:{n}", appid=appid, game=game, kind=kind,
                source_id=str(item["gid"]), title=title, url=news_url(appid, item["gid"]),
                published=item.get("date"), version=version, heading=heading,
                text=f"{header}\n{body}",
            ))
            n += 1
    return out


def review_passages(appid: int, game: str, review: dict[str, Any]) -> list[Passage]:
    text = clean_markup(review.get("review") or "")
    if words(text) < MIN_REVIEW_WORDS:
        return []
    author = review.get("author") or {}
    hours = round((author.get("playtime_at_review") or 0) / 60, 1)
    verdict = "recommended" if review.get("voted_up") else "not recommended"
    header = f"{game} · player review · {verdict} · {hours} hours at review"
    meta = {
        "voted_up": bool(review.get("voted_up")),
        "votes_up": review.get("votes_up", 0),
        "hours_at_review": hours,
        "found_by": review.get("found_by"),
        "received_for_free": bool(review.get("received_for_free")),
        "early_access": bool(review.get("written_during_early_access")),
    }
    url = f"https://steamcommunity.com/profiles/{author.get('steamid')}/recommended/{appid}/"
    rid = str(review["recommendationid"])
    paragraphs = [p for p in text.split("\n\n") if p.strip()] or [text]
    return [
        Passage(
            id=f"{appid}:review:{rid}:{n}", appid=appid, game=game, kind="review",
            source_id=rid, title=f"{game} review", url=url,
            published=review.get("timestamp_created"), version=None, heading=None,
            text=f"{header}\n{body}", meta=meta,
        )
        for n, body in enumerate(pack(paragraphs, target=MAX_WORDS))
    ]


def store_passages(appid: int, store: dict[str, Any], fetched: int | None = None) -> list[Passage]:
    """Store facts and PC requirements. Prices change, so the facts carry the day they were
    fetched: a note can then say "as of" that day instead of passing an old price off as
    current."""
    game = store["name"]
    as_of = f" (as of {day(fetched)})" if fetched else ""
    # Steam gives the price paid today, sale included: keep the usual price beside it, or
    # "costs $29.99" would look wrong during a sale.
    offer = store.get("price_overview") or {}
    price = offer.get("final_formatted")
    if offer.get("discount_percent") and offer.get("initial_formatted"):
        price = (f"{price} on sale, {offer['discount_percent']}% off the usual price of "
                 f"{offer['initial_formatted']}")
    if store.get("is_free"):
        price = "Free to play"
    platforms = [p for p, on in (store.get("platforms") or {}).items() if on]
    genres = [g["description"] for g in store.get("genres") or []]
    facts = [
        f"Developer: {', '.join(store.get('developers') or [])}",
        f"Publisher: {', '.join(store.get('publishers') or [])}",
        f"Release date: {(store.get('release_date') or {}).get('date', 'unknown')}",
        f"Price on Steam (US): {price or 'unknown'}",
        f"Platforms: {', '.join(platforms)}",
        f"Genres: {', '.join(genres)}",
        f"About: {clean_markup(store.get('short_description') or '')}",
    ]
    url = f"https://store.steampowered.com/app/{appid}/"
    out = [Passage(
        id=f"{appid}:store:store:0", appid=appid, game=game, kind="store", source_id="store",
        title=f"{game} on the Steam store", url=url, published=fetched, version=None,
        heading="Store facts", text=f"{game} · Steam store facts{as_of}\n" + "\n".join(facts),
    )]
    req = store.get("pc_requirements") or {}
    if isinstance(req, dict) and (req.get("minimum") or req.get("recommended")):
        body = "\n".join(
            clean_markup(req[k]) for k in ("minimum", "recommended") if req.get(k)
        )
        out.append(Passage(
            id=f"{appid}:requirements:store:0", appid=appid, game=game, kind="requirements",
            source_id="store", title=f"{game} PC requirements", url=url, published=fetched,
            version=None, heading="PC requirements",
            text=f"{game} · PC system requirements{as_of}\n{body}",
        ))
    return out


def review_score_passage(
    appid: int, game: str, everyone: dict[str, Any], english: dict[str, Any] | None,
    fetched: int | None = None,
) -> Passage:
    """Steam's review score, over all languages and over English reviews, each labelled:
    a claim like "over 100,000 reviews" can be true for one count and not the other."""

    def line(label: str, s: dict[str, Any]) -> str:
        total = s.get("total_reviews") or 0
        if not total:
            return f"{label}: No user reviews yet"
        share = round(100 * (s.get("total_positive") or 0) / total)
        return (f"{label}: {s.get('review_score_desc', 'no score')}, {total:,} reviews, "
                f"{share}% positive")

    as_of = f" (as of {day(fetched)})" if fetched else ""
    lines = [line("All languages", everyone)]
    if english:
        lines.append(line("English reviews only", english))
    return Passage(
        id=f"{appid}:review_score:steam:0", appid=appid, game=game, kind="review_score",
        source_id="steam", title=f"{game} player reviews on Steam",
        url=f"https://store.steampowered.com/app/{appid}/#app_reviews_hash", published=fetched,
        version=None, heading="Review score",
        text=f"{game} · Steam player review score{as_of}\n" + "\n".join(lines),
    )


# --- Everything -----------------------------------------------------------------------


def build_game(folder: Path) -> tuple[list[Passage], int]:
    """One game's passages from its raw data folder, and how many reviews were too short."""
    load = lambda name: json.loads((folder / name).read_text(encoding="utf-8"))  # noqa: E731
    appid = int(folder.name)
    store = load("store.json")
    game = store["name"]
    passages = store_passages(appid, store, fetched_at(folder / "store.json"))
    for item in load("news.json"):
        passages += news_passages(appid, game, item)
    reviews = load("reviews.json")
    score_file = folder / "review_summary_all.json"
    if score_file.exists():
        passages.append(review_score_passage(
            appid, game, load(score_file.name), reviews["summary"], fetched_at(score_file)
        ))
    short = 0
    for review in reviews["reviews"]:
        found = review_passages(appid, game, review)
        short += not found
        passages += found
    return passages, short


def build_all(raw_dir: Path = RAW_DIR) -> tuple[list[Passage], Counter]:
    passages: list[Passage] = []
    skipped: Counter = Counter()
    for folder in sorted(p for p in raw_dir.iterdir() if p.is_dir()):
        found, short = build_game(folder)
        passages += found
        if short:
            skipped["review under 8 words"] += short
    return passages, skipped


def main() -> int:
    passages, skipped = build_all()
    ids = [p.id for p in passages]
    assert len(ids) == len(set(ids)), "passage ids must be unique"
    PASSAGES_FILE.write_text(
        "\n".join(json.dumps(asdict(p), ensure_ascii=False) for p in passages), encoding="utf-8"
    )
    by_kind = Counter(p.kind for p in passages)
    sizes = sorted(words(p.text) for p in passages)
    print(f"{len(passages)} passages from {len({p.appid for p in passages})} games "
          f"-> {PASSAGES_FILE.relative_to(DATA_DIR.parent)}")
    for kind, count in by_kind.most_common():
        print(f"  {kind:13} {count:6}")
    print(f"  words per passage: median {sizes[len(sizes) // 2]}, "
          f"90% under {sizes[int(len(sizes) * 0.9)]}, longest {sizes[-1]}")
    for reason, count in skipped.items():
        print(f"  skipped: {count} ({reason})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

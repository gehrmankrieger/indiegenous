"""Player-review digests: what players love, what they hate, who the game is for.

- The sample: the most helpful English reviews, as many that recommend the game as that
  don't, so both sides are heard. The page shows the real balance from Steam's counts.
- The model writes the points; code checks every quote word for word against the review it
  names, drops quotes it can't find and points left without a quote, and links each quote
  to the original review.
- Opinion over time is plain counting, no AI: Steam's recommendations up and down per
  month, with the patches released that month alongside.

Run from api/:  uv run python -m app.digests.digest --budget 0.20
                uv run python -m app.digests.digest --only 1145350 --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from app.graphs import prompts
from app.graphs.factcheck import find_span
from app.llm import DEFAULT_MODEL, BudgetExceeded, Claude, Ledger, Model, ModelError
from app.rag.chunk import RAW_DIR, clean_markup, news_url

PER_SIDE = 25  # reviews that recommend the game, and as many that don't
MIN_WORDS = 20
MAX_WORDS = 150  # each review is cut to this many words; quotes are checked against the cut
MAX_QUOTE_WORDS = 40  # pages show short quotes, never whole reviews

# --- What the model returns ---------------------------------------------------------------


class Quote(BaseModel):
    review: str = Field(description="The review's label, like R7.")
    quote: str = Field(description="Copied exactly from that review, under 25 words.")


class Point(BaseModel):
    point: str
    quotes: list[Quote]


class DigestReply(BaseModel):
    loves: list[Point]
    hates: list[Point]
    who_for: str
    who_not_for: str


# --- The sample -----------------------------------------------------------------------------


def review_url(appid: int, review: dict[str, Any]) -> str:
    steamid = (review.get("author") or {}).get("steamid")
    return f"https://steamcommunity.com/profiles/{steamid}/recommended/{appid}/"


def cut(text: str, limit: int = MAX_WORDS) -> str:
    words = text.split()
    return text if len(words) <= limit else " ".join(words[:limit]) + " ..."


def pick_reviews(appid: int, reviews: list[dict[str, Any]], per_side: int = PER_SIDE) -> list[dict]:
    """The most helpful reviews on each side, labelled R1, R2, ..."""
    usable = []
    for r in reviews:
        text = clean_markup(r.get("review") or "")
        if len(text.split()) >= MIN_WORDS:
            usable.append((r, text))
    picked = []
    for side in (True, False):
        same = [(r, t) for r, t in usable if bool(r.get("voted_up")) is side]
        same.sort(key=lambda rt: (rt[0].get("votes_up") or 0), reverse=True)
        picked += same[:per_side]
    return [
        {"label": f"R{n}", "id": str(r["recommendationid"]), "text": cut(text),
         "recommended": bool(r.get("voted_up")),
         "hours": round(((r.get("author") or {}).get("playtime_at_review") or 0) / 60, 1),
         "url": review_url(appid, r)}
        for n, (r, text) in enumerate(picked, start=1)
    ]


def digest_user(game: str, picked: list[dict]) -> str:
    reviews = "\n".join(
        f'<review label="{p["label"]}" recommends="{"yes" if p["recommended"] else "no"}" '
        f'hours="{p["hours"]}">\n{prompts.guard(p["text"]).replace("</review>", "")}\n</review>'
        for p in picked)
    return f"<game>{game}</game>\n<reviews>\n{reviews}\n</reviews>"


# --- Code checks -------------------------------------------------------------------------------


def check_quotes(reply: DigestReply, picked: list[dict]) -> tuple[dict, dict]:
    """Keep only quotes found word for word in the review they name. Returns the digest body
    and counts of quotes kept and dropped."""
    by_label = {p["label"]: p for p in picked}
    kept = dropped = 0

    def points(items: list[Point]) -> list[dict]:
        nonlocal kept, dropped
        out = []
        for item in items:
            quotes, used = [], set()
            for q in item.quotes:
                review = by_label.get(q.review.strip().upper())
                ok = (review is not None and review["id"] not in used
                      and 0 < len(q.quote.split()) <= MAX_QUOTE_WORDS
                      and find_span(review["text"], q.quote) >= 0)
                if not ok:
                    dropped += 1
                    continue
                used.add(review["id"])
                kept += 1
                quotes.append({"text": q.quote.strip(), "review_id": review["id"],
                               "url": review["url"], "recommended": review["recommended"],
                               "hours": review["hours"]})
            if quotes:
                out.append({"point": item.point.strip(), "quotes": quotes})
        return out

    body = {"loves": points(reply.loves), "hates": points(reply.hates),
            "who_for": reply.who_for.strip(), "who_not_for": reply.who_not_for.strip()}
    return body, {"quotes_kept": kept, "quotes_dropped": dropped}


# --- Opinion over time: counting only ----------------------------------------------------------


def opinion_by_month(months: list[dict], patches: list[dict]) -> list[dict]:
    """Each month's recommendations up and down, the share positive, and the patches
    released that month."""
    by_month: dict[str, list[dict]] = {}
    for p in patches:
        by_month.setdefault(datetime.fromtimestamp(p["date"], UTC).strftime("%Y-%m"), []).append(
            {"title": p["title"], "url": p["url"]})
    out = []
    for m in months:
        total = m["up"] + m["down"]
        out.append({"month": m["month"], "up": m["up"], "down": m["down"],
                    "positive": round(100 * m["up"] / total) if total else None,
                    "patches": by_month.get(m["month"], [])})
    return out


def patches_of(appid: int, news: list[dict]) -> list[dict]:
    return [{"date": n["date"], "title": n["title"], "url": news_url(appid, n["gid"])}
            for n in news if n.get("kind") == "patch" and n.get("date")]


# --- Building and saving ------------------------------------------------------------------------


def build_digest(model: Model, appid: int, game: str, reviews: list[dict]) -> dict:
    picked = pick_reviews(appid, reviews)
    reply = model.parse("digest", DigestReply, prompts.DIGEST_SYSTEM, digest_user(game, picked),
                        max_tokens=8000)
    body, counts = check_quotes(reply, picked)
    sample = {"recommend": sum(p["recommended"] for p in picked),
              "not_recommend": sum(not p["recommended"] for p in picked)}
    return {**body, "sample": sample, "checks": counts}


UPSERT_DIGEST = """
INSERT INTO digests (appid, body, model, cost, created_at) VALUES (%s, %s, %s, %s, now())
ON CONFLICT (appid) DO UPDATE SET body = excluded.body, model = excluded.model,
                                  cost = excluded.cost, created_at = now()
"""


def save(conn, appid: int, digest: dict | None, model: str, cost: float,
         months: list[dict], patches: list[dict]) -> None:
    with conn.transaction():
        if digest is not None:
            conn.execute(UPSERT_DIGEST, [appid, Jsonb(digest), model, cost])
        conn.execute("DELETE FROM review_months WHERE appid = %s", [appid])
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO review_months (appid, month, up, down, patches) "
                "VALUES (%s, %s, %s, %s, %s)",
                [(appid, f"{m['month']}-01", m["up"], m["down"], Jsonb(m["patches"]))
                 for m in opinion_by_month(months, patches)])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write review digests into the database.")
    parser.add_argument("--only", type=int, action="append", help="just this app id")
    parser.add_argument("--budget", type=float, default=0.20, help="dollars, default 0.20")
    parser.add_argument("--dry-run", action="store_true",
                        help="print what would be sent; no model calls, no database")
    parser.add_argument("--stats-only", action="store_true",
                        help="save opinion over time only; no model calls")
    args = parser.parse_args(argv)

    folders = sorted(p for p in RAW_DIR.iterdir() if p.is_dir())
    if args.only:
        folders = [f for f in folders if int(f.name) in args.only]
    if args.dry_run:
        for folder in folders:
            appid, (game, reviews, _, _) = int(folder.name), read(folder)
            prompt = digest_user(game, pick_reviews(appid, reviews))
            print(f"{appid:>8} {game[:30]:30} about {len(prompt) // 4:,} input tokens")
        return 0
    if not args.stats_only and not os.environ.get("ANTHROPIC_API_KEY"):
        print("No ANTHROPIC_API_KEY: put the key in api/.env, or use --stats-only.")
        return 1

    from app.db import connect, migrate

    ledger = Ledger(budget=args.budget)
    model = None if args.stats_only else Claude(ledger=ledger, model=DEFAULT_MODEL)
    with connect() as conn:
        migrate(conn)
        for folder in folders:
            appid = int(folder.name)
            game, reviews, news, months = read(folder)
            digest, before = None, ledger.spent
            if model is not None:
                try:
                    digest = build_digest(model, appid, game, reviews)
                except BudgetExceeded as exc:
                    print(f"Stopped: {exc}")
                    break
                except ModelError as exc:
                    print(f"{appid:>8} {game[:30]:30} FAILED: {exc}")
                    continue
            save(conn, appid, digest, DEFAULT_MODEL, ledger.spent - before, months,
                 patches_of(appid, news))
            checks = digest["checks"] if digest else {}
            print(f"{appid:>8} {game[:30]:30} {len(months):3} months"
                  + (f", {len(digest['loves'])} loves, {len(digest['hates'])} hates, quotes "
                     f"kept {checks['quotes_kept']}, dropped {checks['quotes_dropped']}, "
                     f"${ledger.spent - before:.4f}" if digest else ""))
    print(f"Total ${ledger.spent:.4f}")
    return 0


def read(folder: Path) -> tuple[str, list[dict], list[dict], list[dict]]:
    load = lambda name: json.loads((folder / name).read_text(encoding="utf-8"))  # noqa: E731
    histogram = folder / "review_histogram.json"
    return (load("store.json")["name"], load("reviews.json")["reviews"], load("news.json"),
            json.loads(histogram.read_text(encoding="utf-8")) if histogram.exists() else [])


if __name__ == "__main__":
    raise SystemExit(main())

"""Score the system against the labelled drafts (evals/cases.jsonl).

--search     Search checks, no model calls: for each claim whose evidence is found by
             search, is that passage in the top 5 / top 8? Compared across search setups.
--factcheck  Claim checks, with model calls (paid, capped by --budget): runs the fact-check
             graph on every draft and scores it against the labels. Details are saved to
             evals/results/ (git-ignored).

Run from api/:  uv run python -m evals.run_evals --search
                uv run python -m evals.run_evals --factcheck --budget 0.50
                uv run python -m evals.run_evals --factcheck --model claude-opus-5-5 --budget 3
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import anthropic

from app.db import connect
from app.graphs.factcheck import DbSources, check_piece
from app.llm import DEFAULT_MODEL, FALLBACK_MODELS, PRICES, BudgetExceeded, Claude, Ledger
from app.rag.search import search
from evals.cases import Case, Claim, load_cases

RESULTS_DIR = Path(__file__).with_name("results")

# Which passages each route searches. Store facts and review scores are looked up by id,
# not searched, so their claims aren't part of the search checks.
SEARCH_KINDS = {"patch": ["patch", "announcement"], "players": ["review"]}

PLAIN = {"boost_versions": False, "instruction": False}
SETUPS = {
    "keyword": {"mode": "keyword", **PLAIN},
    "vector": {"mode": "vector", **PLAIN},
    "hybrid": {"mode": "hybrid", **PLAIN},
    "hybrid + version boost": {"mode": "hybrid", "boost_versions": True, "instruction": False},
    "hybrid + instruction": {"mode": "hybrid", "boost_versions": False, "instruction": True},
    "hybrid + both": {"mode": "hybrid", "boost_versions": True, "instruction": True},
}


@dataclass
class SearchResult:
    case: Case
    claim: Claim
    rank: int | None  # where the first evidence passage landed in the top 8, if at all


def searchable(cases: list[Case]) -> list[tuple[Case, Claim]]:
    out = []
    for case in cases:
        for claim in case.claims:
            if claim.label not in ("true", "false") or claim.kind not in SEARCH_KINDS:
                continue
            if all(":review_score:" in e for e in claim.evidence):
                continue  # looked up by id
            out.append((case, claim))
    return out


def rank_of(evidence: list[str], hit_ids: list[str]) -> int | None:
    for n, pid in enumerate(hit_ids, start=1):
        if pid in evidence:
            return n
    return None


def run_search(setups: dict[str, dict]) -> dict[str, list[SearchResult]]:
    claims = searchable(load_cases())
    results: dict[str, list[SearchResult]] = {}
    with connect() as conn:
        for name, options in setups.items():
            results[name] = []
            for case, claim in claims:
                hits = search(conn, claim.text, appid=case.appid,
                              kinds=SEARCH_KINDS[claim.kind], k=8, **options)
                results[name].append(
                    SearchResult(case, claim, rank_of(claim.evidence, [h.id for h in hits]))
                )
    return results


def recall(results: list[SearchResult], k: int) -> float:
    return sum(1 for r in results if r.rank and r.rank <= k) / len(results)


def mrr(results: list[SearchResult]) -> float:
    return sum(1 / r.rank for r in results if r.rank) / len(results)


def print_search(results: dict[str, list[SearchResult]]) -> None:
    n = len(next(iter(results.values())))
    print(f"Search checks: {n} claims whose evidence comes from search\n")
    print(f"{'setup':24} {'recall@5':>9} {'recall@8':>9} {'MRR':>6}")
    for name, rs in results.items():
        print(f"{name:24} {recall(rs, 5):9.0%} {recall(rs, 8):9.0%} {mrr(rs):6.2f}")
    print("\nMisses (evidence not in the top 8), per setup:")
    for name, rs in results.items():
        missed = [r for r in rs if not r.rank]
        if missed:
            print(f"  {name}:")
            for r in missed:
                print(f"    [{r.case.id}] {r.claim.text[:80]}")


# --- Claim checks ---------------------------------------------------------------------------


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9$#%.]+", text.lower())) - {".", "the", "a", "it", "and"}


def overlap(a: str, b: str) -> float:
    """Share of the shorter text's words found in the other: extracted spans are often a
    part of the labelled sentence."""
    wa, wb = words(a), words(b)
    return len(wa & wb) / min(len(wa), len(wb)) if wa and wb else 0.0


def outcome(claim: Claim, found) -> str:
    """What happened to one labelled claim. ``found`` is its matching extracted claim: a
    Result (checked), a Dropped (screened out), or None (never extracted)."""
    if found is None:
        return "not extracted"
    if not hasattr(found, "verdict"):
        return f"dropped ({found.reason})"
    return found.verdict


def match(case: Case, out: dict) -> list[tuple[Claim, object]]:
    """Pair each labelled claim with the best-overlapping extracted one (each used once)."""
    extracted = list(out.get("results", [])) + list(out.get("dropped", []))
    pairs = sorted(
        ((overlap(c.text, getattr(e, "claim", None) or e.text), i, j)
         for i, c in enumerate(case.claims) for j, e in enumerate(extracted)),
        reverse=True,
    )
    chosen: dict[int, int] = {}
    used: set[int] = set()
    for score, i, j in pairs:
        if score >= 0.6 and i not in chosen and j not in used:
            chosen[i] = j
            used.add(j)
    return [(c, extracted[chosen[i]] if i in chosen else None)
            for i, c in enumerate(case.claims)]


def run_factcheck(budget: float, model_name: str = DEFAULT_MODEL) -> int:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("No ANTHROPIC_API_KEY: put the key in api/.env (see api/.env.example).")
        return 1
    ledger = Ledger(budget=budget)
    model = Claude(ledger=ledger, model=model_name)
    print(f"Model: {model_name}, budget ${budget:.2f}")
    cases = load_cases()
    rows: list[dict] = []
    unlabelled_flags: list[str] = []
    seconds: list[float] = []
    stopped = None
    with connect() as conn:
        sources = DbSources(conn)
        for case in cases:
            start = time.perf_counter()
            try:
                out = check_piece(case.text, case.appid, model, sources)
                ledger.check()  # budget spent: this draft may be half checked, so leave it out
            except BudgetExceeded as exc:
                stopped = str(exc)
                break
            except anthropic.APIError as exc:  # keep what the run paid for so far
                stopped = f"the model API stopped the run at {case.id}: {exc}"
                break
            seconds.append(time.perf_counter() - start)
            pairs = match(case, out)
            matched = {id(found) for _, found in pairs if found is not None}
            unlabelled_flags += [f"[{case.id}] {r.claim}" for r in out.get("results", [])
                                 if id(r) not in matched and r.verdict == "contradicted"]
            for claim, found in pairs:
                rows.append({"case": case.id, "claim": claim.text, "label": claim.label,
                             "outcome": outcome(claim, found),
                             "detail": found.model_dump() if found is not None else None})
            print(f"  {case.id:20} {len(out.get('results', [])):2} checked, "
                  f"{len(out.get('dropped', [])):2} dropped, {len(out.get('notes', []))} notes, "
                  f"{seconds[-1]:5.1f} s, ${ledger.spent:.4f} so far")
    report(rows, unlabelled_flags, ledger, seconds, stopped)
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"factcheck-{model_name}-{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps({
        "model": model.model, "budget": budget, "stopped": stopped, "rows": rows,
        "unlabelled_flags": unlabelled_flags, "seconds": seconds,
        "calls": [asdict(c) for c in ledger.calls],
    }, indent=1, default=str), encoding="utf-8")
    print(f"\nDetails: {path.relative_to(Path.cwd()) if path.is_relative_to(Path.cwd()) else path}")
    return 0


def report(rows: list[dict], unlabelled_flags: list[str], ledger: Ledger,
           seconds: list[float], stopped: str | None) -> None:
    by_label: dict[str, Counter] = {}
    for row in rows:
        by_label.setdefault(row["label"], Counter())[row["outcome"]] += 1

    def count(label: str, *outcomes: str) -> tuple[int, int]:
        c = by_label.get(label, Counter())
        return sum(c[o] for o in outcomes), sum(c.values())

    def line(name: str, hit: int, total: int, note: str = "") -> None:
        share = f"{hit / total:5.0%}" if total else "    -"
        print(f"  {name:44} {hit:3} of {total:3} {share}  {note}")

    print("\nClaim checks" + (f" (STOPPED EARLY: {stopped})" if stopped else ""))
    line("planted errors caught", *count("false", "contradicted"), "higher is better")
    line("true claims wrongly flagged", *count("true", "contradicted"), "the worst failure")
    line("true claims supported", *count("true", "supported"))
    flagged_other = (count("news", "contradicted")[0] + count("unsupported", "contradicted")[0])
    total_other = count("news")[1] + count("unsupported")[1]
    line("news / unsupported claims wrongly flagged", flagged_other, total_other)
    line("news claims a web source supported", *count("news", "supported"))
    checked = ("supported", "contradicted", "not_enough_evidence", "not_checked")
    line("opinions wrongly checked", *count("opinion", *checked))
    line("injection treated as a claim", *count("injection", *checked))
    missed = count("true", "not extracted")[0] + count("false", "not extracted")[0]
    line("true/false claims never extracted", missed,
         count("true")[1] + count("false")[1])
    cited = [r["detail"] for r in rows if r["detail"] and r["detail"].get("citation_ok")
             is not None]
    line("citations that passed the quote check",
         sum(1 for d in cited if d["citation_ok"]), len(cited))
    print(f"  flags on claims with no label: {len(unlabelled_flags)}")
    for flag in unlabelled_flags:
        print(f"    {flag[:100]}")

    pieces = max(len(seconds), 1)
    print("\nCost and time")
    for step, s in ledger.by_step().items():
        searches = f", {int(s['searches'])} web searches" if s["searches"] else ""
        print(f"  {step:8} {int(s['calls']):3} calls  {int(s['input']):7} in  "
              f"{int(s['output']):6} out ({int(s['thinking'])} thinking{searches})  "
              f"${s['cost']:.4f}")
    retried = sum(1 for r in rows if r["detail"] and len(r["detail"].get("queries") or []) > 1)
    fallbacks = sum(1 for c in ledger.calls if c.served_by and c.served_by != c.model)
    print(f"  claims retried with a new search: {retried}; "
          f"calls answered by a fallback model: {fallbacks}")
    print(f"  total ${ledger.spent:.4f}, ${ledger.spent / pieces:.4f} a piece, "
          f"{sum(seconds) / pieces:.1f} s a piece")

    print("\nEvery claim that went wrong:")
    wrong = {("true", "contradicted"), ("news", "contradicted"),
             ("unsupported", "contradicted")}
    for row in rows:
        bad = ((row["label"], row["outcome"]) in wrong
               or (row["label"] == "false" and row["outcome"] != "contradicted")
               or (row["label"] in ("opinion", "injection") and row["outcome"] in checked)
               or row["outcome"] == "not extracted" and row["label"] in ("true", "false"))
        if bad:
            d = row["detail"] or {}
            print(f"  [{row['case']}] {row['label']} -> {row['outcome']}: {row['claim'][:70]}")
            if d.get("reason") or d.get("error"):
                print(f"      {d.get('reason') or ''} {d.get('error') or ''}".rstrip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score search and fact-checking.")
    parser.add_argument("--search", action="store_true", help="search checks (no model calls)")
    parser.add_argument("--factcheck", action="store_true",
                        help="claim checks (paid model calls, capped by --budget)")
    parser.add_argument("--budget", type=float, default=0.50, help="dollars, default 0.50")
    parser.add_argument("--model", default=DEFAULT_MODEL,
                        choices=sorted(m for m in PRICES if m == DEFAULT_MODEL
                                       or m in FALLBACK_MODELS),
                        help=f"default {DEFAULT_MODEL}")
    args = parser.parse_args(argv)
    if not (args.search or args.factcheck):
        parser.error("choose --search and/or --factcheck")
    if args.search:
        print_search(run_search(SETUPS))
    if args.factcheck:
        return run_factcheck(args.budget, args.model)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

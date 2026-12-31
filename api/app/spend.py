"""What the site spends on model calls, and the caps on it.

Every call is saved to ai_calls with who caused it and why. Before AI work starts:
- the site's spend today must be under DAILY_AI_BUDGET;
- a writer's own spend today must be under WRITER_AI_BUDGET, so one writer can't use up the
  site's day;
- a writer's editor runs today must be under EDITOR_RUNS_PER_DAY;
- to edit a piece's text (which checks it again), their fact checks today must be under
  FACT_CHECKS_PER_DAY.
A writer has one editor run and one fact check going at a time (writer_lock): a run's cost is
saved when it ends, so parallel runs would all pass the checks above.
Each run also has its own budget (a Ledger), so one long piece can't run away.
"""

from __future__ import annotations

import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager, suppress
from typing import Literal

import psycopg

from app.llm import Call


def daily_budget() -> float:
    return float(os.environ.get("DAILY_AI_BUDGET", "1.00"))


def writer_budget() -> float:
    return float(os.environ.get("WRITER_AI_BUDGET", "0.30"))


def editor_runs_per_day() -> int:
    return int(os.environ.get("EDITOR_RUNS_PER_DAY", "10"))


def fact_checks_per_day() -> int:
    return int(os.environ.get("FACT_CHECKS_PER_DAY", "10"))


# Dollars. A published piece's fact check gets more than an editor run, which can be repeated.
CHECK_BUDGET = float(os.environ.get("CHECK_AI_BUDGET", "0.15"))
RUN_BUDGET = float(os.environ.get("RUN_AI_BUDGET", "0.05"))


def record(conn, calls: Sequence[Call], purpose: str, user_id: int | None,
           piece_id: int | None = None) -> None:
    """Save the calls. A writer or piece deleted while the model worked is left out."""
    with conn.cursor() as cur:
        cur.executemany("""
            INSERT INTO ai_calls (user_id, piece_id, purpose, step, model, tokens_in,
                                  tokens_out, cost)
            VALUES ((SELECT id FROM users WHERE id = %s), (SELECT id FROM pieces WHERE id = %s),
                    %s, %s, %s, %s, %s, %s)""",
            [(user_id, piece_id, purpose, c.step, c.served_by or c.model,
              c.input_tokens + c.cache_read_tokens + c.cache_write_tokens, c.output_tokens,
              round(c.cost, 6)) for c in calls])


def spent_today(conn) -> float:
    found = conn.execute("SELECT coalesce(sum(cost), 0) FROM ai_calls "
                         "WHERE created_at >= date_trunc('day', now())").fetchone()
    return float(found[0])


def editor_runs_today(conn, user_id: int) -> int:
    found = conn.execute("""
        SELECT count(*) FROM ai_calls WHERE user_id = %s AND purpose = 'editor'
          AND step = 'edit' AND created_at >= date_trunc('day', now())""", [user_id]).fetchone()
    return int(found[0])


def fact_checks_today(conn, user_id: int) -> int:
    found = conn.execute("""
        SELECT count(*) FROM ai_calls WHERE user_id = %s AND purpose = 'factcheck'
          AND step = 'extract' AND created_at >= date_trunc('day', now())""",
        [user_id]).fetchone()
    return int(found[0])


def under_daily_budget(conn) -> bool:
    return spent_today(conn) < daily_budget()


def under_writer_budget(conn, user_id: int) -> bool:
    found = conn.execute("SELECT coalesce(sum(cost), 0) FROM ai_calls WHERE user_id = %s "
                         "AND created_at >= date_trunc('day', now())", [user_id]).fetchone()
    return float(found[0]) < writer_budget()


LOCKS = {"editor": 1, "factcheck": 2}


@contextmanager
def writer_lock(conn, user_id: int, purpose: Literal["editor", "factcheck"]) -> Iterator[bool]:
    """True if this writer has no other run of this kind going, on any server. Doesn't wait.
    Postgres holds the lock for the connection and frees it if the connection is lost."""
    key = [LOCKS[purpose], user_id]
    mine = conn.execute("SELECT pg_try_advisory_lock(%s::int, %s::int)", key).fetchone()[0]
    try:
        yield mine
    finally:
        if mine:
            with suppress(psycopg.Error):  # a lost connection has already freed it
                conn.execute("SELECT pg_advisory_unlock(%s::int, %s::int)", key)


# --- The report: python -m app.spend [--days N] -------------------------------------------


def report_rows(conn, days: int) -> dict[str, list[tuple]]:
    since = "created_at >= date_trunc('day', now()) - make_interval(days => %s)"
    return {
        "by_day": conn.execute(f"""
            SELECT created_at::date, count(*), sum(tokens_in), sum(tokens_out), sum(cost)
            FROM ai_calls WHERE {since} GROUP BY 1 ORDER BY 1""", [days - 1]).fetchall(),
        "by_step": conn.execute(f"""
            SELECT purpose, step, model, count(*), sum(tokens_in), sum(tokens_out), sum(cost)
            FROM ai_calls WHERE {since} GROUP BY 1, 2, 3 ORDER BY 7 DESC""",
            [days - 1]).fetchall(),
        "per_run": conn.execute(f"""
            SELECT purpose, count(*), avg(total), max(total) FROM (
                SELECT purpose, sum(cost) AS total FROM ai_calls
                WHERE {since} AND piece_id IS NOT NULL GROUP BY purpose, piece_id
            ) runs GROUP BY purpose ORDER BY 1""", [days - 1]).fetchall(),
    }


def format_report(rows: dict[str, list[tuple]], days: int, budget: float) -> str:
    lines = [f"Model spend, last {days} day(s); daily budget ${budget:.2f}", ""]
    if not rows["by_day"]:
        return "\n".join([*lines, "No model calls in this period."])
    lines.append(f"{'day':<12}{'calls':>7}{'tokens in':>12}{'tokens out':>12}{'cost':>10}")
    for day, n, t_in, t_out, cost in rows["by_day"]:
        lines.append(f"{day!s:<12}{n:>7}{t_in:>12,}{t_out:>12,}{float(cost):>10.4f}")
    lines += ["", f"{'purpose':<12}{'step':<10}{'model':<20}{'calls':>7}{'cost':>10}"
                  f"{'per call':>10}"]
    for purpose, step, model, n, _t_in, _t_out, cost in rows["by_step"]:
        lines.append(f"{purpose:<12}{step:<10}{model:<20}{n:>7}{float(cost):>10.4f}"
                     f"{float(cost) / n:>10.5f}")
    if rows["per_run"]:
        lines += ["", f"{'per piece':<12}{'pieces':>7}{'average':>10}{'highest':>10}"]
        for purpose, n, avg, top in rows["per_run"]:
            lines.append(f"{purpose:<12}{n:>7}{float(avg):>10.4f}{float(top):>10.4f}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    import argparse

    from app.db import connect

    parser = argparse.ArgumentParser(description="What model calls cost, from ai_calls.")
    parser.add_argument("--days", type=int, default=7)
    args = parser.parse_args(argv)
    with connect() as conn:
        print(format_report(report_rows(conn, args.days), args.days, daily_budget()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

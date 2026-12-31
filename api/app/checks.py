"""Fact-check a published piece and save its notes.

Runs in the background after publishing. If the day's AI budget (the site's or the writer's)
is spent, or the model API is unavailable, the piece stays 'pending' and is checked later:

    uv run python -m app.checks
"""

from __future__ import annotations

import logging
import os

from app import spend, store
from app.graphs.factcheck import DbSources, check_piece
from app.llm import BudgetExceeded, Claude, Ledger, Model, temporary

log = logging.getLogger(__name__)


def check_and_save(conn, piece_id: int, model: Model | None = None) -> str:
    """Check one piece; returns its new status (done, failed or pending),
    or outdated if the piece was edited or deleted while the check ran."""
    piece = store.row(conn, "SELECT id, appid, author_id, body, revision FROM pieces WHERE id = %s",
                      [piece_id])
    if piece is None:
        return "missing"
    if model is None and (not os.environ.get("ANTHROPIC_API_KEY")
                          or not spend.under_daily_budget(conn)
                          or not spend.under_writer_budget(conn, piece["author_id"])):
        return "pending"  # no key yet, or a day's budget is spent: checked later
    ledger = Ledger(budget=spend.CHECK_BUDGET)
    model = model or Claude(ledger=ledger)
    try:
        out = check_piece(piece["body"], piece["appid"], model, DbSources(conn))
    except BudgetExceeded:
        log.warning("piece %s: the run budget was spent before the check finished", piece_id)
        status, out = "failed", None
    except Exception as exc:  # noqa: BLE001  a failed check must not lose the piece
        if temporary(exc):  # the API is down or out of credit: check it again later
            log.warning("piece %s: model API unavailable (%s); left pending", piece_id, exc)
            status = "pending"
        else:
            log.exception("piece %s: fact-check failed", piece_id)
            status = "failed"
        out = None
    else:
        status = "done"
    results = None if out is None else {
        "results": [r.model_dump() for r in out.get("results", [])],
        "dropped": [d.model_dump() for d in out.get("dropped", [])],
    }
    notes = [] if out is None else [n.model_dump() for n in out.get("notes", [])]
    if not store.save_check(conn, piece_id, piece["revision"], status, results, notes):
        status = "outdated"  # edited or deleted meanwhile; an edit starts its own check
    if isinstance(model, Claude):
        spend.record(conn, model.ledger.calls, "factcheck", piece["author_id"], piece_id)
    return status


def check_writer(conn, author_id: int) -> dict[tuple[int, int], str]:
    """Check a writer's pending pieces, one at a time; returns the status of each
    (id, revision). If their pieces are already being checked, that run takes the new ones too:
    it looks again after letting go of the lock."""
    tried: dict[tuple[int, int], str] = {}

    def waiting() -> list[tuple[int, int]]:
        return [p for p in store.pending_pieces(conn, author_id) if p not in tried]

    while todo := waiting():
        with spend.writer_lock(conn, author_id, "factcheck") as mine:
            if not mine:
                break
            for piece in todo:
                tried[piece] = check_and_save(conn, piece[0])
    return tried


def main() -> int:
    from app.db import connect

    logging.basicConfig(level=logging.INFO)
    with connect() as conn:
        for author_id in store.writers_waiting(conn):
            for (piece_id, _), status in check_writer(conn, author_id).items():
                print(piece_id, status)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

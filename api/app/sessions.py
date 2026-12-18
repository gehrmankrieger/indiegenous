"""Paused editor sessions hold a writer's draft, so they are kept only while needed.

A session (a LangGraph thread, id "<user id>-<random>") is deleted when the writer finishes
it, when they delete their account, or SESSION_DAYS after it was last used (checked when the
API starts).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

SESSION_DAYS = 7


def of_user(conn, user_id: int) -> list[str]:
    """A writer's sessions. The id prefix ends in "-", so user 1 never matches user 12."""
    return [row[0] for row in conn.execute(
        "SELECT DISTINCT thread_id FROM checkpoints WHERE thread_id LIKE %s",
        [f"{int(user_id)}-%"])]


def unused_for(conn, days: int = SESSION_DAYS) -> list[str]:
    """Sessions whose last step is older than `days`."""
    return [row[0] for row in conn.execute("""
        SELECT thread_id FROM checkpoints GROUP BY thread_id
        HAVING max((checkpoint ->> 'ts')::timestamptz) < now() - make_interval(days => %s)""",
        [days])]


def drop(saver: Any, thread_ids: Iterable[str]) -> int:
    """Delete these sessions with the checkpointer; returns how many."""
    count = 0
    for thread_id in thread_ids:
        saver.delete_thread(thread_id)
        count += 1
    return count

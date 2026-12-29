"""Which old passages a refresh removes."""

from datetime import UTC, datetime
from types import SimpleNamespace

from app.refresh import gone

NEWS = [{"gid": "30", "date": 3000}, {"gid": "20", "date": 2000}]


def at(seconds):
    return datetime.fromtimestamp(seconds, UTC)


def test_a_refresh_keeps_patch_history_and_drops_what_left():
    new = [SimpleNamespace(id=i) for i in ("patch:30:0", "patch:20:0", "review:1:0")]
    old = [
        ("patch:30:0", "patch", "30", at(3000)),  # still there
        ("patch:30:1", "patch", "30", at(3000)),  # the post got shorter
        ("patch:25:0", "patch", "25", at(2500)),  # Steam no longer lists it
        ("patch:10:0", "patch", "10", at(1000)),  # older than Steam's answer: history
        ("review:1:0", "review", "1", at(100)),
        ("review:2:0", "review", "2", at(100)),  # left the sample
    ]
    assert gone(old, new, NEWS) == ["patch:30:1", "patch:25:0", "review:2:0"]

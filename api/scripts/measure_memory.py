"""How much memory and time the embedding model costs inside a running process.

Run:
    uv run python -m scripts.measure_memory     (from api/)
"""

from __future__ import annotations

import time

import psutil

process = psutil.Process()


def mb() -> float:
    return process.memory_info().rss / 1e6


baseline = mb()
from app.rag.embed import embed_passages, embed_query, model  # noqa: E402

after_import = mb()
start = time.perf_counter()
model()
load_s = time.perf_counter() - start
after_load = mb()

start = time.perf_counter()
for _ in range(20):
    embed_query("did the latest patch fix the stutter in big fights?")
query_ms = (time.perf_counter() - start) / 20 * 1000
after_query = mb()

embed_passages(["a patch note bullet about fixing a crash when switching tabs"] * 64)
after_batch = mb()

print(f"Python alone:                 {baseline:6.0f} MB")
print(f"+ libraries imported:         {after_import:6.0f} MB")
print(f"+ model loaded ({load_s:.1f} s):       {after_load:6.0f} MB")
print(f"+ 20 questions embedded:      {after_query:6.0f} MB   ({query_ms:.0f} ms each)")
print(f"+ a batch of 64 passages:     {after_batch:6.0f} MB")
print(f"Peak so far:                  {max(after_load, after_query, after_batch):6.0f} MB")

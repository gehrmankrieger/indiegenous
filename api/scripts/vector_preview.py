"""Vector search with no database: compare a question with every passage's vector in
memory (exact search, "brute force"). Shows retrieval quality before Postgres exists, and
that at 18,000 passages exact search is already fast. Run (from api/):
    uv run python -m scripts.vector_preview "question" [--game <appid>] [--kind review]
"""

from __future__ import annotations

import argparse
import json
import time

import numpy as np

from app.rag.chunk import PASSAGES_FILE
from app.rag.embed import EMBEDDINGS_FILE, embed_query

parser = argparse.ArgumentParser()
parser.add_argument("query")
parser.add_argument("--game", type=int)
parser.add_argument("--kind")
parser.add_argument("-k", type=int, default=5)
args = parser.parse_args()

passages = [json.loads(line) for line in PASSAGES_FILE.read_text("utf-8").splitlines()]
vectors = np.load(EMBEDDINGS_FILE)
keep = np.array([(args.game is None or p["appid"] == args.game)
                 and (args.kind is None or p["kind"] == args.kind) for p in passages])

start = time.perf_counter()
q = embed_query(args.query)
# The vectors are unit length, so the dot product is the cosine similarity.
scores = vectors @ q
scores[~keep] = -1
top = np.argsort(-scores)[: args.k]
ms = (time.perf_counter() - start) * 1000

print(f'"{args.query}": {keep.sum()} passages compared in {ms:.0f} ms\n')
for n, i in enumerate(top, start=1):
    p = passages[i]
    body = p["text"].split("\n", 1)[-1].replace("\n", " / ")
    print(f"  {n}. {scores[i]:.2f} [{p['kind']}] {p['title'][:60]}"
          f"{' · ' + p['heading'][:40] if p['heading'] else ''}")
    print(f"     {body[:110]}")

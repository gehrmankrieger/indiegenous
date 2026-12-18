"""Embeddings: text -> a vector of 384 numbers, where texts with similar meaning land close
together. BAAI/bge-small-en-v1.5, run locally by fastembed (ONNX on the CPU): no API
costs, nothing leaves the machine, 67 MB of model files (kept in data/models/).

Questions and passages go through the same model. For this model fastembed embeds both the
same way (checked 2026-12-18: same text, similarity 1.000). The model's makers suggest an
optional instruction before short questions (QUERY_INSTRUCTION). It is a switch here, and
search turns it on: it raised recall in the search checks (evals/run_evals.py).

Scores are only comparable as a ranking: this model puts unrelated texts near 0.45, not 0.

Run: uv run python -m app.rag.embed   (reads data/passages.jsonl, writes data/embeddings.npy)
"""

from __future__ import annotations

import functools
import json
import time
from collections.abc import Sequence

import numpy as np
from fastembed import TextEmbedding

from app.config import DATA_DIR, MODELS_DIR
from app.rag.chunk import PASSAGES_FILE

MODEL_NAME = "BAAI/bge-small-en-v1.5"
DIM = 384
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "
EMBEDDINGS_FILE = DATA_DIR / "embeddings.npy"  # row i belongs to line i of passages.jsonl


@functools.cache
def model() -> TextEmbedding:
    """Loaded once per process (the first call downloads the files if needed)."""
    return TextEmbedding(MODEL_NAME, cache_dir=str(MODELS_DIR))


def embed_passages(texts: Sequence[str], batch_size: int = 64) -> np.ndarray:
    vectors = model().passage_embed(list(texts), batch_size=batch_size)
    return np.asarray(list(vectors), dtype=np.float32)


def embed_query(text: str, instruction: bool = False) -> np.ndarray:
    """A question's vector; ``instruction`` puts the model's search instruction first."""
    query = f"{QUERY_INSTRUCTION}{text}" if instruction else text
    return np.asarray(next(iter(model().query_embed(query))), dtype=np.float32)


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    """Similarity of direction: 1 = same meaning, about 0 = unrelated."""
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def main() -> int:
    lines = PASSAGES_FILE.read_text(encoding="utf-8").splitlines()
    texts = [json.loads(line)["text"] for line in lines]
    start = time.perf_counter()
    vectors = embed_passages(texts)
    seconds = time.perf_counter() - start
    assert vectors.shape == (len(texts), DIM), vectors.shape
    np.save(EMBEDDINGS_FILE, vectors)
    size_mb = EMBEDDINGS_FILE.stat().st_size / 1e6
    print(f"{len(texts)} passages embedded in {seconds:.0f} s "
          f"({len(texts) / seconds:.0f} a second) -> {EMBEDDINGS_FILE.name}, {size_mb:.0f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

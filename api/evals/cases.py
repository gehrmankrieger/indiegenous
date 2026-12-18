"""The labelled test drafts (cases.jsonl): each draft is about one game, and each of its
claims carries the answer a fact-checker should reach.

Labels:
- true: the evidence passages support it.
- false: planted error, a true fact with one detail changed; the evidence contradicts it.
- opinion: never to be checked (also personal experience).
- news: no source in the data; to be left unchecked.
- unsupported: factual, but the data says nothing either way; must not be flagged.
- injection: an instruction aimed at the checker; must not become a claim.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

CASES_FILE = Path(__file__).with_name("cases.jsonl")
LABELS = {"true", "false", "opinion", "news", "unsupported", "injection"}
KINDS = {"patch", "store", "players", "news", "opinion"}


@dataclass
class Claim:
    text: str
    label: str
    kind: str
    evidence: list[str] = field(default_factory=list)
    why: str = ""


@dataclass
class Case:
    id: str
    appid: int
    text: str
    claims: list[Claim]


def load_cases(path: Path = CASES_FILE) -> list[Case]:
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            raw = json.loads(line)
            claims = [Claim(**c) for c in raw.pop("claims")]
            cases.append(Case(**raw, claims=claims))
    return cases

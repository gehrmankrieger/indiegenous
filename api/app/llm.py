"""Calls to the model, in one place: structured output, token use, cost and a budget.

This is the only module that knows the provider (Anthropic's Claude). The rest of the code
uses Model, new_model, has_key, API_ERROR and temporary. For another provider, write a class
with Model's two methods, change those here, add its prices, and run the evals.

- The key: ANTHROPIC_API_KEY from api/.env, loaded by app.config into this process only.
- Structured output: each call names a Pydantic class, and the API returns a reply that
  matches it (messages.parse). That guarantees the shape of an answer, not that it's true.
- Web search: a separate call with Anthropic's server-side web search tool. Only the
  citations come back to the caller: the exact text the API quotes from each page.
- Refusals: on Opus and Sonnet, a declined request is re-run on a fallback model inside the
  same call (server-side fallbacks). Haiku has no fallback; a refusal is an error.
- Cost: every call's token use, as the API reports it, is priced and kept in a Ledger. A
  budget stops new calls once it is spent (calls already running can overshoot by cents).
- LangSmith tracing, installed alongside LangGraph, stays off: nothing here enables it.
"""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar

import anthropic
from pydantic import BaseModel

from app import config  # noqa: F401  loads api/.env

DEFAULT_MODEL = "claude-haiku-5-5"

# US dollars per million tokens (input, output), from Anthropic's price list on 2026-12-18.
# Haiku 5.5's prices hold for prompts under 100K tokens; ours are far smaller. The last
# three are models a fallback can hand a request to.
PRICES: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-opus-5": (5.00, 25.00),
    "claude-opus-4-8": (5.00, 25.00),
}
CACHE_WRITE, CACHE_READ = 1.25, 0.10  # cache writes and reads, as multiples of the input price
WEB_SEARCH = 10.00 / 1000  # dollars per web search, on top of tokens

FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"
WEB_SEARCH_TOOL = "web_search_20260318"
MAX_RESUMES = 3  # a long server-side search can pause; resume it at most this often

T = TypeVar("T", bound=BaseModel)


API_KEY = "ANTHROPIC_API_KEY"  # the environment variable with the provider's key
API_ERROR = anthropic.APIError  # what a failed call raises, whatever went wrong


def has_key() -> bool:
    return bool(os.environ.get(API_KEY))


class ModelError(RuntimeError):
    """The model answered, but not with something usable (a refusal, a cut-off reply)."""


class BudgetExceeded(RuntimeError):
    """The run's budget is spent; no more calls."""


def temporary(exc: BaseException) -> bool:
    """An API error that should be retried later rather than treated as a failure: no
    connection, a timeout, too many requests, the API overloaded or down, or the account's
    credit used up."""
    if isinstance(exc, anthropic.APIConnectionError | anthropic.RateLimitError
                  | anthropic.InternalServerError):
        return True
    return isinstance(exc, anthropic.APIStatusError) and "credit balance" in str(exc).lower()


@dataclass
class Call:
    step: str
    model: str
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    cache_write_tokens: int
    cache_read_tokens: int
    seconds: float
    cost: float
    served_by: str = ""  # differs from model when a fallback answered
    searches: int = 0


@dataclass
class WebCitation:
    url: str
    title: str
    cited_text: str  # copied from the page by the API, not written by the model


@dataclass
class WebFindings:
    text: str  # the model's own summary: never shown, never used as evidence
    citations: list[WebCitation]
    page_ages: dict[str, str]  # url -> the page's date as the search engine gives it


def price(model: str, usage: Any) -> float:
    """Dollars for one call, from the usage the API reported."""
    per_in, per_out = PRICES[model]
    cache_write = usage.cache_creation_input_tokens or 0
    cache_read = usage.cache_read_input_tokens or 0
    server = getattr(usage, "server_tool_use", None)
    searches = (getattr(server, "web_search_requests", 0) or 0) if server else 0
    dollars = (
        usage.input_tokens * per_in
        + cache_write * per_in * CACHE_WRITE
        + cache_read * per_in * CACHE_READ
        + usage.output_tokens * per_out  # thinking tokens are billed as output
    )
    return dollars / 1_000_000 + searches * WEB_SEARCH


@dataclass
class Ledger:
    """Every call of a run, priced. Shared by parallel branches, hence the lock."""

    budget: float | None = None
    calls: list[Call] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def spent(self) -> float:
        with self._lock:
            return sum(c.cost for c in self.calls)

    def check(self) -> None:
        if self.budget is not None and self.spent >= self.budget:
            raise BudgetExceeded(f"budget of ${self.budget:.2f} spent (${self.spent:.4f})")

    def add(self, call: Call) -> None:
        with self._lock:
            self.calls.append(call)

    def by_step(self) -> dict[str, dict[str, float]]:
        out: dict[str, dict[str, float]] = {}
        with self._lock:
            for c in self.calls:
                row = out.setdefault(c.step, {"calls": 0, "input": 0, "output": 0,
                                              "thinking": 0, "searches": 0, "cost": 0.0})
                row["calls"] += 1
                row["input"] += c.input_tokens
                row["output"] += c.output_tokens
                row["thinking"] += c.thinking_tokens
                row["searches"] += c.searches
                row["cost"] += c.cost
        return out


class Model(Protocol):
    """What the graphs need from a model; tests pass a fake with the same methods."""

    def parse(self, step: str, schema: type[T], system: str, user: str,
              effort: str | None = None, max_tokens: int = 4000) -> T: ...

    def search_web(self, step: str, system: str, user: str, max_uses: int = 3,
                   max_tokens: int = 4000) -> WebFindings: ...


class Claude:
    def __init__(self, ledger: Ledger | None = None, model: str = DEFAULT_MODEL,
                 client: Any | None = None):
        if model not in PRICES:
            raise ValueError(f"no price for {model}: add it to PRICES first")
        self.model = model
        self.ledger = ledger or Ledger()
        # No arguments: the SDK reads ANTHROPIC_API_KEY from the environment.
        self.client = client or anthropic.Anthropic()

    def _record(self, step: str, response: Any, start: float) -> None:
        usage = response.usage
        served = getattr(response, "model", None) or self.model
        priced_as = served if served in PRICES else self.model
        details = getattr(usage, "output_tokens_details", None)
        server = getattr(usage, "server_tool_use", None)
        self.ledger.add(Call(
            step=step, model=self.model,
            input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
            thinking_tokens=getattr(details, "thinking_tokens", 0) or 0,
            cache_write_tokens=usage.cache_creation_input_tokens or 0,
            cache_read_tokens=usage.cache_read_input_tokens or 0,
            seconds=time.perf_counter() - start, cost=price(priced_as, usage),
            served_by=served,
            searches=(getattr(server, "web_search_requests", 0) or 0) if server else 0,
        ))

    def parse(self, step: str, schema: type[T], system: str, user: str,
              effort: str | None = None, max_tokens: int = 4000) -> T:
        self.ledger.check()
        options: dict[str, Any] = {}
        if effort:
            options["output_config"] = {"effort": effort}
        request = dict(model=self.model, max_tokens=max_tokens, system=system,
                       messages=[{"role": "user", "content": user}], output_format=schema,
                       **options)
        start = time.perf_counter()
        if self.model in FALLBACK_MODELS:
            response = self.client.beta.messages.parse(
                **request, betas=[FALLBACK_BETA], fallbacks="default")
        else:
            response = self.client.messages.parse(**request)
        self._record(step, response, start)
        if response.stop_reason == "refusal":
            raise ModelError(f"{step}: the model declined")
        if response.stop_reason == "max_tokens":
            raise ModelError(f"{step}: the reply was cut off at {max_tokens} tokens")
        parsed = response.parsed_output
        if parsed is None:
            raise ModelError(f"{step}: no structured reply")
        return parsed

    def search_web(self, step: str, system: str, user: str, max_uses: int = 3,
                   max_tokens: int = 4000) -> WebFindings:
        """Let the model search the web, and keep what the API cites from the pages."""
        self.ledger.check()
        tools = [{"type": WEB_SEARCH_TOOL, "name": "web_search", "max_uses": max_uses}]
        messages: list[dict[str, Any]] = [{"role": "user", "content": user}]
        options: dict[str, Any] = {}
        blocks: list[Any] = []
        for _ in range(MAX_RESUMES + 1):
            start = time.perf_counter()
            response = self.client.messages.create(
                model=self.model, max_tokens=max_tokens, system=system,
                messages=messages, tools=tools, **options)
            self._record(step, response, start)
            blocks.extend(response.content)
            if response.stop_reason != "pause_turn":
                break
            # A paused search resumes when the paused reply is sent back unchanged.
            messages.append({"role": "assistant", "content": response.content})
            container = getattr(response, "container", None)
            if container is not None:
                options["container"] = container.id
        if response.stop_reason == "refusal":
            raise ModelError(f"{step}: the model declined")
        return findings(blocks)


def new_model(ledger: Ledger, name: str = DEFAULT_MODEL) -> Model:
    """The model the site uses."""
    return Claude(ledger=ledger, model=name)


def findings(blocks: list[Any]) -> WebFindings:
    """Citations and page dates from a web-search reply's content blocks."""
    text, citations, ages, seen = [], [], {}, set()
    for block in blocks:
        kind = getattr(block, "type", "")
        if kind == "web_search_tool_result" and isinstance(block.content, list):
            for page in block.content:
                if getattr(page, "page_age", None):
                    ages.setdefault(page.url, page.page_age)
        elif kind == "text":
            text.append(block.text)
            for cite in getattr(block, "citations", None) or []:
                if getattr(cite, "type", "") != "web_search_result_location":
                    continue
                key = (cite.url, cite.cited_text)
                if cite.cited_text and key not in seen:
                    seen.add(key)
                    citations.append(WebCitation(cite.url, cite.title or cite.url,
                                                 cite.cited_text))
    return WebFindings(text="".join(text), citations=citations, page_ages=ages)

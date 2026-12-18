"""The Claude client, against a fake Anthropic client: no network, no key, no cost."""

from __future__ import annotations

from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from pydantic import BaseModel

from app.llm import FALLBACK_BETA, BudgetExceeded, Claude, Ledger, ModelError, price, temporary

REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def status_error(cls, code: int, message: str):
    return cls(message, response=httpx2.Response(code, request=REQUEST), body=None)


def test_outages_and_an_empty_balance_are_temporary():
    assert temporary(anthropic.APIConnectionError(request=REQUEST))
    assert temporary(anthropic.APITimeoutError(REQUEST))
    assert temporary(status_error(anthropic.RateLimitError, 429, "Too many requests"))
    assert temporary(status_error(anthropic.InternalServerError, 529, "Overloaded"))
    assert temporary(status_error(anthropic.BadRequestError, 400,
                                  "Your credit balance is too low to access the Anthropic API."))


def test_other_errors_are_not_temporary():
    assert not temporary(status_error(anthropic.BadRequestError, 400, "max_tokens: too large"))
    assert not temporary(status_error(anthropic.AuthenticationError, 401, "invalid x-api-key"))
    assert not temporary(ValueError("a bug"))


class Answer(BaseModel):
    verdict: str


def usage(input_tokens=1000, output_tokens=500, thinking=300, write=0, read=0, searches=0):
    return SimpleNamespace(
        input_tokens=input_tokens, output_tokens=output_tokens,
        cache_creation_input_tokens=write, cache_read_input_tokens=read,
        output_tokens_details=SimpleNamespace(thinking_tokens=thinking),
        server_tool_use=SimpleNamespace(web_search_requests=searches, web_fetch_requests=0),
    )


class FakeMessages:
    def __init__(self, stop_reason="end_turn", parsed=None, served=None, replies=()):
        self.stop_reason, self.calls, self.served = stop_reason, [], served
        self.parsed = parsed or Answer(verdict="supported")
        self.replies = list(replies)  # for create(): returned in order

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(usage=usage(), stop_reason=self.stop_reason,
                               parsed_output=self.parsed, model=self.served)

    def create(self, **kwargs):
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        return self.replies.pop(0)


def fake_claude(ledger=None, **kwargs) -> tuple[Claude, FakeMessages]:
    messages = FakeMessages(**kwargs)
    return Claude(ledger=ledger, client=SimpleNamespace(messages=messages)), messages


def test_price_counts_input_output_and_cache():
    # Haiku 5.5: $0.10 in, $0.50 out per million; cache writes 1.25x input, reads 0.1x.
    assert price("claude-haiku-5-5", usage(1_000_000, 0, 0)) == pytest.approx(0.10)
    assert price("claude-haiku-5-5", usage(0, 1_000_000, 0)) == pytest.approx(0.50)
    assert price("claude-haiku-5-5", usage(0, 0, 0, write=1_000_000)) == pytest.approx(0.125)
    assert price("claude-haiku-5-5", usage(0, 0, 0, read=1_000_000)) == pytest.approx(0.01)


def test_a_call_is_parsed_and_logged():
    ledger = Ledger()
    claude, messages = fake_claude(ledger)
    answer = claude.parse("judge", Answer, "rules", "data", effort="low")
    assert answer.verdict == "supported"
    sent = messages.calls[0]
    assert sent["output_format"] is Answer and sent["output_config"] == {"effort": "low"}
    assert sent["model"] == "claude-haiku-5-5" and sent["system"] == "rules"
    call = ledger.calls[0]
    assert (call.step, call.input_tokens, call.thinking_tokens) == ("judge", 1000, 300)
    assert ledger.by_step()["judge"]["calls"] == 1


def test_no_effort_means_the_model_default():
    claude, messages = fake_claude()
    claude.parse("extract", Answer, "rules", "data")
    assert "output_config" not in messages.calls[0]


def test_the_budget_stops_new_calls():
    ledger = Ledger(budget=0.0004)  # one fake call costs $0.00035
    claude, messages = fake_claude(ledger)
    claude.parse("judge", Answer, "rules", "data")
    claude.parse("judge", Answer, "rules", "data")  # spent 0.00035 < 0.0004: allowed
    with pytest.raises(BudgetExceeded):
        claude.parse("judge", Answer, "rules", "data")
    assert len(messages.calls) == 2


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_unusable_replies_are_errors_but_still_cost(stop_reason):
    ledger = Ledger()
    claude, _ = fake_claude(ledger, stop_reason=stop_reason)
    with pytest.raises(ModelError):
        claude.parse("judge", Answer, "rules", "data")
    assert len(ledger.calls) == 1  # the tokens were billed all the same


def test_an_unpriced_model_is_refused():
    with pytest.raises(ValueError):
        Claude(model="claude-unknown", client=SimpleNamespace(messages=FakeMessages()))


def test_opus_asks_for_a_fallback_and_is_priced_as_the_model_that_answered():
    plain, beta = FakeMessages(), FakeMessages(served="claude-opus-4-8")
    client = SimpleNamespace(messages=plain, beta=SimpleNamespace(messages=beta))
    ledger = Ledger()
    Claude(ledger=ledger, model="claude-opus-5-5", client=client).parse(
        "judge", Answer, "rules", "data")
    assert plain.calls == [] and beta.calls[0]["betas"] == [FALLBACK_BETA]
    assert beta.calls[0]["fallbacks"] == "default"
    call = ledger.calls[0]
    assert call.served_by == "claude-opus-4-8"
    assert call.cost == pytest.approx(price("claude-opus-4-8", usage()))


def test_haiku_has_no_fallback():
    claude, messages = fake_claude()
    claude.parse("judge", Answer, "rules", "data")
    assert "fallbacks" not in messages.calls[0] and "betas" not in messages.calls[0]


def test_web_searches_are_priced_per_search():
    assert price("claude-haiku-5-5", usage(0, 0, 0, searches=3)) == pytest.approx(0.03)


def search_reply(stop_reason, blocks, searches=1, container=None):
    return SimpleNamespace(stop_reason=stop_reason, content=blocks, model="claude-haiku-5-5",
                           usage=usage(searches=searches), container=container)


def test_a_paused_search_is_resumed_and_only_api_citations_are_kept():
    results = SimpleNamespace(type="web_search_tool_result", content=[
        SimpleNamespace(type="web_search_result", url="https://a.example/news",
                        title="Studio news", page_age="March 3, 2026")])
    cite = SimpleNamespace(type="web_search_result_location", url="https://a.example/news",
                           title="Studio news", cited_text="The studio laid off 20 staff.")
    text = SimpleNamespace(type="text", text="The studio cut jobs.", citations=[cite, cite])
    first = search_reply("pause_turn", [results], container=SimpleNamespace(id="box_1"))
    second = search_reply("end_turn", [text])
    messages = FakeMessages(replies=[first, second])
    ledger = Ledger()
    found = Claude(ledger=ledger, client=SimpleNamespace(messages=messages)).search_web(
        "search", "rules", "claim", max_uses=2)
    assert [c.cited_text for c in found.citations] == ["The studio laid off 20 staff."]
    assert found.page_ages == {"https://a.example/news": "March 3, 2026"}
    assert messages.calls[0]["tools"][0]["max_uses"] == 2
    resumed = messages.calls[1]
    assert resumed["container"] == "box_1"
    assert resumed["messages"][-1] == {"role": "assistant", "content": [results]}
    assert len(ledger.calls) == 2 and sum(c.searches for c in ledger.calls) == 2

"""The OpenRouter client: cache, ledger and spending cap (no network)."""
import asyncio
import json

import pytest

from stale.llm import BudgetExceeded, OpenRouterClient, Prices


class FakeResponse:
    def __init__(self, text, cost=0.001):
        self._d = {"id": "gen-1", "model": "fake/model-v1", "provider": "FakeCloud",
                   "choices": [{"message": {"role": "assistant", "content": text}}],
                   "usage": {"prompt_tokens": 10, "completion_tokens": 20, "cost": cost}}

    def model_dump(self):
        return self._d


class FakeCompletions:
    def __init__(self, text="hello", cost=0.001):
        self.calls = 0
        self.text, self.cost = text, cost

    async def create(self, **kwargs):
        self.calls += 1
        return FakeResponse(self.text, self.cost)


class FakeClient:
    def __init__(self, **kw):
        self.chat = type("C", (), {})()
        self.chat.completions = FakeCompletions(**kw)


def make(tmp_path, max_usd=1.0, **kw):
    fake = FakeClient(**kw)
    c = OpenRouterClient(runs_dir=tmp_path, max_usd=max_usd,
                         prices={"fake/model": Prices.per_million(1.0, 2.0)}, client=fake)
    return c, fake


MSG = [{"role": "user", "content": "hi"}]


def test_cache_prevents_paying_twice(tmp_path):
    c, fake = make(tmp_path)
    r1 = asyncio.run(c.chat("fake/model", MSG, "test", max_tokens=50))
    r2 = asyncio.run(c.chat("fake/model", MSG, "test", max_tokens=50))
    assert fake.chat.completions.calls == 1
    assert r1["response"] == r2["response"]
    lines = (tmp_path / "spend.jsonl").read_text().strip().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["model_resolved"] == "fake/model-v1" and entry["provider"] == "FakeCloud"
    assert entry["cost_usd"] == pytest.approx(0.001)


def test_salt_gives_a_new_sample(tmp_path):
    c, fake = make(tmp_path)
    asyncio.run(c.chat("fake/model", MSG, "test", max_tokens=50, salt="a"))
    asyncio.run(c.chat("fake/model", MSG, "test", max_tokens=50, salt="b"))
    assert fake.chat.completions.calls == 2


def test_budget_cap_stops_before_the_call(tmp_path):
    c, fake = make(tmp_path, max_usd=0.0005)  # worst case of one call is 0.001+
    with pytest.raises(BudgetExceeded):
        asyncio.run(c.chat("fake/model", MSG, "test", max_tokens=500))
    assert fake.chat.completions.calls == 0


def test_unknown_price_is_refused(tmp_path):
    c, fake = make(tmp_path)
    with pytest.raises(RuntimeError, match="No price known"):
        asyncio.run(c.chat("other/model", MSG, "test", max_tokens=50))
    assert fake.chat.completions.calls == 0


def test_key_is_never_needed_with_fake_client(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    make(tmp_path)  # must not touch .env or the key


def test_cap_waits_for_calls_in_flight_instead_of_stopping(tmp_path):
    # each call reserves its worst case (50 output tokens at $2/M = $0.0001 + input);
    # with a cap of 3 worst cases, 6 parallel calls must all finish by waiting, not stop.
    c, fake = make(tmp_path, max_usd=0.00035, cost=0.00001)

    async def many():
        return await asyncio.gather(*(c.chat("fake/model", MSG, "test", max_tokens=50,
                                             salt=str(i)) for i in range(6)))

    out = asyncio.run(many())
    assert len(out) == 6 and fake.chat.completions.calls == 6
    assert c.spend.reserved == pytest.approx(0)


def test_cap_still_stops_when_spent(tmp_path):
    c, _ = make(tmp_path, max_usd=0.00012, cost=0.0001)
    asyncio.run(c.chat("fake/model", MSG, "test", max_tokens=50))
    with pytest.raises(BudgetExceeded):
        asyncio.run(c.chat("fake/model", MSG, "test", max_tokens=50, salt="again"))

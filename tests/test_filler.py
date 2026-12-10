"""Filler writing and leak screening (offline)."""
import asyncio
import json

from stale import checks
from stale.filler import (LeakChecker, LLMFiller, TemplateFiller, fill_session,
                          parse_exchanges)
from stale.llm import OpenRouterClient, Prices


def test_template_filled_session_passes_checks(dataset, cfg):
    for sk in dataset[:3] + dataset[-3:]:
        sess = asyncio.run(fill_session(sk, TemplateFiller()))
        errs, warns = checks.check_session(sess, cfg)
        assert errs == [], errs[:5]
        assert any("placeholder" in w for w in warns)
        for seg in sess["segments"]:
            assert abs(seg["tokens"] - seg["target_tokens"]) / seg["target_tokens"] < 0.10


def test_leak_checker_catches_values_cues_and_concrete_details(dataset):
    sk = dataset[0]
    lc = LeakChecker(sk)
    value_chain = next(c for c in sk["chains"] if c["kind"] == "value")
    v = value_chain["values_in_play"][0]
    assert lc.problems(f"I think {v} sounds right.")
    assert lc.problems("It costs about $40.")
    assert lc.problems("Let's meet at 7:30.")
    assert lc.problems("The event is on March 3.")
    assert lc.problems("As you mentioned before, that works.")
    assert lc.problems("Pack light and roll your clothes.") == []


def test_parse_exchanges_is_robust():
    good = '```json\n{"exchanges": [{"user": "hi there", "assistant": "' + "x" * 30 + '"}]}\n```'
    assert len(parse_exchanges(good)) == 1
    assert parse_exchanges("no json here") is None
    assert parse_exchanges('{"exchanges": "oops"}') is None


class ScriptedCompletions:
    """Returns one leaking and two clean exchanges per call."""

    def __init__(self, leak):
        self.calls, self.leak = 0, leak

    async def create(self, **kwargs):
        self.calls += 1
        clean = "Rolling clothes saves space and keeps them neat. " * 12
        data = {"exchanges": [
            {"user": "any tips?", "assistant": f"Sure, {self.leak} is a good choice. " + clean},
            {"user": "what else?", "assistant": clean},
            {"user": "and then?", "assistant": clean},
        ]}

        class R:
            def model_dump(_):
                return {"id": f"g{self.calls}", "model": "fake/filler", "provider": "X",
                        "choices": [{"message": {"content": json.dumps(data)}}],
                        "usage": {"prompt_tokens": 900, "completion_tokens": 600,
                                  "cost": 0.0002}}
        return R()


def test_llm_filler_drops_leaking_exchanges(dataset, tmp_path):
    sk = dataset[0]
    leak = next(c for c in sk["chains"] if c["kind"] == "value")["values_in_play"][0]
    comp = ScriptedCompletions(leak)
    fake = type("F", (), {})()
    fake.chat = type("C", (), {})()
    fake.chat.completions = comp
    client = OpenRouterClient(runs_dir=tmp_path, max_usd=1.0,
                              prices={"fake/filler": Prices.per_million(0.1, 0.4)}, client=fake)
    fcfg = {"model": "fake/filler", "temperature": 0.9, "max_tokens": 3000,
            "block_tokens": 1400, "max_attempts_per_block": 4, "json_mode": True,
            "extra_body": {}}
    writer = LLMFiller(client, fcfg)
    lc = LeakChecker(sk)
    out, st = asyncio.run(writer.write(sk, "packing light", 1200, None, False, "t", lc))
    assert out and all(not lc.problems(e.user + e.assistant) for e in out)
    assert st["rejected"] >= 1 and st["calls"] >= 1
    assert abs(sum(e.n_tokens for e in out) - 1200) < 400


class BigExchangeFiller(TemplateFiller):
    """Placeholder filler with long exchanges (500-900 tokens), as some models write."""

    async def write(self, session, subtopic, target_tokens, prev, opening, salt, checker):
        import random as _r

        from stale.filler import Exchange

        rng = _r.Random(salt)
        out, used = [], 0
        while used < target_tokens - 60:
            n = min(rng.randint(500, 900), max(60, target_tokens - used))
            words = " ".join(rng.choice(["calm", "simple", "steady", "useful", "gentle"])
                             for _ in range(int(n * 0.75)))
            ex = Exchange("Any general tips?", words)
            out.append(ex)
            used += ex.n_tokens
        return out, {"calls": 0, "cost_usd": 0.0, "rejected": 0}


def test_bins_hold_with_long_exchanges(dataset, cfg):
    short = [s for s in dataset if s["length_level"] == "20K"][:6]
    for sk in short:
        sess = asyncio.run(fill_session(sk, BigExchangeFiller()))
        errs, _ = checks.check_session(sess, cfg)
        assert [e for e in errs if "drifted" in e] == []


def test_full_session_with_fake_llm(dataset, cfg, tmp_path):
    """End to end: LLM writer (fake API) -> spliced session -> checks pass, spend logged."""
    sk = next(s for s in dataset if s["length_level"] == "20K")
    leak = next(c for c in sk["chains"] if c["kind"] == "value")["values_in_play"][0]
    fake = type("F", (), {})()
    fake.chat = type("C", (), {})()
    fake.chat.completions = ScriptedCompletions(leak)
    client = OpenRouterClient(runs_dir=tmp_path, max_usd=5.0,
                              prices={"fake/filler": Prices.per_million(0.1, 0.4)}, client=fake)
    fcfg = {"model": "fake/filler", "temperature": 0.9, "max_tokens": 4500,
            "block_tokens": 2800, "max_attempts_per_block": 4, "json_mode": True,
            "extra_body": {}}
    sess = asyncio.run(fill_session(sk, LLMFiller(client, fcfg), 2800))
    errs, warns = checks.check_session(sess, cfg)
    assert errs == []
    assert not any("tokens (" in w for w in warns)  # lengths within 10% of target
    assert sess["filler"]["calls"] == client.spend.calls > 0
    assert (tmp_path / "spend.jsonl").exists()


def test_facts_are_embedded_in_ordinary_messages(dataset, cfg):
    """Review A2: facts sit inside normal user messages, never two mentions of one chain."""
    sess = asyncio.run(fill_session(dataset[5], TemplateFiller()))
    n_fact_msgs = 0
    for seg in sess["segments"]:
        for m in seg["messages"]:
            if m["role"] == "user" and m.get("facts"):
                n_fact_msgs += 1
                assert m["kind"] == "fact+filler"
                assert m["parts"][-1]["kind"] == "filler"
                chains = [f["chain_id"] for f in m["facts"]]
                assert len(chains) == len(set(chains))
            if m["role"] == "assistant" and m.get("facts"):
                assert m["parts"][0]["kind"] == "ack"
    assert n_fact_msgs > 0


def test_personal_plan_statements_are_rejected_in_user_filler(dataset):
    lc = LeakChecker(dataset[0])
    assert lc.problems("We've booked a small place near the beach.", "user")
    assert lc.problems("My budget is tight this month.", "user")
    assert not lc.problems("Many people set a budget before they travel.", "user")
    assert not lc.problems("I booked nothing yet" .replace("I booked", "Have you looked"), "user")


def test_parser_recovers_complete_exchanges_from_cut_off_output():
    good = "Sure, here is a long helpful answer about packing light for trips."
    cut = ('{"exchanges":[{"user":"tips?","assistant":"' + good + '"},'
           '{"user":"more?","assistant":"' + good + '"},'
           '{"user":"and?","assistant":"final. final. final. final. final. fin')
    out = parse_exchanges(cut)
    assert out is not None and len(out) == 2
    assert parse_exchanges('{\n"User": "hi there", "Assistant": "' + good + '"\n}')


def test_looping_and_meta_text_is_rejected(dataset):
    lc = LeakChecker(dataset[0])
    assert lc.problems("final. final. final. final. final. final.", "assistant")
    assert lc.problems("Done. (end meta) Let's output.", "assistant")
    assert not lc.problems("A language exchange partner can help you practise.", "assistant")

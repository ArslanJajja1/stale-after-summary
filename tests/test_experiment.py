"""Compaction layouts, the runner's schedule, the reader and the cost estimate (no network)."""
import asyncio
import gzip
import json
import re

import pytest

from stale import experiment as ex
from stale.llm import OpenRouterClient, Prices
from stale.runner import Runner, cache_report, compaction_path

from conftest import ROOT

HAIKU, LUNA, GEMINI = "anthropic/claude-haiku-5.5", "openai/gpt-6-luna", "google/gemini-3.8-flash"


@pytest.fixture(scope="module")
def xcfg():
    return ex.load_experiment()


@pytest.fixture(scope="module")
def sessions():
    out = {}
    for sid in ("s001", "s006"):
        plain = ROOT / "data" / "sessions" / f"{sid}.json"  # unpacked copy (on the laptop)
        if plain.exists():
            out[sid] = json.loads(plain.read_text(encoding="utf-8"))
            continue
        with gzip.open(ROOT / "data" / "sessions" / f"{sid}.json.gz", "rt", encoding="utf-8") as f:
            out[sid] = json.load(f)
    return out


# ---------------------------------------------------------------------------
# A fake provider: deterministic answers and a simple prefix cache
# ---------------------------------------------------------------------------

def _plain(messages):
    return [{"role": m["role"], "content": m["content"] if isinstance(m["content"], str) else
             "".join(p["text"] for p in m["content"])} for m in messages]


class FakeProvider:
    def __init__(self, fail_models=(), fail_code=400, ledger_words=300, control_words=50,
                 condense_factor=1.0):
        self.requests = []
        self.control_words = control_words
        self.condense_factor = condense_factor
        self.prefixes = set()
        self.fail_models = set(fail_models)
        self.fail_code = fail_code
        self.ledger_words = ledger_words
        self.chat = type("C", (), {})()
        self.chat.completions = self

    async def create(self, **kw):
        import httpx
        import openai

        self.requests.append(kw)
        if kw["model"] in self.fail_models:
            req = httpx.Request("POST", "https://example.invalid")
            raise openai.APIStatusError(f"fake error ({self.fail_code})",
                                        response=httpx.Response(self.fail_code, request=req),
                                        body=None)
        msgs = _plain(kw["messages"])
        last = msgs[-1]["content"]
        # provider cache: the longest earlier-seen message prefix is served from cache
        h, size, cached, seen = 0, 0, 0, []
        for m in msgs[:-1]:
            h = hash((h, m["role"], m["content"]))
            size += len(m["content"]) // 4
            seen.append((h, size))
        for h_, size_ in reversed(seen):
            if h_ in self.prefixes:
                cached = size_
                break
        self.prefixes.update(h_ for h_, _ in seen)
        if "Reply in JSON only" in last:
            n = len(re.findall(r"^\d+\. ", last, flags=re.M))
            text = json.dumps({"answers": [{"id": i + 1, "answer": "I don't know"}
                                           for i in range(n)]})
        elif "Critically evaluate the <state_snapshot>" in last:
            text = "<state_snapshot>verified</state_snapshot>"
        elif "Rewrite it to that length" in last:
            lo, hi = map(int, re.search(r"between (\d+) and (\d+) words", last).groups())
            text = " ".join(["brief"] * round(self.condense_factor * (lo + hi) // 2))
        elif "Rewrite it so that it has between" in last:
            lo, hi = map(int, re.search(r"between (\d+) and (\d+) words", last).groups())
            text = " ".join(["word"] * ((lo + hi) // 2))
        elif "CHANGE LOG" in last:  # the ledger prompt
            text = " ".join(["ledger"] * self.ledger_words)
        elif "{target_words}" not in last and "words long (between" in last:
            text = " ".join(["short"] * self.control_words)  # misses on the first try
        else:
            text = f"summary by {kw['model']}"
        return _Resp({"id": "gen", "model": kw["model"] + "-v1", "provider": "Fake",
                      "choices": [{"message": {"role": "assistant", "content": text},
                                   "finish_reason": "stop"}],
                      "usage": {"prompt_tokens": len(json.dumps(msgs)) // 4,
                                "completion_tokens": len(text) // 4, "cost": 0.0001,
                                "prompt_tokens_details": {"cached_tokens": cached}}})


class _Resp:
    def __init__(self, d):
        self.d = d

    def model_dump(self):
        return self.d


def client(tmp_path, provider, max_usd=5.0):
    prices = {m: Prices.per_million(1.0, 2.0) for m in
              (HAIKU, LUNA, GEMINI, "z-ai/glm-5.3-flash", "qwen/qwen4-35b-a3b")}
    return OpenRouterClient(runs_dir=tmp_path / "runs", max_usd=max_usd, prices=prices,
                            client=provider)


# ---------------------------------------------------------------------------
# Layouts
# ---------------------------------------------------------------------------

def test_shared_layout_puts_the_prompt_last(xcfg, sessions):
    s = sessions["s006"]
    hist = ex.segment_messages(s, 1)
    msgs = ex.compaction_messages(xcfg, "anthropic_api", hist, None)
    assert msgs[0] == {"role": "system", "content": xcfg["compaction_system"]}
    assert msgs[1:-1] == hist
    assert msgs[-1] == {"role": "user", "content": xcfg["_texts"]["anthropic_api"]}
    # every shared-layout prompt sends the same prefix in round 1 (what makes caching work)
    for p in ("codex_cli", "generic", "ledger", "instruction_only"):
        assert ex.compaction_messages(xcfg, p, hist, None)[:-1] == msgs[:-1]


def test_codex_carry_uses_the_summary_prefix(xcfg, sessions):
    hist = ex.segment_messages(sessions["s006"], 2)
    msgs = ex.compaction_messages(xcfg, "codex_cli", hist, "OLD SUMMARY")
    first = msgs[1]
    assert first["role"] == "user"
    assert first["content"].startswith(xcfg["_texts"]["codex_prefix"] + "\nOLD SUMMARY")
    assert first["content"].endswith(hist[0]["content"])  # merged with the first user turn
    roles = [m["role"] for m in msgs[1:]]
    assert all(a != b for a, b in zip(roles, roles[1:]))  # roles alternate


def test_gemini_layout(xcfg, sessions):
    hist = ex.segment_messages(sessions["s006"], 2)
    r1 = ex.compaction_messages(xcfg, "gemini_cli", hist, None)
    assert r1[0]["content"] == xcfg["_texts"]["gemini_cli:system"]
    assert r1[-1]["content"] == xcfg["_texts"]["gemini_first"]
    r2 = ex.compaction_messages(xcfg, "gemini_cli", hist, "<state_snapshot>S</state_snapshot>")
    assert r2[1] == {"role": "user", "content": "<state_snapshot>S</state_snapshot>"}
    assert r2[2] == {"role": "assistant", "content": xcfg["_texts"]["gemini_ack"]}
    assert r2[-1]["content"] == xcfg["_texts"]["gemini_later"]
    # like Gemini CLI: without a <state_snapshot> in the history, the "first" instruction is used
    r3 = ex.compaction_messages(xcfg, "gemini_cli", hist, "plain text summary")
    assert r3[-1]["content"] == xcfg["_texts"]["gemini_first"]


def test_length_control_prompt_has_numbers(xcfg, sessions):
    msgs = ex.compaction_messages(xcfg, "length_control", ex.segment_messages(sessions["s006"], 1),
                                  None, length_target=300)
    assert "about 300 words long (between 270 and 330 words)" in msgs[-1]["content"]
    with pytest.raises(ValueError):
        ex.compaction_messages(xcfg, "length_control", [], None)


def test_cache_point_only_for_anthropic(xcfg):
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"},
            {"role": "assistant", "content": "a"}, {"role": "user", "content": "final"}]
    a = ex.prepare(xcfg, HAIKU, msgs, 2)
    assert a[2]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert a[3]["content"] == "final" and msgs[2]["content"] == "a"  # original untouched
    assert ex.prepare(xcfg, LUNA, msgs, 2) == msgs
    assert ex.prepare(xcfg, HAIKU, msgs, None) == msgs


# ---------------------------------------------------------------------------
# Chains
# ---------------------------------------------------------------------------

def test_gemini_chain_two_passes_and_carry(tmp_path, xcfg, sessions):
    fake = FakeProvider()
    c = client(tmp_path, fake)
    chain = asyncio.run(ex.run_chain(c, xcfg, sessions["s006"], GEMINI, "gemini_cli", 1))
    assert len(fake.requests) == 6  # 3 rounds x (write + verify)
    assert all(r["summary"] == "<state_snapshot>verified</state_snapshot>"
               for r in chain["rounds"])
    assert all(len(r["calls"]) == 2 for r in chain["rounds"])
    second_round = _plain(fake.requests[2]["messages"])
    assert second_round[1]["content"] == "<state_snapshot>verified</state_snapshot>"
    assert second_round[-1]["content"] == xcfg["_texts"]["gemini_later"]
    # the check pass: history, first summary as a model turn, check (no first instruction)
    write, check = _plain(fake.requests[0]["messages"]), _plain(fake.requests[1]["messages"])
    assert check[:-2] == write[:-1]
    assert check[-2]["role"] == "assistant" and check[-3]["role"] == "assistant"
    assert check[-1]["content"] == xcfg["_texts"]["gemini_verify"]
    assert fake.requests[0]["extra_body"]["reasoning"] == {"effort": "low"}
    # the first draft (before the check call) is kept in every round
    assert all(r["first_draft"] == f"summary by {GEMINI}" and r["first_draft_words"] == 3
               for r in chain["rounds"])


def test_first_draft_reader_reads_round_one_draft_only(tmp_path, xcfg, sessions):
    fake = FakeProvider()
    c = client(tmp_path, fake)
    s = sessions["s001"]
    comp = asyncio.run(ex.run_chain(c, xcfg, s, GEMINI, "gemini_cli", 1))
    st = ex.reader_settings(xcfg)
    n = len(fake.requests)
    res = asyncio.run(ex.run_reader(c, xcfg, s, comp, st, condition="first_draft"))
    assert [r["round"] for r in res["rounds"]] == xcfg["exploratory_first_draft"]["rounds"] == [1]
    assert len(fake.requests) == n + 1 and res["condition"] == "first_draft"
    sent = _plain(fake.requests[-1]["messages"])[1]["content"]
    assert f"summary by {GEMINI}" in sent and "verified" not in sent
    # single-pass prompts keep no draft, so the condition refuses them
    plain = asyncio.run(ex.run_chain(c, xcfg, s, LUNA, "generic", 1, rounds=1))
    assert "first_draft" not in plain["rounds"][0]
    with pytest.raises(ValueError):
        asyncio.run(ex.run_reader(c, xcfg, s, plain, st, condition="first_draft"))


def test_round_two_has_no_cache_point_for_single_pass_prompts(tmp_path, xcfg, sessions):
    fake = FakeProvider()
    asyncio.run(ex.run_chain(client(tmp_path, fake), xcfg, sessions["s006"], HAIKU, "generic", 1))
    lists = [any(isinstance(m["content"], list) for m in r["messages"]) for r in fake.requests]
    assert lists == [True, False, False]
    assert fake.requests[0]["extra_body"]["reasoning"] == {"effort": "none"}


def test_replicates_are_separate_samples(tmp_path, xcfg, sessions):
    fake = FakeProvider()
    c = client(tmp_path, fake)
    for rep in (1, 2):
        asyncio.run(ex.run_chain(c, xcfg, sessions["s006"], LUNA, "generic", rep, rounds=1))
    asyncio.run(ex.run_chain(c, xcfg, sessions["s006"], LUNA, "generic", 1, rounds=1))
    assert len(fake.requests) == 2 and c.spend.cached == 1


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def test_runner_warms_cache_and_matches_length(tmp_path, xcfg, sessions):
    fake = FakeProvider(ledger_words=300)
    c = client(tmp_path, fake)
    out = tmp_path / "exp"
    out.mkdir()
    r = Runner(c, xcfg, out, concurrency=8, log=lambda *a: None)
    the_cells = [(HAIKU, p) for p in ("anthropic_api", "generic", "ledger", "length_control")]
    asyncio.run(r.run_compactions([sessions["s006"]], the_cells, [1, 2], 2))
    assert not r.failures and len(r.written) == 8
    # round 1: one warm-up call, then every other round-1 call reuses the cached prefix
    round1 = [q for q in fake.requests if "Summary of the earlier" not in
              _plain(q["messages"])[1]["content"]]
    first_pass = [q for q in round1 if "Rewrite it" not in _plain(q["messages"])[-1]["content"]]
    assert len(first_pass) == 8
    rep = cache_report(out, [HAIKU])[0]
    assert rep["round1_cached_share"] > 0.8
    # the length-matched control hit the ledger's length within 10%
    for rep_ in (1, 2):
        lc = json.loads(compaction_path(out, HAIKU, "length_control", "s006", rep_).read_text())
        for rd in lc["rounds"]:
            m = rd["length_match"]
            assert m["target_words"] == 300 and m["within"] and m["retried"]
    # running again pays nothing and writes nothing new
    n = len(fake.requests)
    r2 = Runner(c, xcfg, out, log=lambda *a: None)
    asyncio.run(r2.run_compactions([sessions["s006"]], the_cells, [1, 2], 2))
    assert len(fake.requests) == n and not r2.written


def test_length_control_condenses_a_long_summary(tmp_path, xcfg, sessions):
    # too long: the model shortens its own summary; only the summary is sent, not the history
    fake = FakeProvider(ledger_words=300, control_words=900)
    out = tmp_path / "exp"
    out.mkdir()
    r = Runner(client(tmp_path, fake), xcfg, out, log=lambda *a: None)
    asyncio.run(r.run_compactions([sessions["s006"]], [(HAIKU, "ledger"),
                                                       (HAIKU, "length_control")], [1], 1))
    assert not r.failures
    lc = json.loads(compaction_path(out, HAIKU, "length_control", "s006", 1).read_text())
    m = lc["rounds"][0]["length_match"]
    assert m["within"] and [x["method"] for x in m["tries"]] == ["first", "condense"]
    cond = [q for q in fake.requests if "Rewrite it to that length" in
            _plain(q["messages"])[-1]["content"]]
    assert len(cond) == 1 and len(cond[0]["messages"]) == 2
    assert "short short" in _plain(cond[0]["messages"])[-1]["content"]
    assert not any("Rewrite it so that" in _plain(q["messages"])[-1]["content"]
                   for q in fake.requests)


def test_length_control_adjusts_the_number_asked_for(tmp_path, xcfg, sessions):
    # a model that always writes 25% more than asked: the second request asks for less
    fake = FakeProvider(ledger_words=300, control_words=900, condense_factor=1.25)
    out = tmp_path / "exp"
    out.mkdir()
    r = Runner(client(tmp_path, fake), xcfg, out, log=lambda *a: None)
    asyncio.run(r.run_compactions([sessions["s006"]], [(HAIKU, "ledger"),
                                                       (HAIKU, "length_control")], [1], 1))
    m = json.loads(compaction_path(out, HAIKU, "length_control", "s006", 1).read_text()
                   )["rounds"][0]["length_match"]
    assert [x["asked"] for x in m["tries"]] == [300, 300, 240]
    assert [x["words"] for x in m["tries"]] == [900, 375, 300] and m["within"]


def test_length_control_without_ledger_is_skipped(tmp_path, xcfg, sessions):
    fake = FakeProvider()
    out = tmp_path / "exp"
    out.mkdir()
    r = Runner(client(tmp_path, fake), xcfg, out, log=lambda *a: None)
    asyncio.run(r.run_compactions([sessions["s006"]], [(HAIKU, "length_control")], [1], 1))
    assert not fake.requests and len(r.failures) == 1 and not r.written


def test_failures_are_logged_and_fatal_codes_stop(tmp_path, xcfg, sessions):
    fake = FakeProvider(fail_models={LUNA}, fail_code=400)
    out = tmp_path / "exp"
    out.mkdir()
    r = Runner(client(tmp_path, fake), xcfg, out, log=lambda *a: None)
    asyncio.run(r.run_compactions([sessions["s006"]], [(LUNA, "generic"), (HAIKU, "generic")],
                                  [1], 1))
    assert len(r.failures) == 1 and len(r.written) == 1 and r.stopped is None
    assert (out / "failures.jsonl").exists()
    fake2 = FakeProvider(fail_models={LUNA}, fail_code=402)
    out2 = tmp_path / "exp2"
    out2.mkdir()
    r2 = Runner(client(tmp_path / "b", fake2), xcfg, out2, log=lambda *a: None)
    asyncio.run(r2.run_compactions([sessions["s006"]], [(LUNA, "generic")], [1], 1))
    assert r2.stopped and "(402)" in r2.stopped


# ---------------------------------------------------------------------------
# Reader
# ---------------------------------------------------------------------------

def test_probes_per_round(xcfg, sessions):
    s = sessions["s001"]
    p1, p2 = ex.probes_for(xcfg, s, 1), ex.probes_for(xcfg, s, 2)
    assert len(p1) == 10 and len(p2) == 14 and len(ex.probes_for(xcfg, s, 3)) == 14
    assert [p["id"] for p in p2] == list(range(1, 15))
    assert p1 == ex.probes_for(xcfg, s, 1)  # fixed order
    order = [p["chain_id"] for p in p1]
    assert order != sorted(order)  # shuffled


def test_reader_context_has_no_conversation_turns(xcfg, sessions):
    s = sessions["s001"]
    probes = ex.probes_for(xcfg, s, 1)
    msgs = ex.reader_messages(xcfg, probes, summary="THE SUMMARY")
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "user", "assistant",
                                         "user", "assistant", "user"]
    assert "THE SUMMARY" in msgs[1]["content"]
    assert msgs[3:7] == xcfg["_texts"]["reader_filler"]
    assert all(p["question"] in msgs[-1]["content"] for p in probes)
    convo = {m["content"] for seg in s["segments"] for m in seg["messages"]}
    assert not any(m["content"] in convo for m in msgs)
    empty = ex.reader_messages(xcfg, probes, summary="  ")
    assert "(No summary is available.)" in empty[1]["content"]


def test_retention_order_follows_each_tool(xcfg, sessions):
    s = sessions["s001"]
    probes = ex.probes_for(xcfg, s, 1)
    kept, first = ex.retained_messages(xcfg, s, 1, "codex_cli")
    assert first and kept and all(m["role"] == "user" for m in kept)
    codex = ex.reader_messages(xcfg, probes, summary="SUM", retained=kept, retained_first=True)
    assert codex[1]["content"].startswith(kept[0]["content"])
    assert codex[1]["content"].rstrip().endswith("SUM")
    kept_g, first_g = ex.retained_messages(xcfg, s, 1, "gemini_cli")
    seg = ex.segment_messages(s, 1)
    assert not first_g and kept_g == seg[-len(kept_g):] and kept_g[0]["role"] == "user"
    share = sum(len(m["content"]) for m in kept_g) / sum(len(m["content"]) for m in seg)
    assert 0.25 < share < 0.4
    gem = ex.reader_messages(xcfg, probes, summary="SUM", retained=kept_g)
    assert "SUM" in gem[1]["content"] and gem[2]["content"] == xcfg["reader"]["summary_ack"]
    assert ex.retained_messages(xcfg, s, 1, "generic") == ([], False)


def test_parse_answers():
    assert ex.parse_answers('```json\n{"answers": [{"id": 1, "answer": "9 pm"}, '
                            '{"id": 2, "answer": "I don\'t know"}]}\n```', 2) == \
        {1: "9 pm", 2: "I don't know"}
    assert ex.parse_answers("1. blue\n2) green\n7. out of range", 2) == {1: "blue", 2: "green"}
    assert ex.parse_answers("", 3) == {}


def test_reader_and_baselines_run(tmp_path, xcfg, sessions):
    fake = FakeProvider()
    c = client(tmp_path, fake)
    s = sessions["s001"]
    comp = asyncio.run(ex.run_chain(c, xcfg, s, LUNA, "codex_cli", 1))
    st = ex.reader_settings(xcfg)
    assert st == {"model": "z-ai/glm-5.3-flash", "temperature": 0,
                  "reasoning": {"effort": "low"}, "max_tokens": xcfg["reader"]["max_tokens"],
                  "routing": {"provider": {"only": [xcfg["reader"]["provider"]],
                                           "allow_fallbacks": False}}}
    res = asyncio.run(ex.run_reader(c, xcfg, s, comp, st))
    assert [len(r["answers"]) for r in res["rounds"]] == [10, 14, 14]
    assert all(a["answer"] == "I don't know" for r in res["rounds"] for a in r["answers"])
    single = asyncio.run(ex.run_reader(c, xcfg, s, comp, st, mode="single"))
    assert [len(r["calls"]) for r in single["rounds"]] == [10, 14, 14]
    full = asyncio.run(ex.run_baseline(c, xcfg, s, st, "full_history"))
    req = fake.requests[-1]
    assert req["temperature"] == 0 and req["response_format"] == {"type": "json_object"}
    assert len(full["rounds"]) == 3
    n_full = sum(len(m["content"]) for m in _plain(req["messages"]))
    assert n_full > sum(len(m["content"]) for m in ex.history_until(s, 3))
    self_st = ex.reader_settings(xcfg, LUNA, {LUNA: {"supported_parameters": ["max_tokens"]}})
    assert self_st["temperature"] is None and self_st["reasoning"] == {"effort": "none"}


# ---------------------------------------------------------------------------
# Cost estimate
# ---------------------------------------------------------------------------

def test_estimate_shapes(xcfg, sessions):
    from stale.estimate import Price, estimate, summarize

    prices = {m["id"]: Price(1e-6, 4e-6, 1e-7, 1.25e-6) for m in ex.all_models(xcfg)}
    prices[xcfg["reader"]["id"]] = Price(1e-7, 3e-7)
    prices[xcfg["estimate"]["judge_price_model"]] = Price(2e-7, 6e-7)
    ss = list(sessions.values())
    full = summarize(estimate(xcfg, ss, prices))
    budget = summarize(estimate(xcfg, ss, prices, plan="budget"))
    nocache = summarize(estimate(xcfg, ss, prices, hit_rate=0))
    assert budget["flagship_usd"] == 0 and budget["total_usd"] < full["total_usd"]
    assert full["total_usd"] < full["total_usd_no_cache"]
    assert nocache["main_usd"] >= full["main_usd"]
    e = estimate(xcfg, ss, prices)
    calls = {(r["model"], r["prompt"]): r["calls"] for r in e.rows}
    assert calls[(HAIKU, "gemini_cli")] == 2 * calls[(HAIKU, "generic")]
    assert len(e.rows) == 5 * 7 + 1  # budget plan: one flagship
    draft = [x for x in e.extras if x["item"].startswith("Gemini CLI first drafts")]
    assert len(draft) == 1 and draft[0]["usd"] > 0
    no_expl = estimate(xcfg, ss, prices, include_exploratory=False)
    assert not any(x["item"].startswith("Gemini CLI first drafts") for x in no_expl.extras)


def test_long_prompt_price_tier(xcfg, sessions):
    import copy

    from stale.estimate import Price, estimate

    xcfg = copy.deepcopy(xcfg)
    xcfg["estimate"]["tokenizer_factor"] = {"anthropic": 1.0}
    tier = Price(5e-6, 25e-6)
    prices = {m["id"]: Price(1e-6, 5e-6) for m in ex.all_models(xcfg)}
    prices[xcfg["reader"]["id"]] = Price(1e-7, 3e-7)
    prices[xcfg["estimate"]["judge_price_model"]] = Price(2e-7, 6e-7)
    ss = [sessions["s006"]]  # 20K-token session: round 1 is about 20K tokens
    cell = [(HAIKU, "generic")]
    base = estimate(xcfg, ss, prices, the_cells=cell, replicates=3, hit_rate=0,
                    extras=False).rows[0]
    prices[HAIKU] = Price(1e-6, 5e-6, tiers=((18_500, tier),))  # only round 1 crosses it
    high = estimate(xcfg, ss, prices, the_cells=cell, replicates=3, hit_rate=0,
                    extras=False).rows[0]
    assert base["long_prompt_calls"] == 0 and high["long_prompt_calls"] == 3  # round 1 x 3 reps
    assert high["compaction_usd"] > 2 * base["compaction_usd"]


def test_fixed_provider_and_flex_tier_are_sent(tmp_path, xcfg, sessions):
    fake = FakeProvider()
    asyncio.run(ex.run_chain(client(tmp_path, fake), xcfg, sessions["s006"], LUNA, "generic", 1,
                             rounds=1))
    eb = fake.requests[0]["extra_body"]
    assert eb["provider"] == {"only": ["openai"], "allow_fallbacks": False}
    assert eb["service_tier"] == "flex" and eb["reasoning"] == {"effort": "none"}
    fake2 = FakeProvider()
    asyncio.run(ex.run_chain(client(tmp_path / "h", fake2), xcfg, sessions["s006"], HAIKU,
                             "generic", 1, rounds=1))
    assert "service_tier" not in fake2.requests[0]["extra_body"]


def test_exploratory_prompt_runs_one_replicate(tmp_path, xcfg, sessions):
    fake = FakeProvider()
    out = tmp_path / "exp"
    out.mkdir()
    r = Runner(client(tmp_path, fake), xcfg, out, log=lambda *a: None)
    asyncio.run(r.run_compactions([sessions["s006"]], [(HAIKU, "generic"),
                                                      (HAIKU, "instruction_only")],
                                  [1, 2, 3], 1))
    names = sorted(x.split()[-2] + x.split()[-1] for x in r.written)
    assert names == ["genericrep1", "genericrep2", "genericrep3", "instruction_onlyrep1"]


def test_plan_parts(xcfg):
    parts = ex.plan_parts(xcfg)
    # Step 7 plan (item 24): the core models' exploratory prompt runs on the extension sessions
    assert len(parts["core"]) == 4 * 6
    assert {p for _, p in parts["core_exploratory"]} == {"instruction_only"}
    assert len(parts["core_exploratory"]) == 4
    assert {p for _, p in parts["stability"]} == {"generic", "ledger"}
    assert ex.stability_replicates(xcfg) == 3 and xcfg["replicates"] == 1
    no_x = ex.plan_parts(xcfg, include_exploratory=False)
    assert not no_x["core_exploratory"] and len(no_x["extension"]) == 6 + 1
    # budget plan (2026-12-11): Gemini 3.5 Flash-Lite on every prompt, one flagship
    assert ("google/gemini-3.5-flash-lite", "gemini_cli") in parts["extension"]
    assert ("openai/gpt-6.2-sol", "codex_cli") in parts["extension"]
    assert len(parts["extension"]) == 7 + 1
    assert len(xcfg["plan"]["extension_sessions"]) == 16


def test_version_guard(xcfg):
    raw = {HAIKU: {"canonical_slug": "anthropic/claude-haiku-5.5-20261007"},
           LUNA: {"canonical_slug": "openai/gpt-6-luna-20270101"}}
    probs = ex.version_problems(xcfg, raw, [HAIKU, LUNA, "z-ai/glm-5.3-flash"])
    assert len(probs) == 1 and "gpt-6-luna-20270101" in probs[0]


def test_exploratory_sessions(xcfg):
    ext = xcfg["plan"]["extension_sessions"]
    ss = [{"session_id": ext[0], "split": "test"}, {"session_id": "s000", "split": "test"},
          {"session_id": "s001", "split": "dev"}]
    kept = [s["session_id"] for s in ex.exploratory_sessions(xcfg, ss)]
    assert kept == [ext[0], "s001"]  # development sessions are never limited


def test_dropped_chains():
    rec = {"session_id": "s006", "rounds": [
        {"round": 1, "labels": {"c00": {"label": "D"}, "c01": {"label": "C"}}},
        {"round": 2, "labels": {"c00": {"label": "S"}, "o10": {"label": "D"}}},
        {"round": 3, "labels": {}}]}
    assert ex.dropped_chains(rec) == {1: {"s006_c00"}, 2: {"s006_o10"}, 3: set()}


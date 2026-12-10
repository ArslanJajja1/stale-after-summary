"""Batch API path: collect, send once, wait, save to the cache, write (fake API, no network)."""
import asyncio
import gzip
import json
import re

import httpx
import pytest

from stale import experiment as ex
from stale.batch import BatchError, BatchRunner, Collector, batch_body, job_tag
from stale.estimate import Price
from stale.runner import Runner, collect_batch_calls, write_from_cache

from conftest import ROOT

PRICE = Price(0.023e-6, 0.068e-6)


@pytest.fixture(scope="module")
def xcfg():
    return ex.load_experiment()


@pytest.fixture(scope="module")
def session():
    plain = ROOT / "data" / "sessions" / "s006.json"
    if plain.exists():
        return json.loads(plain.read_text(encoding="utf-8"))
    with gzip.open(ROOT / "data" / "sessions" / "s006.json.gz", "rt", encoding="utf-8") as f:
        return json.load(f)


class FakeBatchAPI:
    """In-memory stand-in for OpenRouter's /batches endpoints."""

    def __init__(self, polls_until_done=2, fail_rows=(), results_inline=False, fail_post=None,
                 fail_batch=False):
        self.fail_batch = fail_batch
        self.batches = {}
        self.posts = 0
        self.polls_until_done = polls_until_done
        self.fail_rows = set(fail_rows)
        self.results_inline = results_inline
        self.fail_post = fail_post

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and path.endswith("/batches"):
            self.posts += 1
            if self.fail_post:
                return httpx.Response(self.fail_post, json={"error": {"message": "nope"}})
            raw = request.content.decode()
            assert raw.index('"endpoint"') < raw.index('"requests"')  # keys before requests
            body = json.loads(raw)
            bid = f"batch_{len(self.batches) + 1}"
            self.batches[bid] = {"req": body, "polls": 0}
            return httpx.Response(202, json={"id": bid, "status": "validating",
                                             "provider": "FakeHost", "created_at": 1})
        m = re.search(r"/batches/([^/]+)(/results)?$", path)
        b = self.batches[m.group(1)]
        rows = []
        for i, line in enumerate(b["req"]["requests"]):
            if line["custom_id"] in self.fail_rows:
                rows.append({"custom_id": line["custom_id"], "response": None,
                             "error": {"type": "x", "message": "row failed"}})
                continue
            msgs = line["body"]["messages"]
            n = len(re.findall(r"^\d+\. ", msgs[-1]["content"], flags=re.M))
            content = json.dumps({"answers": [{"id": k + 1, "answer": "I don't know"}
                                              for k in range(n)]})
            rows.append({"custom_id": line["custom_id"], "error": None, "response": {
                "status_code": 200, "body": {
                    "id": f"gen-batch-{i}", "model": b["req"]["model"], "provider": "FakeHost",
                    "choices": [{"message": {"role": "assistant", "content": content},
                                 "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 1000, "completion_tokens": 100}}}})
        if m.group(2):
            if self.fail_batch:
                return httpx.Response(404, json={"error": {"message": "no results"}})
            return httpx.Response(200, json={"data": rows, "next_cursor": None})
        b["polls"] += 1
        if self.fail_batch:
            return httpx.Response(200, json={
                "id": m.group(1), "status": "failed", "provider": "FakeHost", "results": None,
                "request_counts": {"total": len(rows), "completed": 0, "failed": 0},
                "usage": None, "error": {"message": "Failed to submit batch to provider."}})
        done = b["polls"] > self.polls_until_done
        out = {"id": m.group(1), "status": "completed" if done else "in_progress",
               "provider": "FakeHost", "request_counts": {"total": len(rows), "completed": 0},
               "usage": {"cost": 0.000123} if done else None}
        if done and self.results_inline:
            out["results"] = rows
        return httpx.Response(200, json=out)


def make_runner(tmp_path, api):
    http = httpx.Client(base_url="https://fake.invalid/api/v1",
                        transport=httpx.MockTransport(api.handler))
    return BatchRunner(tmp_path / "runs", http=http, sleep=lambda s: None, log=lambda *a: None)


def reader_jobs(xcfg, session, kind="no_history"):
    async def jobs(r: Runner):
        await r.run_baselines([session], ex.reader_settings(xcfg), kind, "batched")
    return jobs


def test_batch_body_moves_routing_to_the_batch():
    req = {"model": "m", "messages": [], "max_tokens": 5, "extra_body": {
        "usage": {"include": True}, "reasoning": {"effort": "low"},
        "provider": {"only": ["x"]}, "service_tier": "flex"}}
    b = batch_body(req)
    assert "model" not in b and "provider" not in b and "service_tier" not in b
    assert b["reasoning"] == {"effort": "low"} and b["max_tokens"] == 5


@pytest.mark.parametrize("inline", [False, True])
def test_reader_batch_flow_end_to_end(tmp_path, xcfg, session, inline):
    api = FakeBatchAPI(results_inline=inline)
    runs, out = tmp_path / "runs", tmp_path / "exp"
    jobs = reader_jobs(xcfg, session)
    pending = collect_batch_calls(xcfg, out, runs, jobs, log=lambda *a: None)
    assert len(pending) == 3 and not (out / "baselines").exists()  # nothing written in pass 1
    br = make_runner(tmp_path, api)
    ledgers = br.run("reader_test", xcfg["reader"]["id"], pending, "fakehost", PRICE, 1.0)
    assert api.posts == 1 and ledgers[0]["saved"] == 3 and ledgers[0]["provider"] == "FakeHost"
    assert ledgers[0]["cost_reported_for_batch"] == 0.000123
    r = write_from_cache(xcfg, out, runs, jobs, log=lambda *a: None)
    assert len(r.written) == 1 and not r.failures
    res = json.loads(next((out / "baselines").rglob("s006.json")).read_text())
    assert all(a["answer"] == "I don't know" for rd in res["rounds"] for a in rd["answers"])
    assert res["rounds"][0]["calls"][0]["mode"] == "batch"
    # every saved answer has a cost from its tokens and the batch price
    rec = json.loads(next((runs / "cache").rglob("*.json")).read_text())
    assert rec["cost_usd"] == pytest.approx(1000 * PRICE.inp + 100 * PRICE.out)
    # running the whole job again sends nothing
    assert collect_batch_calls(xcfg, out, runs, jobs, log=lambda *a: None) == []
    assert br.run("reader_test", xcfg["reader"]["id"], [], None, PRICE, 1.0) == []
    assert api.posts == 1


def test_crash_after_send_never_sends_twice(tmp_path, xcfg, session):
    api = FakeBatchAPI(polls_until_done=10**9)  # never finishes during the first run
    runs, out = tmp_path / "runs", tmp_path / "exp"
    jobs = reader_jobs(xcfg, session)
    pending = collect_batch_calls(xcfg, out, runs, jobs, log=lambda *a: None)
    br = make_runner(tmp_path, api)
    calls = {"n": 0}

    def give_up(_):  # the script is stopped while waiting
        calls["n"] += 1
        if calls["n"] > 3:
            raise KeyboardInterrupt

    br.sleep = give_up
    with pytest.raises(KeyboardInterrupt):
        br.run("reader_test", xcfg["reader"]["id"], pending, None, PRICE, 1.0)
    assert api.posts == 1
    api.polls_until_done = 0  # it finishes while the script is not running
    br2 = make_runner(tmp_path, api)
    pending2 = collect_batch_calls(xcfg, out, runs, jobs, log=lambda *a: None)
    ledgers = br2.run("reader_test", xcfg["reader"]["id"], pending2, None, PRICE, 1.0)
    assert api.posts == 1 and ledgers[0]["saved"] == 3


def test_unclear_send_is_not_repeated(tmp_path, xcfg, session):
    def broken(request):
        raise httpx.ConnectTimeout("timeout")

    runs, out = tmp_path / "runs", tmp_path / "exp"
    pending = collect_batch_calls(xcfg, out, runs, reader_jobs(xcfg, session),
                                  log=lambda *a: None)
    br = BatchRunner(runs, http=httpx.Client(base_url="https://x.invalid",
                                             transport=httpx.MockTransport(broken)),
                     sleep=lambda s: None, log=lambda *a: None)
    with pytest.raises(BatchError, match="NOT sent again"):
        br.run("reader_test", "z-ai/glm-5.3-flash", pending, None, PRICE, 1.0)
    api = FakeBatchAPI()
    with pytest.raises(BatchError, match="without a clear answer"):
        make_runner(tmp_path, api).run("reader_test", "z-ai/glm-5.3-flash", pending, None,
                                       PRICE, 1.0)
    assert api.posts == 0


def test_refused_batch_can_be_sent_again(tmp_path, xcfg, session):
    runs, out = tmp_path / "runs", tmp_path / "exp"
    pending = collect_batch_calls(xcfg, out, runs, reader_jobs(xcfg, session),
                                  log=lambda *a: None)
    api = FakeBatchAPI(fail_post=400)
    with pytest.raises(BatchError, match="refused"):
        make_runner(tmp_path, api).run("reader_test", "m", pending, None, PRICE, 1.0)
    api.fail_post = None
    ledgers = make_runner(tmp_path, api).run("reader_test", "m", pending, None, PRICE, 1.0)
    assert api.posts == 2 and ledgers[0]["saved"] == 3


def test_failed_rows_are_reported_and_sent_again_next_time(tmp_path, xcfg, session):
    runs, out = tmp_path / "runs", tmp_path / "exp"
    jobs = reader_jobs(xcfg, session)
    pending = collect_batch_calls(xcfg, out, runs, jobs, log=lambda *a: None)
    bad = pending[0]["hash"]
    api = FakeBatchAPI(fail_rows={bad})
    led = make_runner(tmp_path, api).run("reader_test", "m", pending, None, PRICE, 1.0)
    assert led[0]["saved"] == 2 and led[0]["failed_rows"] == 1
    r = write_from_cache(xcfg, out, runs, jobs, log=lambda *a: None)
    assert len(r.failures) == 1 and not r.written  # the session needs all three rounds
    again = collect_batch_calls(xcfg, out, runs, jobs, log=lambda *a: None)
    assert [it["hash"] for it in again] == [bad]
    api.fail_rows = set()
    make_runner(tmp_path, api).run("reader_test", "m", again, None, PRICE, 1.0)
    assert len(write_from_cache(xcfg, out, runs, jobs, log=lambda *a: None).written) == 1


def test_cap_is_checked_before_sending(tmp_path, xcfg, session):
    runs, out = tmp_path / "runs", tmp_path / "exp"
    pending = collect_batch_calls(xcfg, out, runs, reader_jobs(xcfg, session, "full_history"),
                                  log=lambda *a: None)
    api = FakeBatchAPI()
    with pytest.raises(BatchError, match="Spending cap"):
        make_runner(tmp_path, api).run("reader_test", "m", pending, None,
                                       Price(1e-3, 1e-3), 0.01)
    assert api.posts == 0


def test_collector_uses_the_same_hash_as_normal_calls(tmp_path):
    from stale.llm import OpenRouterClient, Prices

    c = Collector(tmp_path)
    args = dict(max_tokens=10, temperature=0, json_mode=True,
                extra_body={"reasoning": {"effort": "low"}}, salt="x")
    asyncio.run(c.chat("m/x", [{"role": "user", "content": "hi"}], "p", **args))
    h = next(iter(c.pending))

    class Fake:
        def __init__(self):
            self.chat = type("C", (), {})()
            self.chat.completions = self

        async def create(self, **kw):
            return type("R", (), {"model_dump": lambda self: {
                "choices": [{"message": {"content": "ok"}}], "usage": {"cost": 0.0}}})()

    oc = OpenRouterClient(runs_dir=tmp_path / "o", prices={"m/x": Prices.per_million(1, 1)},
                          client=Fake())
    rec = asyncio.run(oc.chat("m/x", [{"role": "user", "content": "hi"}], "p", **args))
    assert rec["request_hash"] == h


def test_job_tag_is_stable():
    assert job_tag("p", "a/b", ["2", "1"]) == job_tag("p", "a/b", ["1", "2"])


def test_failed_batch_can_be_sent_again(tmp_path, xcfg, session):
    runs, out = tmp_path / "runs", tmp_path / "exp"
    jobs = reader_jobs(xcfg, session)
    pending = collect_batch_calls(xcfg, out, runs, jobs, log=lambda *a: None)
    api = FakeBatchAPI(fail_batch=True)
    led = make_runner(tmp_path, api).run("reader_test", "m", pending, None, PRICE, 1.0)
    assert led[0]["status"] == "failed" and led[0]["saved"] == 0
    assert led[0]["batch_error"] == {"message": "Failed to submit batch to provider."}
    api.fail_batch = False
    again = collect_batch_calls(xcfg, out, runs, jobs, log=lambda *a: None)
    led2 = make_runner(tmp_path, api).run("reader_test", "m", again, None, PRICE, 1.0)
    assert api.posts == 2 and led2[0]["saved"] == 3
    assert len(write_from_cache(xcfg, out, runs, jobs, log=lambda *a: None).written) == 1


def test_usage_switch_is_not_sent_to_batch_hosts():
    req = {"model": "m", "messages": [], "max_tokens": 5,
           "extra_body": {"usage": {"include": True}, "reasoning": {"effort": "low"}}}
    assert "usage" not in batch_body(req)

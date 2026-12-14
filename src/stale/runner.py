"""Scheduling for the compaction and reader runs.

* Work is grouped by (session, compactor model). Within a group, round 1 of one chain per
  layout is run first, so its prefix is in the provider's cache before the other prompts and
  replicates send the same prefix.
* The length-matched control waits for the ledger summary of the same session, model,
  replicate and round.
* A chain is written to disk only when all its rounds are done. Every call is cached under
  runs/cache, so an interrupted run resumes without paying again.
* A failed chain is logged and the run continues (pre-registration 10), unless the problem is
  the key, the credit or the spending cap, or failures keep happening.
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

from .experiment import prompt_replicates, run_baseline, run_chain, run_reader
from .llm import BudgetExceeded

FATAL_CODES = ("(401)", "(402)", "(403)")


def slug(model: str) -> str:
    return model.replace("/", "__").replace(":", "_")


def compaction_path(out: Path, model: str, prompt: str, sid: str, rep: int) -> Path:
    return out / "compactions" / slug(model) / prompt / f"{sid}_rep{rep}.json"


def reader_path(out: Path, condition: str, mode: str, reader: str, model: str, prompt: str,
                sid: str, rep: int) -> Path:
    return (out / "reader" / f"{condition}_{mode}" / slug(reader) / slug(model) / prompt /
            f"{sid}_rep{rep}.json")


def baseline_path(out: Path, kind: str, mode: str, reader: str, sid: str) -> Path:
    return out / "baselines" / f"{kind}_{mode}" / slug(reader) / f"{sid}.json"


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def read_json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


class Limited:
    """Wraps the API client so that at most `n` calls run at the same time."""

    def __init__(self, client, n: int):
        self.client = client
        self.sem = asyncio.Semaphore(n)

    async def chat(self, *args, **kwargs):
        async with self.sem:
            return await self.client.chat(*args, **kwargs)


class Stop(Exception):
    pass


class Runner:
    def __init__(self, client, cfg: dict, out: Path, concurrency: int = 16,
                 max_failures: int = 10, log=print):
        self.api = client
        self.client = Limited(client, concurrency)
        self.cfg = cfg
        self.out = Path(out)
        self.max_failures = max_failures
        self.log = log
        self.failures: list[dict] = []
        self.written: list[str] = []
        self.stopped: str | None = None
        self.write = True  # False while only collecting calls for a batch

    # -- failure handling ---------------------------------------------------------------
    def _failed(self, what: str, exc: Exception) -> None:
        msg = f"{type(exc).__name__}: {exc}"
        self.failures.append({"item": what, "error": msg[:2000],
                              "time": time.strftime("%Y-%m-%dT%H:%M:%S")})
        self.log(f"  FAILED {what}: {msg[:200]}")
        self.out.mkdir(parents=True, exist_ok=True)
        with (self.out / "failures.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(self.failures[-1]) + "\n")
        if isinstance(exc, BudgetExceeded):
            self.stopped = msg
        elif any(c in msg for c in FATAL_CODES):
            self.stopped = msg
        elif len(self.failures) >= self.max_failures:
            self.stopped = f"{len(self.failures)} failures; stopping to check what is wrong"

    # -- compaction -----------------------------------------------------------------------
    async def compaction_group(self, session: dict, model: str, prompts: list[str],
                               replicates: list[int], rounds: int, overwrite: bool) -> None:
        """All chains of one session and one model."""
        sid = session["session_id"]
        todo = [(p, r) for p in prompts for r in replicates
                if r <= prompt_replicates(self.cfg, p, max(replicates))
                and (overwrite or not compaction_path(self.out, model, p, sid, r).exists())]
        if not todo or self.stopped:
            return
        loop = asyncio.get_running_loop()
        ledger_rounds: dict[tuple[int, int], asyncio.Future] = {}

        def ledger_future(rep: int, k: int) -> asyncio.Future:
            if (rep, k) not in ledger_rounds:
                ledger_rounds[(rep, k)] = loop.create_future()
            return ledger_rounds[(rep, k)]

        # ledger summaries already on disk (from an earlier run; not when redoing them)
        redo_ledger = overwrite and "ledger" in prompts
        for r in replicates:
            path = compaction_path(self.out, model, "ledger", sid, r)
            if path.exists() and not redo_ledger:
                for rd in read_json(path)["rounds"]:
                    ledger_future(r, rd["round"]).set_result(rd["words"])
        needs_ledger = any(self.cfg["prompts"][p].get("matched_to") for p, _ in todo)
        if needs_ledger and "ledger" not in prompts:
            missing = [r for r in replicates if not ledger_future(r, 1).done()]
            if missing:
                self._failed(f"{sid} {model} length_control",
                             RuntimeError("needs the ledger summaries: run the ledger prompt "
                                          "for the same sessions and models first"))
                todo = [(p, r) for p, r in todo if not self.cfg["prompts"][p].get("matched_to")]

        async def one(prompt: str, rep: int) -> None:
            if self.stopped:
                return
            is_ledger = prompt == "ledger"

            async def words(k: int) -> int:
                return await ledger_future(rep, k)

            def hand_over(rd: dict) -> None:  # ledger length -> length-matched control
                f = ledger_future(rep, rd["round"])
                if not f.done():
                    f.set_result(rd["words"])

            try:
                chain = await run_chain(self.client, self.cfg, session, model, prompt, rep,
                                        ledger_words=words, rounds=rounds,
                                        on_round=hand_over if is_ledger else None)
            except Exception as exc:  # noqa: BLE001 - log it and keep going
                if is_ledger:
                    for k in range(1, rounds + 1):
                        f = ledger_future(rep, k)
                        if not f.done():
                            f.set_exception(RuntimeError("the ledger chain failed"))
                self._failed(f"{sid} {model} {prompt} rep{rep}", exc)
                return
            if self.write:
                write_json(compaction_path(self.out, model, prompt, sid, rep), chain)
                self.written.append(f"{sid} {model} {prompt} rep{rep}")

        # Warm the cache: round 1 of the first chain of each layout goes first.
        firsts, seen = [], set()
        for p, r in todo:
            layout = self.cfg["prompts"][p]["layout"]
            if layout not in seen and not self.cfg["prompts"][p].get("matched_to"):
                seen.add(layout)
                firsts.append((p, r))
        if firsts:
            await asyncio.gather(*(self._warm(session, model, p, r) for p, r in firsts))
        await asyncio.gather(*(one(p, r) for p, r in todo))
        for f in ledger_rounds.values():  # silence "exception never retrieved"
            if f.done() and not f.cancelled():
                f.exception()

    async def _warm(self, session: dict, model: str, prompt: str, rep: int) -> None:
        from .experiment import compaction_round

        try:  # the same call is made again inside the chain and then comes from runs/cache
            await compaction_round(self.client, self.cfg, session, model, prompt, rep, 1, None)
        except Exception:  # noqa: BLE001 - the chain itself will report the failure
            pass

    async def run_compactions(self, sessions: list[dict], cells: list[tuple[str, str]],
                              replicates: list[int], rounds: int, overwrite: bool = False,
                              groups_at_once: int = 3) -> None:
        by_model: dict[str, list[str]] = {}
        for m, p in cells:
            by_model.setdefault(m, []).append(p)
        groups = [(s, m, ps) for s in sessions for m, ps in by_model.items()]
        sem = asyncio.Semaphore(groups_at_once)
        done = 0

        async def run(g):
            nonlocal done
            async with sem:
                if self.stopped:
                    return
                s, m, ps = g
                t0 = time.time()
                await self.compaction_group(s, m, ps, replicates, rounds, overwrite)
                done += 1
                self.log(f"  [{done}/{len(groups)}] {s['session_id']} {m}: "
                         f"{time.time() - t0:.0f}s, spent so far ${self.spent():.4f}")

        await asyncio.gather(*(run(g) for g in groups))

    # -- reader ---------------------------------------------------------------------------
    async def run_readers(self, sessions: dict[str, dict], comp_files: list[Path],
                          settings: dict, condition: str, mode: str,
                          overwrite: bool = False, select=None) -> None:
        """select(comp) -> {round: chain ids} limits the probes (H5 self-reading)."""
        async def one(path: Path):
            if self.stopped:
                return
            comp = read_json(path)
            out = reader_path(self.out, condition, mode, settings["model"], comp["model"],
                              comp["prompt"], comp["session_id"], comp["replicate"])
            if out.exists() and not overwrite:
                return
            try:
                res = await run_reader(self.client, self.cfg, sessions[comp["session_id"]], comp,
                                       settings, condition=condition, mode=mode,
                                       only=select(comp) if select else None)
            except Exception as exc:  # noqa: BLE001
                self._failed(f"reader {path.name} {comp['model']} {comp['prompt']}", exc)
                return
            if self.write:
                write_json(out, res)
                self.written.append(str(out))

        await asyncio.gather(*(one(p) for p in comp_files))

    async def run_baselines(self, sessions: list[dict], settings: dict, kind: str, mode: str,
                            overwrite: bool = False) -> None:
        async def one(s):
            if self.stopped:
                return
            out = baseline_path(self.out, kind, mode, settings["model"], s["session_id"])
            if out.exists() and not overwrite:
                return
            try:
                res = await run_baseline(self.client, self.cfg, s, settings, kind, mode=mode)
            except Exception as exc:  # noqa: BLE001
                self._failed(f"baseline {kind} {s['session_id']}", exc)
                return
            if self.write:
                write_json(out, res)
                self.written.append(str(out))

        await asyncio.gather(*(one(s) for s in sessions))

    def spent(self) -> float:
        spend = getattr(self.api, "spend", None)
        return spend.spent if spend is not None else 0.0


def cache_report(out: Path, models: list[str] | None = None) -> list[dict]:
    """Per model: how much input was served from the provider's cache (from saved chains)."""
    rows: dict[str, dict] = {}
    for path in (Path(out) / "compactions").rglob("*.json"):
        c = read_json(path)
        if models and c["model"] not in models:
            continue
        r = rows.setdefault(c["model"], {"model": c["model"], "calls": 0, "prompt_tokens": 0,
                                         "cached_tokens": 0, "cost_usd": 0.0,
                                         "round1_prompt_tokens": 0, "round1_cached_tokens": 0})
        for rd in c["rounds"]:
            for call in rd["calls"]:
                r["calls"] += 1
                r["prompt_tokens"] += call.get("prompt_tokens") or 0
                r["cached_tokens"] += call.get("cached_tokens") or 0
                r["cost_usd"] += call.get("cost_usd") or 0.0
                if rd["round"] == 1:
                    r["round1_prompt_tokens"] += call.get("prompt_tokens") or 0
                    r["round1_cached_tokens"] += call.get("cached_tokens") or 0
    for r in rows.values():
        r["cached_share"] = r["cached_tokens"] / r["prompt_tokens"] if r["prompt_tokens"] else 0.0
        r["round1_cached_share"] = (r["round1_cached_tokens"] / r["round1_prompt_tokens"]
                                    if r["round1_prompt_tokens"] else 0.0)
    return sorted(rows.values(), key=lambda r: r["model"])


def quality_report(out: Path, models: list[str] | None = None) -> dict:
    """Counts of summaries that need a look: empty, cut off, or with leftover thinking text."""
    rep = {"summaries": 0, "empty": [], "cut_off": [], "think_tags": [], "length_missed": [],
           "words": {}, "reasoning_tokens": {}, "served_by": {}}
    for path in (Path(out) / "compactions").rglob("*.json"):
        c = read_json(path)
        if models and c["model"] not in models:
            continue
        for rd in c["rounds"]:
            name = f"{c['session_id']} {c['model']} {c['prompt']} rep{c['replicate']} " \
                   f"round{rd['round']}"
            rep["summaries"] += 1
            if not rd["summary"].strip():
                rep["empty"].append(name)
            if any(call.get("finish_reason") == "length" for call in rd["calls"]):
                rep["cut_off"].append(name)
            if "<think>" in rd["summary"] or "</think>" in rd["summary"]:
                rep["think_tags"].append(name)
            lm = rd.get("length_match")
            if lm and not lm["within"]:
                rep["length_missed"].append(name)
            rep["words"].setdefault(f"{c['model']} {c['prompt']}", []).append(rd["words"])
            for call in rd["calls"]:
                key = (f"{c['model']} -> {call.get('model_resolved')} @ {call.get('provider')} "
                       f"({call.get('service_tier')})")
                rep["served_by"][key] = rep["served_by"].get(key, 0) + 1
            rt = [call.get("reasoning_tokens") or 0 for call in rd["calls"]]
            rep["reasoning_tokens"].setdefault(c["model"], []).extend(rt)
    return rep


def collect_batch_calls(cfg: dict, out: Path, runs_dir: Path, jobs, log=print) -> list[dict]:
    """Pass 1 of a batch job: run the jobs with a Collector; return the calls not yet saved."""
    from .batch import Collector

    collector = Collector(runs_dir)
    r = Runner(collector, cfg, out, log=log)
    r.write = False
    asyncio.run(jobs(r))
    return list(collector.pending.values())


def write_from_cache(cfg: dict, out: Path, runs_dir: Path, jobs, log=print) -> "Runner":
    """Pass 3 of a batch job: run the jobs again; every answer now comes from runs/cache."""
    from .batch import CacheOnly

    r = Runner(CacheOnly(runs_dir), cfg, out, log=log, max_failures=10**9)
    asyncio.run(jobs(r))
    return r

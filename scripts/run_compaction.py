"""Compact sessions with each (model, prompt) of the design, for 3 rounds and 3 replicates.

PAID when run normally (it calls the compactor models on OpenRouter). Always start with --dry-run.

    python scripts/run_compaction.py --split dev --dry-run          # free: cost estimate
    python scripts/run_compaction.py --sessions s006 --models anthropic/claude-haiku-5.5 \
        --prompts generic,ledger --replicates 2 --rounds 1 --max-usd 0.30   # small paid test

Small paid check before the pilot (one short dev session, round 1, 2 replicates; every grid
model with the generic, ledger and Gemini CLI prompts, and the three flagship pairings):

    python scripts/run_compaction.py --preset smoke --dry-run

Choosing what to run (default: every cell of the full plan):
  --plan full|budget      budget drops the flagship models (pre-registration 6.6, cut 1)
  --models a,b            only these models (flagship models get their own tool's prompt)
  --prompts a,b           only these prompts
  --no-exploratory        leave out the exploratory instruction-only prompt
  --swap old=new          use another model in place of one (e.g. a cheaper Gemini)

Safety:
* --max-usd is required for paid runs; the client checks the cap before every call.
* Every response is cached under runs/cache/, so re-running never pays twice for the same call.
* Results go to runs/experiment/compactions/; a run manifest goes to runs/experiment/manifests/.
"""
from __future__ import annotations

import argparse
import asyncio
import time

from _common import RUNS, ROOT, confirm_spend, git_commit, load_sessions, write_json

from stale import tokens
from stale.estimate import load_prices, estimate
from stale.experiment import cells, load_experiment, model_entry
from stale.llm import OpenRouterClient, fetch_models, load_latest_prices, save_models_snapshot, \
    utc_now
from stale.runner import Runner, cache_report, quality_report

OUT = RUNS / "experiment"


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preset", choices=["smoke"],
                    help="smoke: the small check described above")
    ap.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    ap.add_argument("--sessions", help="comma-separated session ids, e.g. s006,s079")
    ap.add_argument("--limit", type=int, help="only the first N selected sessions")
    ap.add_argument("--plan", choices=["full", "budget"], default="full")
    ap.add_argument("--models", help="comma-separated model ids")
    ap.add_argument("--prompts", help="comma-separated prompt names")
    ap.add_argument("--no-exploratory", action="store_true")
    ap.add_argument("--swap", action="append", default=[], help="old_model=new_model")
    ap.add_argument("--replicates", type=int, help="number of replicates (default 3)")
    ap.add_argument("--rounds", type=int, help="number of rounds (default 3)")
    ap.add_argument("--concurrency", type=int, default=16, help="API calls at the same time")
    ap.add_argument("--groups-at-once", type=int, default=3,
                    help="(session, model) groups worked on at the same time")
    ap.add_argument("--hit-rate", type=float, default=0.8,
                    help="assumed share of repeated prefixes served from cache (estimate only)")
    ap.add_argument("--dry-run", action="store_true", help="show the cost estimate and stop")
    ap.add_argument("--max-usd", type=float, help="spending cap for this run (required if paid)")
    ap.add_argument("--overwrite", action="store_true", help="redo chains already written")
    return ap.parse_args()


def select_cells(cfg, args) -> list[tuple[str, str]]:
    swap = dict(s.split("=", 1) for s in args.swap)
    base = cells(cfg, include_exploratory=not args.no_exploratory, plan=args.plan)
    prompts = args.prompts.split(",") if args.prompts else None
    for p in prompts or []:
        if p not in cfg["prompts"]:
            raise SystemExit(f"Unknown prompt {p!r}. Known: {', '.join(cfg['prompts'])}")
    if args.models:
        out = []
        for m in args.models.split(","):
            entry = model_entry(cfg, m)  # raises if unknown
            if "prompt" in entry and prompts is None:  # flagship: its own tool's prompt
                out.append((m, entry["prompt"]))
            else:
                plan_prompts = [p for p, v in cfg["prompts"].items()
                                if not (args.no_exploratory and v.get("exploratory"))]
                out += [(m, p) for p in (prompts or plan_prompts)]
    else:
        out = [(m, p) for m, p in base if prompts is None or p in prompts]
    out = [(swap.get(m, m), p) for m, p in out]
    for m, _ in out:
        model_entry(cfg, m)
    return out


SMOKE_SESSION = "s006"  # 20K-token development session


def smoke_cells(cfg) -> list[tuple[str, str]]:
    # generic + ledger: caching across prompts and replicates; gemini_cli on every grid model:
    # its check pass sends two model turns in a row, as the tool does, which some providers
    # might refuse; flagships: each with its own tool's prompt.
    out = [(m["id"], p) for m in cfg["models"]["grid"]
           for p in ("generic", "ledger", "gemini_cli")]
    out += [(m["id"], m["prompt"]) for m in cfg["models"]["flagship"]]
    return out


def main() -> None:
    args = parse_args()
    cfg = load_experiment()
    if args.preset == "smoke":
        if args.sessions or args.models or args.prompts or args.swap:
            raise SystemExit("--preset smoke chooses sessions, models and prompts itself.")
        args.sessions = SMOKE_SESSION
        args.replicates = args.replicates or 2
        args.rounds = args.rounds or 1
    ids = args.sessions.split(",") if args.sessions else None
    sessions = load_sessions(args.split, ids)
    if args.limit:
        sessions = sessions[:args.limit]
    the_cells = smoke_cells(cfg) if args.preset == "smoke" else select_cells(cfg, args)
    reps = list(range(1, (args.replicates or cfg["replicates"]) + 1))
    rounds = args.rounds or cfg["rounds"]
    need_ledger = any(cfg["prompts"][p].get("matched_to") for _, p in the_cells)
    if need_ledger and not any(p == "ledger" for _, p in the_cells):
        print("Note: the length-matched control needs ledger summaries; it will use ledger "
              "results already on disk, and skip chains where there are none.")

    prices_simple, snap = load_latest_prices(RUNS)
    models = sorted({m for m, _ in the_cells})
    if any(m not in prices_simple for m in models):
        print("Downloading the OpenRouter price list (free)...")
        save_models_snapshot(fetch_models(), RUNS)
        prices_simple, snap = load_latest_prices(RUNS)
    missing = [m for m in models if m not in prices_simple]
    if missing:
        raise SystemExit(f"Not in OpenRouter's model list: {', '.join(missing)}")
    prices, _, fetched = load_prices(snap)

    print(f"Sessions: {len(sessions)}  |  cells (model x prompt): {len(the_cells)}  |  "
          f"replicates: {len(reps)}  |  rounds: {rounds}")
    for m in models:
        ps = [p for mm, p in the_cells if mm == m]
        pr = prices[m]
        print(f"  {m:38} ${pr.inp * 1e6:.3f} in / ${pr.out * 1e6:.3f} out per 1M  "
              f"reasoning {model_entry(cfg, m).get('reasoning')}  prompts: {', '.join(ps)}")
    e = estimate(cfg, sessions, prices, the_cells=the_cells, replicates=len(reps), rounds=rounds,
                 hit_rate=args.hit_rate, extras=False)
    usd = sum(r["compaction_usd"] for r in e.rows)
    usd_nc = sum(r["compaction_usd_no_cache"] for r in e.rows)
    calls = sum(r["calls"] for r in e.rows)
    print(f"Estimate: about {calls:,.0f} calls  ->  about ${usd:.2f} with caching "
          f"(${usd_nc:.2f} if nothing is cached). Prices from {snap.name}.")
    print("  (compaction only; reader and judge are separate runs)")
    if args.dry_run:
        print("Dry run only: nothing was sent and nothing was spent.")
        return
    if not confirm_spend(args.max_usd, usd):
        return

    client = OpenRouterClient(runs_dir=RUNS, max_usd=args.max_usd, prices=prices_simple,
                              env_path=ROOT / ".env")
    OUT.mkdir(parents=True, exist_ok=True)
    runner = Runner(client, cfg, OUT, concurrency=args.concurrency)
    started = utc_now()
    t0 = time.time()

    async def go():
        try:
            await runner.run_compactions(sessions, the_cells, reps, rounds,
                                         overwrite=args.overwrite,
                                         groups_at_once=args.groups_at_once)
        finally:
            if hasattr(client.client, "close"):
                await client.client.close()

    asyncio.run(go())
    report = cache_report(OUT, models)
    manifest = {
        "kind": "compaction", "started_at": started, "finished_at": utc_now(),
        "git_commit": git_commit(), "price_snapshot": snap.name, "prices_fetched_at": fetched,
        "prices_per_million": {m: {"in": prices[m].inp * 1e6, "out": prices[m].out * 1e6,
                                   "cache_read": (prices[m].cache_read or 0) * 1e6}
                               for m in models},
        "cells": the_cells, "replicates": reps, "rounds": rounds,
        "sessions": [s["session_id"] for s in sessions],
        "reasoning": {m: model_entry(cfg, m).get("reasoning") for m in models},
        "summary_max_tokens": cfg["summary_max_tokens"], "token_method": tokens.method(),
        "chains_written": len(runner.written), "failures": runner.failures,
        "paid_calls": client.spend.calls, "cached_calls": client.spend.cached,
        "spent_usd": round(client.spend.spent, 6), "stopped_early": runner.stopped,
        "cache_report": report,
    }
    stamp = time.strftime("%Y%m%d_%H%M%S")
    write_json(OUT / "manifests" / f"compaction_{stamp}.json", manifest)
    print(f"Done in {time.time() - t0:.0f}s: {len(runner.written)} chains written. Spent "
          f"${client.spend.spent:.4f} ({client.spend.calls} paid calls, {client.spend.cached} "
          "from runs/cache).")
    print("Provider cache use (all saved chains of these models):")
    for r in report:
        print(f"  {r['model']:38} round 1: {r['round1_cached_share']:5.1%} of input from cache; "
              f"all rounds: {r['cached_share']:5.1%}; ${r['cost_usd']:.4f}")
    q = quality_report(OUT, models)
    print(f"Summaries saved for these models: {q['summaries']}. Empty: {len(q['empty'])}, cut off: "
          f"{len(q['cut_off'])}, with <think> text: {len(q['think_tags'])}, length control "
          f"outside +/-10%: {len(q['length_missed'])}.")
    for key in ("empty", "cut_off", "think_tags", "length_missed"):
        for name in q[key][:5]:
            print(f"  {key}: {name}")
    print("Average words per summary:")
    for k, v in sorted(q["words"].items()):
        print(f"  {k:52} {sum(v) / len(v):7.0f}")
    print("Average reasoning tokens per call:")
    for k, v in sorted(q["reasoning_tokens"].items()):
        print(f"  {k:52} {sum(v) / len(v):7.0f}")
    if runner.failures:
        print(f"{len(runner.failures)} item(s) failed (see runs/experiment/failures.jsonl).")
    if runner.stopped:
        print(f"Stopped early: {runner.stopped}")
        print("Re-run the same command later to continue; finished calls will not be paid again.")


if __name__ == "__main__":
    main()

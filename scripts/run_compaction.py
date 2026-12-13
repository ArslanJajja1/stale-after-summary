"""Compact sessions with each (model, prompt) of the design, for 3 rounds (Step 7 plan: one
replicate; three for the stability cells, PREREGISTRATION 13.2 item 24).

PAID when run normally (it calls the compactor models on OpenRouter). Always start with --dry-run.

    python scripts/run_compaction.py --split dev --dry-run          # free: cost estimate
    python scripts/run_compaction.py --sessions s006 --models anthropic/claude-haiku-5.5 \
        --prompts generic,ledger --replicates 2 --rounds 1 --max-usd 0.30   # small paid test

Small paid check before the pilot (one short dev session, round 1, 2 replicates; every grid
model with the generic, ledger and Gemini CLI prompts, and the three flagship pairings):

    python scripts/run_compaction.py --preset smoke --dry-run

Check of providers and Flex tiers (one call per model, round 1, s006; plus Claude Haiku on the
80K development session s022, to see whether its long-prompt price applies):

    python scripts/run_compaction.py --preset tiers --dry-run

Choosing what to run (default: the plan in configs/experiment.yaml):
  --part core|extension|stability|all
                          core: the 4 core models x the main prompts on every selected session
                          (and the exploratory prompt on the extension sessions);
                          extension: Gemini 3.5 Flash-Lite x all prompts + the flagship with its
                          own tool's prompt, only on the plan's 16 extension sessions;
                          stability: the core models' extra replicates of the stability prompts
                          on the extension sessions (RQ5; replicate 1 comes from core)
  --models a,b            only these models (flagship models get their own tool's prompt)
  --prompts a,b           only these prompts
  --no-exploratory        leave out the exploratory instruction-only prompt
  --swap old=new          use another model in place of one (e.g. a cheaper Gemini)

Each model is sent to its fixed provider, in the Flex tier where the config says so.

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
from stale.estimate import effective_prices, estimate, load_prices
from stale.experiment import (load_experiment, model_entry, plan_parts, prompt_replicates,
                              request_options, stability_replicates, version_problems)
from stale.llm import OpenRouterClient, fetch_models, load_latest_prices, save_models_snapshot, \
    utc_now
from stale.runner import Runner, cache_report, quality_report

OUT = RUNS / "experiment"  # default; checks go to runs/checks/<name>


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preset", choices=["smoke", "tiers"],
                    help="smoke: the small check described above; tiers: one call per model on "
                         "its fixed provider and tier, plus Claude Haiku on an 80K session")
    ap.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    ap.add_argument("--out", help="output folder under runs/ (default: experiment; presets use "
                                  "checks/<preset>)")
    ap.add_argument("--sessions", help="comma-separated session ids, e.g. s006,s079")
    ap.add_argument("--limit", type=int, help="only the first N selected sessions")
    ap.add_argument("--part", choices=["core", "extension", "stability", "all"], default="all")
    ap.add_argument("--models", help="comma-separated model ids")
    ap.add_argument("--prompts", help="comma-separated prompt names")
    ap.add_argument("--no-exploratory", action="store_true")
    ap.add_argument("--swap", action="append", default=[], help="old_model=new_model")
    ap.add_argument("--replicates", type=int, help="number of replicates (default 3)")
    ap.add_argument("--rounds", type=int, help="number of rounds (default 3)")
    ap.add_argument("--concurrency", type=int, default=16, help="API calls at the same time")
    ap.add_argument("--groups-at-once", type=int, default=3,
                    help="(session, model) groups worked on at the same time")
    ap.add_argument("--hit-rate", type=float, default=None,
                    help="assumed share of repeated prefixes served from cache (estimate only; "
                         "default: the measured rates in the config)")
    ap.add_argument("--dry-run", action="store_true", help="show the cost estimate and stop")
    ap.add_argument("--max-usd", type=float, help="spending cap for this run (required if paid)")
    ap.add_argument("--overwrite", action="store_true", help="redo chains already written")
    ap.add_argument("--allow-new-version", action="store_true",
                    help="run even if a model ID now points to a newer dated version")
    return ap.parse_args()


def select_cells(cfg, args) -> list[tuple[str, str]]:
    swap = dict(s.split("=", 1) for s in args.swap)
    parts = plan_parts(cfg, include_exploratory=not args.no_exploratory)
    base = parts["core"] + parts["extension"]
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
LONG_DEV_SESSION = "s022"  # 80K-token development session (Claude Haiku's long-prompt price)


def smoke_cells(cfg) -> list[tuple[str, str]]:
    # generic + ledger: caching across prompts and replicates; gemini_cli on every grid model:
    # its check pass sends two model turns in a row, as the tool does, which some providers
    # might refuse; flagships: each with its own tool's prompt.
    out = [(m["id"], p) for m in cfg["models"]["grid"]
           for p in ("generic", "ledger", "gemini_cli")]
    out += [(m["id"], m["prompt"]) for m in cfg["models"]["flagship"]]
    return out


def build_groups(cfg, args, sessions) -> list[tuple[str, list[dict], list[tuple[str, str]], int]]:
    """(label, sessions, cells, replicates) to run. --replicates sets every group's replicates."""
    n = args.replicates or cfg["replicates"]
    return [(lb, ss, cs, args.replicates or r or n)
            for lb, ss, cs, r in _groups(cfg, args, sessions)]


def _groups(cfg, args, sessions):
    if args.preset == "smoke":
        return [("smoke", sessions, smoke_cells(cfg), None)]
    if args.preset == "tiers":
        short = [s for s in sessions if s["session_id"] == SMOKE_SESSION]
        long = [s for s in sessions if s["session_id"] == LONG_DEV_SESSION]
        cells = [(m["id"], "generic") for m in cfg["models"]["grid"]]
        cells += [(m["id"], m["prompt"]) for m in cfg["models"]["flagship"]]
        return [("tiers: every model on its fixed provider and tier", short, cells, None),
                ("tiers: Claude Haiku on an 80K session", long,
                 [("anthropic/claude-haiku-5.5", "generic")], None)]
    if args.models or args.prompts:
        return [("selected", sessions, select_cells(cfg, args), None)]
    swap = dict(x.split("=", 1) for x in args.swap)
    parts = plan_parts(cfg, include_exploratory=not args.no_exploratory)
    groups = []
    ext_ids = set(cfg["plan"]["extension_sessions"])
    ext = [s for s in sessions if s["session_id"] in ext_ids]

    def sw(cs):
        return [(swap.get(m, m), p) for m, p in cs]
    if args.part in ("core", "all"):
        groups.append(("core", sessions, sw(parts["core"]), None))
        if parts["core_exploratory"] and ext:
            groups.append(("core, exploratory prompt (extension sessions)", ext,
                           sw(parts["core_exploratory"]), None))
    if args.part in ("extension", "all"):
        if ext:
            groups.append(("extension", ext, sw(parts["extension"]), None))
        else:
            print("Note: none of the selected sessions is an extension session; the extension "
                  "part (Gemini 3.5 Flash-Lite and the flagship) is skipped.")
    if args.part in ("stability", "all") and parts["stability"] and ext:
        groups.append(("stability, RQ5 (extension sessions)", ext, sw(parts["stability"]),
                       stability_replicates(cfg)))
    return groups


def main() -> None:
    global OUT
    args = parse_args()
    cfg = load_experiment()
    if args.out:
        OUT = RUNS / args.out
    elif args.preset:
        OUT = RUNS / "checks" / args.preset  # checks never mix with the study's results
    if args.preset:
        if args.sessions or args.models or args.prompts or args.swap:
            raise SystemExit("A preset chooses sessions, models and prompts itself.")
    if args.preset == "smoke":
        args.sessions = SMOKE_SESSION
        args.replicates = args.replicates or 2
        args.rounds = args.rounds or 1
    if args.preset == "tiers":
        args.sessions = f"{SMOKE_SESSION},{LONG_DEV_SESSION}"
        args.replicates, args.rounds = 1, 1
    ids = args.sessions.split(",") if args.sessions else None
    sessions = load_sessions(args.split, ids)
    if args.limit:
        sessions = sessions[:args.limit]
    groups = build_groups(cfg, args, sessions)
    if not groups:
        raise SystemExit("Nothing to run.")
    rounds = args.rounds or cfg["rounds"]
    all_cells = [c for _, _, cs, _ in groups for c in cs]
    if any(cfg["prompts"][p].get("matched_to") for _, p in all_cells) and \
            not any(p == "ledger" for _, p in all_cells):
        print("Note: the length-matched control needs ledger summaries; it will use ledger "
              "results already on disk, and skip chains where there are none.")

    prices_simple, snap = load_latest_prices(RUNS)
    models = sorted({m for m, _ in all_cells})
    if any(m not in prices_simple for m in models):
        print("Downloading the OpenRouter price list (free)...")
        save_models_snapshot(fetch_models(), RUNS)
        prices_simple, snap = load_latest_prices(RUNS)
    missing = [m for m in models if m not in prices_simple]
    if missing:
        raise SystemExit(f"Not in OpenRouter's model list: {', '.join(missing)}")
    prices, raw, fetched = load_prices(snap)
    eprices = effective_prices(cfg, prices)
    changed = version_problems(cfg, raw, models)
    if changed:
        print("Model version changed since the design was fixed:")
        for c in changed:
            print("  " + c)
        if not args.allow_new_version:
            raise SystemExit("Stopped. Tell Claude: a model change must be logged in the "
                             "pre-registration before running (or use --allow-new-version).")

    usd = usd_nc = calls = 0.0
    for label, ss, cs, nr in groups:
        reps = list(range(1, nr + 1))
        n_reps = {p: prompt_replicates(cfg, p, len(reps)) for _, p in cs}
        print(f"[{label}] sessions: {len(ss)}  |  cells (model x prompt): {len(cs)}  |  "
              f"replicates: {len(reps)} (exploratory prompt: "
              f"{min(n_reps.values()) if n_reps else len(reps)})  |  rounds: {rounds}")
        for m in sorted({m for m, _ in cs}):
            e = model_entry(cfg, m)
            pr = eprices[m]
            tier = e.get("service_tier") or "standard"
            print(f"  {m:36} {e.get('provider') or 'any provider'} ({tier})  "
                  f"${pr.inp * 1e6:.3f} in / ${pr.out * 1e6:.3f} out per 1M  "
                  f"reasoning {e.get('reasoning')}  prompts: "
                  f"{', '.join(p for mm, p in cs if mm == m)}")
        est = estimate(cfg, ss, eprices, the_cells=cs, replicates=len(reps), rounds=rounds,
                       hit_rate=args.hit_rate, extras=False)
        usd += sum(r["compaction_usd"] for r in est.rows)
        usd_nc += sum(r["compaction_usd_no_cache"] for r in est.rows)
        calls += sum(r["calls"] for r in est.rows)
        if label.startswith("stability") and nr > cfg["replicates"]:
            # replicate 1 belongs to the main run: count only the extra replicates
            once = estimate(cfg, ss, eprices, the_cells=cs, replicates=cfg["replicates"],
                            rounds=rounds, hit_rate=args.hit_rate, extras=False)
            usd -= sum(r["compaction_usd"] for r in once.rows)
            usd_nc -= sum(r["compaction_usd_no_cache"] for r in once.rows)
            calls -= sum(r["calls"] for r in once.rows)
    print(f"Results folder: {OUT.relative_to(ROOT)}")
    print(f"Estimate: about {calls:,.0f} calls  ->  about ${usd:.2f} with caching "
          f"(${usd_nc:.2f} if nothing is cached). Prices: config endpoints + {snap.name}.")
    print("  (compaction only; reader and judge are separate runs)")
    if args.dry_run:
        print("Dry run only: nothing was sent and nothing was spent.")
        return
    if not confirm_spend(args.max_usd, usd):
        return

    client = OpenRouterClient(runs_dir=RUNS, max_usd=args.max_usd, prices=prices_simple,
                              env_path=ROOT / ".env", timeout=600.0)
    OUT.mkdir(parents=True, exist_ok=True)
    runner = Runner(client, cfg, OUT, concurrency=args.concurrency)
    started = utc_now()
    t0 = time.time()

    async def go():
        try:
            for label, ss, cs, nr in groups:
                if runner.stopped:
                    break
                print(f"[{label}]")
                await runner.run_compactions(ss, cs, list(range(1, nr + 1)), rounds,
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
        "groups": [{"label": lb, "sessions": [s["session_id"] for s in ss], "cells": cs,
                    "replicates": list(range(1, nr + 1))} for lb, ss, cs, nr in groups],
        "rounds": rounds,
        "options": {m: request_options(cfg, m) for m in models},
        "endpoint_prices_per_million": {m: {"in": eprices[m].inp * 1e6,
                                            "out": eprices[m].out * 1e6,
                                            "cache_read": (eprices[m].cache_read or 0) * 1e6}
                                        for m in models},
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
    print("Served by (provider, tier) for these models:")
    for k, n in sorted(q["served_by"].items()):
        print(f"  {k:70} {n}")
    if runner.failures:
        print(f"{len(runner.failures)} item(s) failed (see {OUT / 'failures.jsonl'}).")
    if runner.stopped:
        print(f"Stopped early: {runner.stopped}")
        print("Re-run the same command later to continue; finished calls will not be paid again.")


if __name__ == "__main__":
    main()

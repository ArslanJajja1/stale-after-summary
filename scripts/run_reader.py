"""Ask the probe questions: the fixed reader reads each saved summary (or a baseline context).

PAID when run normally. Always start with --dry-run.

    python scripts/run_reader.py --split dev --dry-run                      # summaries, fixed reader
    python scripts/run_reader.py --condition full_history --split dev --dry-run
    python scripts/run_reader.py --condition no_history --split dev --dry-run

Conditions:
  summary       (main design) system prompt, the summary, 2 fixed filler exchanges, the probes
  retention     (exploratory) the same, plus what the prompt's tool keeps word for word
                (Codex CLI and Gemini CLI prompts only)
  full_history  baseline: the whole conversation instead of a summary (upper bound; also used
                for the exclusion rule, pre-registration 10)
  no_history    baseline: no summary at all (guessing level)

  --mode single asks one probe per call (pilot check of batched vs. single probes, prereg. 6.3).
  --reader self lets each compactor model read its own summaries (H5, secondary analysis).
  --models / --prompts / --replicates filter which saved summaries are read.
"""
from __future__ import annotations

import argparse
import asyncio
import time

from _common import RUNS, ROOT, confirm_spend, git_commit, load_sessions, write_json

from stale.estimate import Counter, load_prices
from stale.experiment import (history_until, load_experiment, probes_for, reader_messages,
                              reader_settings, retained_messages)
from stale.llm import OpenRouterClient, load_latest_prices, utc_now
from stale.runner import Runner, read_json

OUT = RUNS / "experiment"


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--condition", default="summary",
                    choices=["summary", "retention", "full_history", "no_history"])
    ap.add_argument("--mode", choices=["batched", "single"], default="batched")
    ap.add_argument("--reader", choices=["fixed", "self"], default="fixed")
    ap.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    ap.add_argument("--sessions", help="comma-separated session ids")
    ap.add_argument("--models", help="only summaries from these compactor models")
    ap.add_argument("--prompts", help="only summaries from these prompts")
    ap.add_argument("--replicates", help="only these replicates, e.g. 1 or 1,2")
    ap.add_argument("--concurrency", type=int, default=16)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-usd", type=float)
    ap.add_argument("--overwrite", action="store_true")
    return ap.parse_args()


def main() -> None:
    args = parse_args()
    cfg = load_experiment()
    ids = args.sessions.split(",") if args.sessions else None
    sessions = {s["session_id"]: s for s in load_sessions(args.split, ids)}
    prices_simple, snap = load_latest_prices(RUNS)
    if snap is None:
        raise SystemExit("No price list yet. Run:  python scripts/check_setup.py")
    prices, raw, fetched = load_prices(snap)
    snapshot = {m: raw[m] for m in raw}
    cnt = Counter(list(sessions.values()))
    est_out = cfg["estimate"]["reader_output_tokens"]
    baseline = args.condition in ("full_history", "no_history")

    comp_files = []
    if not baseline:
        models = set(args.models.split(",")) if args.models else None
        prompts = set(args.prompts.split(",")) if args.prompts else None
        reps = {int(r) for r in args.replicates.split(",")} if args.replicates else None
        for path in sorted((OUT / "compactions").rglob("*.json")):
            sid = path.name[:4]
            if sid not in sessions:
                continue
            c = read_json(path)
            if (models and c["model"] not in models) or (prompts and c["prompt"] not in prompts) \
                    or (reps and c["replicate"] not in reps):
                continue
            if args.condition == "retention" and c["prompt"] not in cfg["exploratory_retention"]:
                continue
            comp_files.append((path, c))
        if not comp_files:
            raise SystemExit("No saved summaries match. Run scripts/run_compaction.py first.")
        if args.reader == "self":
            print("Note: for H5, self-reading is meant only for probes whose fact the summary "
                  "dropped; that selection needs the Step 5 labels. Until then, --reader self "
                  "reads all probes (use it only for small checks).")
            readers = sorted({c["model"] for _, c in comp_files})
        else:
            readers = [cfg["reader"]["id"]]
    else:
        if args.reader == "self":
            raise SystemExit("Baselines use the fixed reader only.")
        readers = [cfg["reader"]["id"]]

    # Estimate from the real messages the reader will get.
    usd, calls = 0.0, 0
    if baseline:
        st = reader_settings(cfg)
        for s in sessions.values():
            for k in range(1, cfg["rounds"] + 1):
                probes = probes_for(cfg, s, k)
                groups = [probes] if args.mode == "batched" else [[p] for p in probes]
                for g in groups:
                    ctx = {"full_history": history_until(s, k)} \
                        if args.condition == "full_history" else {"summary": None}
                    n_in = cnt.messages(reader_messages(cfg, g, **ctx))
                    eff = st["reasoning"].get("effort", "none")
                    n_out = est_out + cfg["estimate"]["reasoning_tokens"].get(eff, 0)
                    p = prices[st["model"]]
                    usd += n_in * p.inp + n_out * p.out
                    calls += 1
    else:
        for _, c in comp_files:
            reader = c["model"] if args.reader == "self" else cfg["reader"]["id"]
            st = reader_settings(cfg, reader, snapshot)
            s = sessions[c["session_id"]]
            for rd in c["rounds"]:
                probes = probes_for(cfg, s, rd["round"])
                groups = [probes] if args.mode == "batched" else [[p] for p in probes]
                ctx = {"summary": rd["summary"]}
                if args.condition == "retention":
                    ctx["retained"], ctx["retained_first"] = retained_messages(
                        cfg, s, rd["round"], c["prompt"])
                for g in groups:
                    n_in = cnt.messages(reader_messages(cfg, g, **ctx))
                    eff = st["reasoning"].get("effort", "none")
                    n_out = est_out + cfg["estimate"]["reasoning_tokens"].get(eff, 0)
                    p = prices[st["model"]]
                    usd += n_in * p.inp + n_out * p.out
                    calls += 1
    print(f"Condition: {args.condition} ({args.mode})  |  reader: "
          f"{', '.join(readers) if len(readers) < 4 else str(len(readers)) + ' compactor models'}")
    print(f"Items: {len(comp_files) if not baseline else len(sessions)}  |  about {calls:,} calls"
          f"  ->  about ${usd:.2f}  (prices from {snap.name})")
    if args.dry_run:
        print("Dry run only: nothing was sent and nothing was spent.")
        return
    if not confirm_spend(args.max_usd, usd):
        return

    client = OpenRouterClient(runs_dir=RUNS, max_usd=args.max_usd, prices=prices_simple,
                              env_path=ROOT / ".env")
    runner = Runner(client, cfg, OUT, concurrency=args.concurrency)
    started, t0 = utc_now(), time.time()

    async def go():
        try:
            if baseline:
                await runner.run_baselines(list(sessions.values()), reader_settings(cfg),
                                           args.condition, args.mode, overwrite=args.overwrite)
            else:
                by_reader: dict[str, list] = {}
                for path, c in comp_files:
                    r = c["model"] if args.reader == "self" else cfg["reader"]["id"]
                    by_reader.setdefault(r, []).append(path)
                for r, paths in by_reader.items():
                    await runner.run_readers(sessions, paths, reader_settings(cfg, r, snapshot),
                                             args.condition, args.mode, overwrite=args.overwrite)
        finally:
            if hasattr(client.client, "close"):
                await client.client.close()

    asyncio.run(go())
    manifest = {
        "kind": "reader", "condition": args.condition, "mode": args.mode,
        "reader": args.reader, "readers": readers, "started_at": started,
        "finished_at": utc_now(), "git_commit": git_commit(), "price_snapshot": snap.name,
        "prices_fetched_at": fetched, "sessions": sorted(sessions),
        "settings": {r: reader_settings(cfg, r, snapshot) for r in readers},
        "items_written": len(runner.written), "failures": runner.failures,
        "paid_calls": client.spend.calls, "cached_calls": client.spend.cached,
        "spent_usd": round(client.spend.spent, 6), "stopped_early": runner.stopped,
    }
    stamp = time.strftime("%Y%m%d_%H%M%S")
    write_json(OUT / "manifests" / f"reader_{args.condition}_{stamp}.json", manifest)
    print(f"Done in {time.time() - t0:.0f}s: {len(runner.written)} items written. Spent "
          f"${client.spend.spent:.4f} ({client.spend.calls} paid calls, {client.spend.cached} "
          "from runs/cache).")
    if runner.failures:
        print(f"{len(runner.failures)} item(s) failed (see runs/experiment/failures.jsonl).")
    if runner.stopped:
        print(f"Stopped early: {runner.stopped}")


if __name__ == "__main__":
    main()

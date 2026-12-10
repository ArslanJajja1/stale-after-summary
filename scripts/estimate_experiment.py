"""Cost of the whole study under different plans (free; no API calls).

    python scripts/estimate_experiment.py               # main run on the 96 test sessions
    python scripts/estimate_experiment.py --split all   # all 120 sessions
    python scripts/estimate_experiment.py --hit-rate 0  # assume no caching at all

Sizes that are only known after the pilot (summary length, reasoning tokens) come from the
`estimate` section of configs/experiment.yaml.
"""
from __future__ import annotations

import argparse

from _common import RUNS, load_sessions

from stale.estimate import estimate, load_prices, summarize
from stale.experiment import load_experiment
from stale.llm import load_latest_prices

LITE = {"google/gemini-3.8-flash": "google/gemini-3.5-flash-lite"}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", choices=["dev", "test", "all"], default="test")
    ap.add_argument("--hit-rate", type=float, default=0.8)
    ap.add_argument("--details", action="store_true", help="show every cell of the full plan")
    args = ap.parse_args()
    cfg = load_experiment()
    sessions = load_sessions(args.split)
    _, snap = load_latest_prices(RUNS)
    prices, _, fetched = load_prices(snap)
    print(f"{len(sessions)} {args.split} sessions; prices from {snap.name}; "
          f"cache hit rate assumed {args.hit_rate:.0%}\n")
    plans = [
        ("A. Full plan", {}),
        ("B. Full plan, Gemini 3.5 Flash-Lite in the grid", {"model_swap": LITE}),
        ("C. Budget plan (no flagship models)", {"plan": "budget"}),
        ("D. Budget plan, Gemini 3.5 Flash-Lite in the grid", {"plan": "budget",
                                                               "model_swap": LITE}),
    ]
    print(f"{'plan':52} {'total':>8} {'no cache':>9} {'flagship':>9} {'explor.':>8} "
          f"{'extras':>7}")
    first = None
    for label, kw in plans:
        e = estimate(cfg, sessions, prices, hit_rate=args.hit_rate, **kw)
        s = summarize(e)
        first = first or e
        print(f"{label:52} ${s['total_usd']:7.0f} ${s['total_usd_no_cache']:8.0f} "
              f"${s['flagship_usd']:8.0f} ${s['exploratory_usd']:7.0f} ${s['extras_usd']:6.0f}")
    print("\nFull plan by model (compaction with caching | reader | judge):")
    by: dict[str, list] = {}
    for r in first.rows:
        d = by.setdefault(r["model"], [0.0, 0.0, 0.0, 0])
        d[0] += r["compaction_usd"]
        d[1] += r["reader_usd"]
        d[2] += r["judge_usd"]
        d[3] += 1
    for m, d in by.items():
        print(f"  {m:38} {d[3]} cells  ${d[0]:7.2f} | ${d[1]:5.2f} | ${d[2]:5.2f}")
    print("Reader-only and later items:")
    for x in first.extras:
        print(f"  {x['item']}: ${x['usd']:.2f}")
    if args.details:
        print("\nEvery cell of the full plan:")
        for r in first.rows:
            print(f"  {r['model']:38} {r['prompt']:17} {r['calls']:>6.0f} calls "
                  f"{r['input_mtok']:6.1f}M in {r['output_mtok']:5.2f}M out  "
                  f"${r['total_usd']:6.2f}")
    for n in first.notes:
        print("Note: " + n)


if __name__ == "__main__":
    main()

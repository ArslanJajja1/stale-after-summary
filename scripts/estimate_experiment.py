"""Cost of the whole study under the chosen plan (free; no API calls).

    python scripts/estimate_experiment.py               # main run on the test sessions
    python scripts/estimate_experiment.py --hit-rate 0  # assume no caching at all

Uses the plan in configs/experiment.yaml: the core models on all test sessions, the extension
(Gemini 3.8 Flash and the flagships) on the plan's 16 extension sessions, each model on its fixed
provider and tier, the reader and the AI judge with normal calls on fixed hosts (no Batch API).
Sizes measured in the small check (summary length, reasoning tokens, cache rates) come from the
`estimate` section.
"""
from __future__ import annotations

import argparse
import json

from _common import RUNS, load_sessions

from stale.estimate import effective_prices, estimate, load_prices
from stale.experiment import load_experiment, plan_parts, stability_replicates
from stale.llm import load_latest_prices

from estimate_judge import count_calls, judge_usd
from stale.judge import load_judge_config


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hit-rate", type=float, default=None)
    args = ap.parse_args()
    cfg = load_experiment()
    test = load_sessions("test")
    dev = load_sessions("dev")
    _, snap = load_latest_prices(RUNS)
    prices, _, _ = load_prices(snap)
    eprices = effective_prices(cfg, prices)
    parts = plan_parts(cfg)
    ext_ids = set(cfg["plan"]["extension_sessions"])
    ext = [s for s in test if s["session_id"] in ext_ids]
    e_core = estimate(cfg, test, eprices, the_cells=parts["core"], hit_rate=args.hit_rate)
    e_ext = estimate(cfg, ext, eprices, the_cells=parts["extension"] + parts["core_exploratory"],
                     hit_rate=args.hit_rate, extras=False)
    rows = e_core.rows + e_ext.rows
    st_reps = stability_replicates(cfg)
    if parts["stability"] and st_reps > cfg["replicates"]:
        # extra replicates only: replicate 1 is part of the core rows
        hi = estimate(cfg, ext, eprices, the_cells=parts["stability"], replicates=st_reps,
                      hit_rate=args.hit_rate, extras=False).rows
        lo = estimate(cfg, ext, eprices, the_cells=parts["stability"], hit_rate=args.hit_rate,
                      extras=False).rows
        for h, l in zip(hi, lo):
            rows.append({**h, **{k: h[k] - l[k] for k in ("calls", "compaction_usd",
                                                           "reader_usd", "judge_usd")}})
    print(f"Main run: core on {len(test)} test sessions ({cfg['replicates']} replicate(s)); "
          f"extension, exploratory prompt and stability ({st_reps} replicates of "
          f"{', '.join((cfg['plan'].get('stability') or {}).get('prompts', []))}) on {len(ext)}; "
          f"prices: config endpoints + {snap.name}\n")
    print(f"{'model':38} {'cells':>5} {'calls':>7} {'summarizing':>12} {'reader':>7} "
          f"{'judge':>7}")
    by: dict[str, list] = {}
    for r in rows:
        d = by.setdefault(r["model"], [0, 0.0, 0.0, 0.0, 0.0])
        d[0] += 1
        d[1] += r["calls"]
        d[2] += r["compaction_usd"]
        d[3] += r["reader_usd"]
        d[4] += r["judge_usd"]
    for m, d in by.items():
        print(f"{m:38} {d[0]:5} {d[1]:7.0f} ${d[2]:11.2f} ${d[3]:6.2f} ${d[4]:6.2f}")
    comp = sum(r["compaction_usd"] for r in rows)
    reader = sum(r["reader_usd"] for r in rows)
    judge = sum(r["judge_usd"] for r in rows)
    extras = sum(x["usd"] for x in e_core.extras)
    print("\nReader-only and later items:")
    for x in e_core.extras:
        print(f"  {x['item']}: ${x['usd']:.2f}")
    # The AI judge: configs/judge.yaml (one summary call and one reader call per summary round,
    # measured sizes); this replaces the per-row placeholder above.
    jcfg = load_judge_config()
    jm = jcfg["candidates"][0]
    judge = judge_usd(count_calls(cfg), jcfg["estimate"], jm["price"])
    main_usd = comp + reader + judge + extras
    print(f"\nMain run total: ${main_usd:.2f}  (summarizing ${comp:.2f}, reader ${reader:.2f}, "
          f"AI judge ${judge:.2f} with {jm['id']}, extras ${extras:.2f})")
    pilot_sessions = [s for L in ("20K", "50K", "80K")
                      for s in [x for x in dev if x["length_level"] == L][:4]]
    main_prompts = [c for c in parts["core"] if not cfg["prompts"][c[1]].get("exploratory")]
    e_pilot = estimate(cfg, pilot_sessions, eprices, the_cells=main_prompts, replicates=1,
                       hit_rate=args.hit_rate, extras=False)
    pilot = sum(r["total_usd"] for r in e_pilot.rows)
    spent = 0.0
    ledger = RUNS / "spend.jsonl"
    if ledger.exists():
        for line in ledger.read_text(encoding="utf-8").splitlines():
            try:
                spent += json.loads(line).get("cost_usd") or 0.0
            except json.JSONDecodeError:
                pass
    print(f"Pilot (12 development sessions, core models, main prompts, 1 replicate): "
          f"about ${pilot:.2f}")
    print(f"Spent so far (runs/spend.jsonl): ${spent:.2f}")
    print(f"Whole study: about ${main_usd + pilot + spent:.2f}")
    for n in e_core.notes:
        print("Note: " + n)


if __name__ == "__main__":
    main()

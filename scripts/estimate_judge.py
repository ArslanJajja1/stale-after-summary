"""Cost of the AI judge for the whole study, for each candidate in configs/judge.yaml (free).

    python scripts/estimate_judge.py

Counts the judge calls of the chosen plan (configs/experiment.yaml): one summary call per
summary (main run and Gemini CLI first drafts) and one reader call per reader round (main reader,
baselines, retention, first drafts, self-reading). Token sizes come from configs/judge.yaml.
"""
from __future__ import annotations

from _common import load_sessions

from stale.estimate import Counter, reader_tally
from stale.experiment import load_experiment, plan_parts, prompt_replicates
from stale.judge import call_cost, load_judge_config


def count_calls(cfg: dict) -> dict:
    test = load_sessions("test")
    ext_ids = set(cfg["plan"]["extension_sessions"])
    ext = [s for s in test if s["session_id"] in ext_ids]
    parts = plan_parts(cfg)
    rounds, reps = cfg["rounds"], cfg["replicates"]
    summ_tokens = cfg["estimate"]["summary_tokens"]
    cnt = Counter(test)
    n_sum = n_read = sum_tokens = 0.0
    for sessions, cells in ((test, parts["core"]), (ext, parts["extension"])):
        for m, p in cells:
            r = prompt_replicates(cfg, p, reps)
            calls = reader_tally(cfg, sessions, cnt, p, r, rounds, 0).calls
            n_sum += calls
            n_read += calls                                   # main reader
            sum_tokens += calls * summ_tokens.get(p, summ_tokens["default"])
            if p in cfg["exploratory_retention"]:
                n_read += calls                               # retention reader
            if cfg["prompts"][p]["layout"] == "gemini_cli":   # first drafts, round 1
                fd = reader_tally(cfg, sessions, cnt, p, r, [1], 0).calls
                n_sum += fd
                n_read += fd
                sum_tokens += fd * summ_tokens.get(p, summ_tokens["default"])
            n_read += 0.25 * calls                            # self-reading (D probes)
    n_read += 2 * len(test) * rounds                          # full- and no-history baselines
    return {"summary_calls": n_sum, "reader_calls": n_read,
            "mean_summary_tokens": sum_tokens / n_sum}


def judge_usd(c: dict, e: dict, price: list[float]) -> float:
    s_in = c["mean_summary_tokens"] + e["summary_call_overhead"]
    return (c["summary_calls"] * call_cost(price, s_in, e["summary_call_output"]) +
            c["reader_calls"] * call_cost(price, e["reader_call_input"], e["reader_call_output"]))


def main() -> None:
    cfg = load_experiment()
    jcfg = load_judge_config()
    c = count_calls(cfg)
    e = jcfg["estimate"]
    s_in = c["mean_summary_tokens"] + e["summary_call_overhead"]
    print(f"Judge calls in the main run: {c['summary_calls']:,.0f} summary calls "
          f"(about {s_in:,.0f} tokens in, {e['summary_call_output']} out) and "
          f"{c['reader_calls']:,.0f} reader calls ({e['reader_call_input']} in, "
          f"{e['reader_call_output']} out).\n")
    print(f"{'candidate':40} {'price in/out':>14} {'judge cost':>11}")
    for group in ("candidates", "fallback"):
        for m in jcfg[group]:
            usd = judge_usd(c, e, m["price"])
            tag = "" if group == "candidates" else "  (fallback)"
            print(f"{m['id']:40} ${m['price'][0]:.2f}/${m['price'][1]:.2f} ${usd:10.2f}{tag}")
    print("\nOutput sizes include the reasoning tokens measured at the 'low' setting "
          "(scripts/check_judge.py); no prompt caching is assumed.")


if __name__ == "__main__":
    main()

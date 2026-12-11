"""Development check of the shortening step of the length-matched control (Step 6; PAID, cents).

Takes every control summary of runs/step6_length that is still too long and applies the current
shortening procedure on it alone (prompts/ours/length_condense.md, up to 3 requests, the number
asked for adjusted after each answer, the answer closest to the target kept), with the same
model and settings as the experiment. Reports how many land within +/-10%.

    python scripts/check_length_condense.py --max-usd 0.07
"""
from __future__ import annotations

import argparse
import asyncio
import glob

from _common import RUNS, confirm_spend, read_json, write_json

from stale.experiment import (length_bounds, load_experiment, prepare, request_options,
                              word_count)
from stale.llm import BudgetExceeded, OpenRouterClient, load_latest_prices, message_text


async def run(args) -> None:
    cfg = load_experiment()
    p = cfg["prompts"]["length_control"]
    condense = cfg["_texts"]["length_control:condense"]
    cases = []
    for f in sorted(glob.glob(str(RUNS / "step6_length" / "compactions" / "*" / "length_control"
                                  / "*.json"))):
        d = read_json(f)
        for r in d["rounds"]:
            m = r["length_match"]
            if m["words"] > m["max_words"]:
                cases.append((d["model"], d["session_id"], r["round"], m["target_words"],
                              r["summary"]))
    print(f"{len(cases)} control summaries still too long")
    if not confirm_spend(args.max_usd, 0.03):
        return
    prices, _ = load_latest_prices(RUNS)
    client = OpenRouterClient(runs_dir=RUNS, max_usd=args.max_usd, prices=prices,
                              env_path=RUNS.parent / ".env")
    sem = asyncio.Semaphore(8)

    async def one(model, sid, k, target, text):
        lo, hi = length_bounds(target, p["tolerance"])
        best, n = text.strip(), word_count(text)
        tries = [{"words": n, "asked": target}]
        stopped = False
        for i in range(p["max_retries"]):
            if lo <= n <= hi:
                break
            last = tries[-1]
            ask = target if i == 0 else round(min(max(target / (last["words"] / last["asked"]),
                                                      0.5 * target), 1.5 * target))
            a_lo, a_hi = length_bounds(ask, p["tolerance"])
            body = (condense.replace("{words}", str(n)).replace("{min_words}", str(a_lo))
                    .replace("{max_words}", str(a_hi)).replace("{target_words}", str(ask))
                    .replace("{summary}", best))
            msgs = [{"role": "system", "content": cfg["compaction_system"]},
                    {"role": "user", "content": body}]
            try:
                async with sem:
                    rec = await client.chat(model, prepare(cfg, model, msgs, None),
                                            "length_condense_check",
                                            max_tokens=cfg["summary_max_tokens"],
                                            extra_body=request_options(cfg, model),
                                            salt=f"{sid}|{model}|round{k}|check{i + 1}")
            except BudgetExceeded:
                stopped = True
                break
            cand = message_text(rec)
            w = word_count(cand)
            tries.append({"words": w, "asked": ask})
            if cand.strip() and abs(w - target) < abs(n - target):
                best, n = cand.strip(), w
        return {"model": model, "session": sid, "round": k, "target": target, "words": n,
                "within": lo <= n <= hi, "tries": tries,
                "stopped_by_cap": stopped}

    rows = await asyncio.gather(*(one(*c) for c in cases))
    for r in rows:
        print(f"{r['model'].split('/')[1][:12]:12} {r['session']} r{r['round']} target "
              f"{r['target']:5} -> {r['words']:5} {'ok ' if r['within'] else 'MISS'} "
              f"{[(t['asked'], t['words']) for t in r['tries']]}"
              f"{'  (stopped by cap)' if r['stopped_by_cap'] else ''}")
    print(f"Within range: {sum(r['within'] for r in rows)} of {len(rows)}. "
          f"Spent ${client.spend.spent:.4f}.")
    write_json(RUNS / "step6_length" / "condense_check.json", {"rows": rows,
                                                               "spent_usd": client.spend.spent})


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--max-usd", type=float)
    asyncio.run(run(ap.parse_args()))


if __name__ == "__main__":
    main()

"""Label every summary and every reader answer of a results folder with the AI judge (Step 5/6/7).

PAID. One call per summary (all chains probed after that round, plus the round-1 original
statements of H7) and one call per reader round (all its answers), exactly as validated in Step 5
(PREREGISTRATION 13.2 items 16 to 19). An empty summary gets D for every chain without a call.

    python scripts/run_judge.py --out judge_validation --dry-run
    python scripts/run_judge.py --out judge_validation --max-usd 1
    python scripts/run_judge.py --out step6_ledger --what summaries --prompts ledger,generic

Before a paid run the script downloads OpenRouter's model list (free) and stops if the judge's ID
now points to another dated version. Results already written are skipped (no call is paid twice;
raw responses are also kept in runs/cache/). Output, next to the inputs:
runs/<out>/judge/summaries/<model>/<prompt>/<session>_rep<r>.json
runs/<out>/judge/reader/<condition>/<reader>/<model>/<prompt>/<session>_rep<r>.json
runs/<out>/judge/baselines/<kind>/<reader>/<session>.json          (full- and no-history)
runs/<out>/judge/first_drafts/<model>/<prompt>/<session>_rep<r>.json  (Gemini CLI first drafts,
    exploratory; only on the plan's exploratory sessions, PREREGISTRATION 13.2 items 15 and 24)

runs/<out>/judge/snapshot_only/<model>/<prompt>/<session>_rep<r>.json  (summaries with a Gemini
    CLI scratchpad, labelled on the <state_snapshot> alone; a sensitivity check, PREREGISTRATION
    13.2 item 16(e); only with --what snapshot_only)

--what chooses among summaries, reader, baselines, first_drafts (default: all four), and
snapshot_only.

Judge repeat (Step 11, PREREGISTRATION 13.2 item 28): --repeat TAG labels the selected summaries
again with the same requests under a new cache tag, so the judge is really called again, and
writes runs/<out>/judge_repeat/<TAG>/summaries/<model>/<prompt>/<session>_rep<r>.json. The first
labels stay where they are. --models, --sessions and --replicates narrow the summaries.

    python scripts/run_judge.py --out experiment --what summaries --repeat repeat1 \
        --models anthropic/claude-haiku-5.5,openai/gpt-6-luna,deepseek/deepseek-v4.1-flash-1017,qwen/qwen4-35b-a3b \
        --prompts generic,ledger --sessions <the 16 extension sessions> --replicates 1 --dry-run
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

from _common import RUNS, confirm_spend, git_commit, read_json, write_json
from make_label_set import skeleton
from run_judge_validation import judge_entry, version_problem

from stale.experiment import exploratory_sessions, load_experiment, routing
from stale.judge import (call_cost, empty_summary_labels, load_judge_config, parse_labels,
                         reader_items, reader_messages, summary_items, summary_messages)
from stale.llm import (BudgetExceeded, OpenRouterClient, fetch_models, load_latest_prices,
                       message_text, save_models_snapshot)


def keep_file(d: dict, sel: dict | None) -> bool:
    """True if a compaction file passes the --models/--sessions/--replicates filters."""
    if not sel:
        return True
    return ((not sel.get("models") or d["model"] in sel["models"])
            and (not sel.get("sessions") or d["session_id"] in sel["sessions"])
            and (not sel.get("replicates") or int(d.get("replicate") or 1) in sel["replicates"]))


def repeat_salt(repeat: str | None, attempt: int) -> str:
    """Cache salt of a judge call: "" and "retryN" as in the main run; with a repeat tag, the tag
    (and "tag|retryN"), so the call is not served from the cache of the first labels."""
    base = "" if attempt == 0 else f"retry{attempt}"
    if not repeat:
        return base
    return repeat if attempt == 0 else f"{repeat}|{base}"


def summary_jobs(out: Path, jcfg: dict, prompts: set | None, overwrite: bool,
                 sel: dict | None = None, repeat: str | None = None) -> list[dict]:
    jobs = []
    root = out / "judge_repeat" / repeat / "summaries" if repeat else out / "judge" / "summaries"
    for f in sorted((out / "compactions").glob("*/*/s[0-9][0-9][0-9]_rep*.json")):
        d = read_json(f)
        if prompts and d["prompt"] not in prompts:
            continue
        if not keep_file(d, sel):
            continue
        dest = root / f.relative_to(out / "compactions")
        if dest.exists() and not overwrite:
            continue
        sk = skeleton(d["session_id"])
        rounds = []
        for rd in d["rounds"]:
            items = summary_items(sk, rd["round"])
            rounds.append({"round": rd["round"], "items": items, "empty": not rd["summary"].strip(),
                           "messages": summary_messages(jcfg, sk, rd["round"], rd["summary"],
                                                        items)})
        jobs.append({"kind": "summary", "src": f, "dest": dest, "meta": d, "rounds": rounds})
    return jobs


def first_draft_jobs(out: Path, jcfg: dict, prompts: set | None, overwrite: bool) -> list[dict]:
    """Gemini CLI first drafts (written before the tool's check call), labelled like summaries."""
    cfg = load_experiment()
    fd = cfg["exploratory_first_draft"]
    jobs = []
    for f in sorted((out / "compactions").glob("*/*/s[0-9][0-9][0-9]_rep*.json")):
        d = read_json(f)
        if cfg["prompts"][d["prompt"]]["layout"] != fd["layout"] or \
                (prompts and d["prompt"] not in prompts):
            continue
        if not exploratory_sessions(cfg, [{"session_id": d["session_id"], "split": d["split"]}]):
            continue
        dest = out / "judge" / "first_drafts" / f.relative_to(out / "compactions")
        if dest.exists() and not overwrite:
            continue
        sk = skeleton(d["session_id"])
        rounds = []
        for rd in d["rounds"]:
            if rd["round"] not in fd["rounds"] or "first_draft" not in rd:
                continue
            items = summary_items(sk, rd["round"])
            text = rd["first_draft"] or ""
            rounds.append({"round": rd["round"], "items": items, "empty": not text.strip(),
                           "messages": summary_messages(jcfg, sk, rd["round"], text, items)})
        if rounds:
            jobs.append({"kind": "summary", "condition": "first_draft", "src": f, "dest": dest,
                         "meta": d, "rounds": rounds})
    return jobs


def snapshot_text(summary: str) -> str | None:
    """A Gemini CLI summary without its scratchpad: only the <state_snapshot> block.

    None when the summary has no scratchpad (then the snapshot-only text is the whole summary
    and there is nothing to relabel)."""
    if "<scratchpad>" not in summary:
        return None
    i, j = summary.find("<state_snapshot>"), summary.rfind("</state_snapshot>")
    if i < 0:
        return None
    return summary[i:j + len("</state_snapshot>")] if j > i else summary[i:]


def snapshot_jobs(out: Path, jcfg: dict, prompts: set | None, overwrite: bool) -> list[dict]:
    """Snapshot-only labels of the summaries that contain a scratchpad: a sensitivity check
    (PREREGISTRATION 13.2 item 16(e)). Only those rounds are labelled; the main labels keep the
    whole text."""
    jobs = []
    for f in sorted((out / "compactions").glob("*/*/s[0-9][0-9][0-9]_rep*.json")):
        d = read_json(f)
        if prompts and d["prompt"] not in prompts:
            continue
        dest = out / "judge" / "snapshot_only" / f.relative_to(out / "compactions")
        if dest.exists() and not overwrite:
            continue
        sk = skeleton(d["session_id"])
        rounds = []
        for rd in d["rounds"]:
            text = snapshot_text(rd["summary"])
            if text is None:
                continue
            items = summary_items(sk, rd["round"])
            rounds.append({"round": rd["round"], "items": items, "empty": not text.strip(),
                           "messages": summary_messages(jcfg, sk, rd["round"], text, items)})
        if rounds:
            jobs.append({"kind": "summary", "condition": "snapshot_only", "src": f, "dest": dest,
                         "meta": d, "rounds": rounds})
    return jobs


def baseline_jobs(out: Path, jcfg: dict, overwrite: bool) -> list[dict]:
    """Reader answers of the full-history and no-history baselines."""
    jobs = []
    for f in sorted((out / "baselines").glob("*/*/s[0-9][0-9][0-9].json")):
        d = read_json(f)
        dest = out / "judge" / "baselines" / f.relative_to(out / "baselines")
        if dest.exists() and not overwrite:
            continue
        sk = skeleton(d["session_id"])
        rounds = []
        for rd in d["rounds"]:
            items = reader_items(sk, rd["answers"])
            rounds.append({"round": rd["round"], "items": items, "empty": not items,
                           "messages": reader_messages(jcfg, sk, rd["round"], items)})
        jobs.append({"kind": "reader", "src": f, "dest": dest, "meta": d, "rounds": rounds})
    return jobs


def reader_jobs(out: Path, jcfg: dict, prompts: set | None, overwrite: bool) -> list[dict]:
    jobs = []
    for f in sorted((out / "reader").glob("*/*/*/*/s[0-9][0-9][0-9]_rep*.json")):
        d = read_json(f)
        if prompts and d.get("prompt") not in prompts:
            continue
        dest = out / "judge" / "reader" / f.relative_to(out / "reader")
        if dest.exists() and not overwrite:
            continue
        sk = skeleton(d["session_id"])
        rounds = []
        for rd in d["rounds"]:
            items = reader_items(sk, rd["answers"])
            rounds.append({"round": rd["round"], "items": items, "empty": not items,
                           "messages": reader_messages(jcfg, sk, rd["round"], items)})
        jobs.append({"kind": "reader", "src": f, "dest": dest, "meta": d, "rounds": rounds})
    return jobs


def estimate(jobs: list[dict], entry: dict, jcfg: dict) -> tuple[int, float]:
    e = jcfg["estimate"]
    n = t_in = t_out = 0
    for j in jobs:
        for r in j["rounds"]:
            if r["empty"]:
                continue
            n += 1
            t_in += sum(len(m["content"]) for m in r["messages"]) / 4
            t_out += e["summary_call_output"] if j["kind"] == "summary" else e["reader_call_output"]
    return n, call_cost(entry["price"], t_in, t_out)


async def run(args) -> None:
    out = RUNS / args.out
    jcfg = load_judge_config()
    entry = judge_entry(jcfg, args.fallback)
    prompts = set(args.prompts.split(",")) if args.prompts else None
    what = set(args.what.split(","))
    sel = {"models": set(args.models.split(",")) if args.models else None,
           "sessions": set(args.sessions.split(",")) if args.sessions else None,
           "replicates": {int(r) for r in args.replicates.split(",")} if args.replicates
           else None}
    if args.repeat and what != {"summaries"}:
        raise SystemExit("--repeat labels summaries only: use --what summaries.")
    if any(sel.values()) and what != {"summaries"}:
        raise SystemExit("--models, --sessions and --replicates filter summaries only: use "
                         "--what summaries.")
    jobs = []
    if "summaries" in what:
        jobs += summary_jobs(out, jcfg, prompts, args.overwrite, sel, args.repeat)
    if "reader" in what:
        jobs += reader_jobs(out, jcfg, prompts, args.overwrite)
    if "baselines" in what and not prompts:
        jobs += baseline_jobs(out, jcfg, args.overwrite)
    if "first_drafts" in what:
        jobs += first_draft_jobs(out, jcfg, prompts, args.overwrite)
    if "snapshot_only" in what:
        jobs += snapshot_jobs(out, jcfg, prompts, args.overwrite)
    n_calls, usd = estimate(jobs, entry, jcfg)
    n_sum = sum(j["kind"] == "summary" for j in jobs)
    print(f"Judge {entry['id']} on runs/{args.out}"
          f"{f' (repeat {args.repeat!r})' if args.repeat else ''}: {n_sum} summary files, "
          f"{len(jobs) - n_sum} reader files to label; {n_calls} calls, about ${usd:.3f}")
    if args.dry_run or not jobs:
        return

    models = fetch_models()
    snap = save_models_snapshot(models, RUNS)
    problem = version_problem(entry, models)
    if problem:
        raise SystemExit(f"Stopped: {problem}. A judge change must be logged in the "
                         "pre-registration first.")
    if not confirm_spend(args.max_usd, usd):
        return
    prices, _ = load_latest_prices(RUNS)
    client = OpenRouterClient(runs_dir=RUNS, max_usd=args.max_usd, prices=prices,
                              env_path=RUNS.parent / ".env")
    # The judge's host answers 502 when many calls arrive at once: still 3 retries
    # (pre-registration 10), but with longer waits.
    client.retry_delays = (10.0, 30.0, 90.0)
    st = jcfg["settings"]
    extra = dict(routing(entry.get("provider"), None))
    if entry.get("reasoning"):
        extra["reasoning"] = entry["reasoning"]
    sem = asyncio.Semaphore(args.concurrency)
    slug = entry["id"].replace("/", "__")

    async def label_round(j: dict, r: dict) -> dict:
        if r["empty"]:
            labels = empty_summary_labels(r["items"]) if j["kind"] == "summary" else {}
            return {"round": r["round"], "labels": labels, "problems": [], "calls": []}
        res = {"round": r["round"], "calls": []}
        tag = f"{j['meta']['session_id']}:{j['meta'].get('model') or j['meta'].get('compactor')}"
        if j.get("condition"):
            tag += f":{j['condition']}"
        if args.repeat:
            tag += f":repeat-{args.repeat}"
        for attempt in range(2):  # one retry (new request) if a label is missing
            async with sem:
                rec = await client.chat(entry["id"], r["messages"],
                                        f"judge:{slug}:{j['kind']}:{tag}:r{r['round']}",
                                        max_tokens=st["max_tokens"],
                                        temperature=st["temperature"], json_mode=st["json"],
                                        extra_body=extra,
                                        salt=repeat_salt(args.repeat, attempt))
            labels, problems = parse_labels(message_text(rec), r["items"], j["kind"])
            resp = rec.get("response") or {}
            res["calls"].append({"request_hash": rec["request_hash"],
                                 "provider": resp.get("provider"), "model": resp.get("model"),
                                 "cost_usd": rec.get("cost_usd"), "problems": problems})
            res.update(labels=labels, problems=problems)
            if len(labels) == len(r["items"]):
                break
        return res

    failures: list[dict] = []

    async def label_file(j: dict) -> int:
        try:
            rounds = await asyncio.gather(*(label_round(j, r) for r in j["rounds"]))
        except BudgetExceeded:
            raise
        except Exception as exc:  # noqa: BLE001  (e.g. a host error after the retries)
            failures.append({"file": str(j["src"].relative_to(RUNS.parent)).replace("\\", "/"),
                             "kind": j["kind"], "condition": j.get("condition"),
                             "error": f"{type(exc).__name__}: {exc}"[:300],
                             "time": time.strftime("%Y-%m-%dT%H:%M:%S")})
            print(f"  FAILED {failures[-1]['file']}: {failures[-1]['error']}")
            return 0
        m = j["meta"]
        write_json(j["dest"], {
            "schema": "stale-judge/1", "kind": j["kind"], "source": str(j["src"].relative_to(
                RUNS.parent)).replace("\\", "/"),
            "session_id": m["session_id"], "model": m.get("model") or m.get("compactor"),
            "prompt": m.get("prompt"), "replicate": m.get("replicate"),
            "condition": j.get("condition") or m.get("condition"), "reader": m.get("reader"),
            "judge": entry["id"], "judge_version": entry.get("version"),
            "judge_host": entry.get("provider"), "judge_reasoning": entry.get("reasoning"),
            "labelled_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "git_commit": git_commit(),
            **({"repeat": args.repeat} if args.repeat else {}), "rounds": rounds})
        return sum(len(r["problems"]) for r in rounds)

    n_problems = sum(await asyncio.gather(*(label_file(j) for j in jobs)))
    if failures:
        with open(out / "judge_failures.jsonl", "a", encoding="utf-8", newline="\n") as fh:
            for f in failures:
                fh.write(json.dumps(f) + "\n")
        print(f"{len(failures)} file(s) failed and were not written (logged in "
              f"runs/{args.out}/judge_failures.jsonl); run the same command again to retry them.")
    print(f"Labelled {len(jobs) - len(failures)} files; {n_problems} label problems. Spent "
          f"${client.spend.spent:.4f} on {client.spend.calls} calls ({client.spend.cached} from "
          f"cache). Prices: {snap.name}.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="results folder under runs/")
    ap.add_argument("--what", default="summaries,reader,baselines,first_drafts",
                    help="any of summaries, reader, baselines, first_drafts, snapshot_only "
                         "(comma-separated)")
    ap.add_argument("--prompts", help="only these prompts (comma-separated)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-usd", type=float)
    ap.add_argument("--overwrite", action="store_true", help="label files already labelled")
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--fallback", action="store_true", help="use the backup judge")
    ap.add_argument("--repeat", help="label the summaries again under this tag (judge repeat, "
                    "PREREGISTRATION 13.2 item 28); results go to runs/<out>/judge_repeat/<tag>/")
    ap.add_argument("--models", help="only summaries from these compactor models")
    ap.add_argument("--sessions", help="only these sessions (comma-separated ids)")
    ap.add_argument("--replicates", help="only these replicates, e.g. 1 or 1,2")
    asyncio.run(run(ap.parse_args()))


if __name__ == "__main__":
    main()

"""Label the hand-labelled validation items with the AI judge (Step 5, pre-registration 9.3).

PAID, small: 32 summary calls and one call per reader round that holds a sampled answer (about
80). About $0.06 for Muse Ember.

    python scripts/run_judge_validation.py --dry-run
    python scripts/run_judge_validation.py --max-usd 0.20
    python scripts/run_judge_validation.py --fallback --max-usd 0.20   # only if Muse Ember fails

The judge gets exactly the calls of the main run: one call per summary with every fact probed
after that round (only the sampled facts are scored), and one call per reader round with all of
its answers (only the sampled answer is scored). It never sees the model, the prompt or anyone's
labels. Settings: configs/judge.yaml (PREREGISTRATION 13.2 items 17 and 18). Before a paid run the
script downloads OpenRouter's model list (free) and stops if the judge's ID now points to another
dated version.

Raw responses: runs/cache/ (as for every call). Labels:
runs/judge_validation/judge_labels/<judge>_<label-set fingerprint>.json
"""
from __future__ import annotations

import argparse
import asyncio
import time

from _common import RUNS, confirm_spend, git_commit, read_json, write_json
from make_label_set import reader_file, skeleton

from stale.experiment import routing
from stale.judge import (call_cost, empty_summary_labels, load_judge_config, parse_labels,
                         reader_items, reader_messages, summary_items, summary_messages)
from stale.llm import (OpenRouterClient, fetch_models, load_latest_prices, message_text,
                       save_models_snapshot)

LABELLING = RUNS / "judge_validation" / "labelling"
OUT = RUNS / "judge_validation" / "judge_labels"
CONCURRENCY = 6


def judge_entry(jcfg: dict, fallback: bool) -> dict:
    return dict((jcfg["fallback"] if fallback else jcfg["candidates"])[0])


def version_problem(entry: dict, models: list[dict]) -> str | None:
    """None if the judge's ID still points to the dated version fixed in the design."""
    want = entry.get("version")
    have = next((m.get("canonical_slug") for m in models if m["id"] == entry["id"]), None)
    if have is None:
        return f"{entry['id']} is not in OpenRouter's model list"
    if want and have != want:
        return f"{entry['id']}: the design uses {want}, but OpenRouter now serves {have}"
    return None


def build_calls(jcfg: dict) -> tuple[list[dict], dict, str]:
    """The judge calls for the label set, and which sampled item each call scores."""
    ls = read_json(LABELLING / "label_set.json")
    key = read_json(LABELLING / "label_key.json")["items"]
    pages = {p["page"]: p for p in ls["pages"]}
    calls: dict[tuple, dict] = {}
    for b in ls["items"]:
        k, src = b["round"], key[b["id"]]
        sk = skeleton(b["session_id"])
        if b["kind"] == "summary":
            ck = ("summary", src["source"], k)
            if ck not in calls:
                text = pages[b["page"]]["summary"]
                rd = next(r for r in read_json(RUNS.parent / src["source"])["rounds"]
                          if r["round"] == k)
                assert rd["summary"] == text, f"{b['id']}: summary differs from its source file"
                items = summary_items(sk, k)
                calls[ck] = {"kind": "summary", "name": f"{b['page']}", "items": items,
                             "messages": summary_messages(jcfg, sk, k, text, items),
                             "empty": not text.strip(), "scores": {}}
        else:
            f = reader_file(src["pool"], src["model"], src["prompt"], b["session_id"],
                            src["replicate"])
            ck = ("reader", str(f), k)
            if ck not in calls:
                answers = next(r for r in read_json(f)["rounds"] if r["round"] == k)["answers"]
                items = reader_items(sk, answers)
                calls[ck] = {"kind": "reader", "name": f"{b['page']}", "items": items,
                             "messages": reader_messages(jcfg, sk, k, items), "empty": False,
                             "scores": {}}
            it = next(i for i in calls[ck]["items"] if i["id"] == b["judge_id"])
            assert it["answer"] == (b["answer"] or ""), f"{b['id']}: answer differs from its file"
        ids = {i["id"] for i in calls[ck]["items"]}
        assert b["judge_id"] in ids, f"{b['id']}: {b['judge_id']} is not in its judge call"
        calls[ck]["scores"][b["judge_id"]] = b["id"]
    return list(calls.values()), key, ls["fingerprint"]


def estimate(calls: list[dict], entry: dict, jcfg: dict) -> tuple[float, int, int]:
    e = jcfg["estimate"]
    t_in = sum(len(m["content"]) for c in calls if not c["empty"] for m in c["messages"]) / 4
    t_out = sum(e["summary_call_output"] if c["kind"] == "summary" else e["reader_call_output"]
                for c in calls if not c["empty"])
    return call_cost(entry["price"], t_in, t_out), int(t_in), int(t_out)


async def run(args) -> None:
    jcfg = load_judge_config()
    entry = judge_entry(jcfg, args.fallback)
    calls, key, fp = build_calls(jcfg)
    n_sum = sum(c["kind"] == "summary" for c in calls)
    usd, t_in, t_out = estimate(calls, entry, jcfg)
    print(f"Judge {entry['id']} (host {entry.get('provider') or 'any'}, reasoning "
          f"{entry.get('reasoning')}), label set {fp}")
    print(f"{len(calls)} calls: {n_sum} summary calls, {len(calls) - n_sum} reader calls; "
          f"{sum(len(c['scores']) for c in calls)} scored items")
    print(f"About {t_in:,} input and {t_out:,} output tokens (reasoning included): "
          f"about ${usd:.3f} at ${entry['price'][0]:.2f} / ${entry['price'][1]:.2f} per 1M")
    if args.dry_run:
        return

    models = fetch_models()
    snap = save_models_snapshot(models, RUNS)
    problem = version_problem(entry, models)
    if problem:
        raise SystemExit(f"Stopped: {problem}. A judge change must be logged in the "
                         "pre-registration first.")
    print(f"Version check passed ({entry.get('version') or entry['id']}); prices: {snap.name}")
    if not confirm_spend(args.max_usd, usd):
        return
    prices, _ = load_latest_prices(RUNS)
    client = OpenRouterClient(runs_dir=RUNS, max_usd=args.max_usd, prices=prices,
                              env_path=RUNS.parent / ".env")
    st = jcfg["settings"]
    extra = dict(routing(entry.get("provider"), None))
    if entry.get("reasoning"):
        extra["reasoning"] = entry["reasoning"]
    sem = asyncio.Semaphore(CONCURRENCY)
    slug = entry["id"].replace("/", "__")

    async def one(c: dict) -> dict:
        row = {"kind": c["kind"], "name": c["name"], "n_items": len(c["items"]),
               "scores": c["scores"]}
        if c["empty"]:
            row.update(labels=empty_summary_labels(c["items"]), problems=[], attempts=0)
            return row
        for attempt in range(2):  # one retry (new request) if a scored label is missing
            async with sem:
                rec = await client.chat(entry["id"], c["messages"],
                                        f"judge_validation:{slug}:{c['kind']}:{c['name']}",
                                        max_tokens=st["max_tokens"], temperature=st["temperature"],
                                        json_mode=st["json"], extra_body=extra,
                                        salt="" if attempt == 0 else f"retry{attempt}")
            labels, problems = parse_labels(message_text(rec), c["items"], c["kind"])
            resp = rec.get("response") or {}
            usage = resp.get("usage") or {}
            row.setdefault("calls", []).append({
                "request_hash": rec["request_hash"], "provider": resp.get("provider"),
                "model_resolved": resp.get("model"), "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "reasoning_tokens": (usage.get("completion_tokens_details") or {})
                .get("reasoning_tokens"), "cost_usd": rec.get("cost_usd"),
                "problems": problems})
            row.update(labels=labels, problems=problems, attempts=attempt + 1)
            if all(j in labels for j in c["scores"]):
                break
        return row

    rows = await asyncio.gather(*(one(c) for c in calls))
    out_labels, problems = {}, []
    for r in rows:
        for jid, hid in r["scores"].items():
            lab = r["labels"].get(jid)
            if lab is None:
                problems.append(f"{hid} ({r['name']} {jid}): no label after {r['attempts']} tries")
                continue
            out_labels[hid] = {"label": lab["label"], "flags": lab["flags"],
                               "evidence": lab.get("evidence", ""), "call": r["name"],
                               "judge_id": jid}
    resolved = sorted({c["model_resolved"] for r in rows for c in r.get("calls", [])
                       if c["model_resolved"]})
    providers = sorted({c["provider"] for r in rows for c in r.get("calls", []) if c["provider"]})
    path = OUT / f"{slug}_{fp}.json"
    write_json(path, {
        "judge": entry["id"], "version": entry.get("version"), "host": entry.get("provider"),
        "reasoning": entry.get("reasoning"), "settings": st, "price_per_1m": entry["price"],
        "label_set": fp, "run_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "git_commit": git_commit(), "models_snapshot": snap.name,
        "providers_seen": providers, "models_resolved": resolved,
        "spent_usd": client.spend.spent, "n_calls": client.spend.calls,
        "n_cached": client.spend.cached, "problems": problems, "labels": out_labels,
        "calls": [{k: v for k, v in r.items() if k != "scores"} | {"scores": r["scores"]}
                  for r in rows]})
    print(f"\n{len(out_labels)} of {sum(len(c['scores']) for c in calls)} items labelled; "
          f"{len(problems)} problems. Providers: {', '.join(providers) or '-'}; "
          f"versions: {', '.join(resolved) or '-'}")
    for p in problems:
        print("  " + p)
    print(f"Spent ${client.spend.spent:.4f} on {client.spend.calls} calls "
          f"({client.spend.cached} from cache). Saved to {path.relative_to(RUNS.parent)}.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="count calls and cost; no API call")
    ap.add_argument("--max-usd", type=float, help="spending cap for this run")
    ap.add_argument("--fallback", action="store_true",
                    help="validate the backup judge (only after Muse Ember fails, item 17)")
    asyncio.run(run(ap.parse_args()))


if __name__ == "__main__":
    main()

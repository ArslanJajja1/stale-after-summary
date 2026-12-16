"""Results of the two Step 11 checks (free; reads saved labels, no API calls).

    python scripts/analyze_step11_checks.py

PREREGISTRATION 13.2 item 28; both checks are exploratory.

(A) Judge repeat. The judge labelled the replicate-1 summaries of the stability set a second time
    (runs/experiment/judge_repeat/<tag>/). For every fact of those summaries, does the second label
    differ from the first? This is compared with how often two compaction replicates of the same
    fact differ (each judged once), on the facts of the RQ5 stability check. The replicate part
    needs no new data. The script first reproduces the RQ5 flip rate in results.json.

(B) GPT-6.2 Sol with the generic prompt (runs/step11_sol_generic/). C, S+B+M and D of revised
    facts, the gap to repeated controls (R0r), and the reader's wrong answers, against Sol's Codex
    CLI run and the other five models' generic prompt on the same 16 sessions. Exclusions come
    from the main run's full-history reader.

Both parts are skipped, with a note, if their labels are not there yet. Writes
runs/experiment/analysis/step11_checks.json and step11_checks.md.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from _common import RUNS, read_json, write_json
from make_label_set import skeleton

from stale.experiment import load_experiment
from stale.judge import reader_items, summary_items
from stale.stats import diff_ci, rate_ci

SOL = "openai/gpt-6.2-sol"
WRONG = {"Stale", "Confabulated", "Hedged-wrong"}


def load_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def fact_labels(judge_file: dict) -> dict[tuple[int, str], str]:
    """(round, chain_id) -> label, for the fact items of one judged summary file."""
    sk = skeleton(judge_file["session_id"])
    out = {}
    for rd in judge_file["rounds"]:
        for it in summary_items(sk, rd["round"]):
            lab = rd["labels"].get(it["id"])
            if it["item"] == "fact" and lab is not None:
                out[(rd["round"], it["chain_id"])] = lab["label"]
    return out


def kappa(pairs: list[tuple[str, str]]) -> float | None:
    """Cohen's kappa for two labelings of the same items."""
    n = len(pairs)
    if not n:
        return None
    po = sum(a == b for a, b in pairs) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return None if pe == 1 else (po - pe) / (1 - pe)


def part_a(cfg: dict, S: list[dict], results: dict, repeat_dir: Path) -> dict:
    core = set(cfg["plan"]["core_models"])
    ext = set(cfg["plan"]["extension_sessions"])
    prompts = set(cfg["plan"]["stability"]["prompts"])
    reps: dict = defaultdict(dict)
    for r in S:
        if (r["text"] == "final" and r["model"] in core and r["session"] in ext
                and r["prompt"] in prompts and r["excluded"] == "0"):
            reps[(r["model"], r["prompt"], r["session"], int(r["round"]), r["chain_id"])][
                int(r["replicate"])] = r["label"]
    full = {k: v for k, v in reps.items() if len(v) >= 3}

    # self-check: the RQ5 flip rate of results.json
    flip = rate_ci([{"session": k[2], "v": float(len(set(v.values())) > 1)}
                    for k, v in full.items()], lambda r: r["v"])
    want = results["stability"]["flip"]
    if len(full) != results["stability"]["chains"] or abs(flip["rate"] - want["rate"]) > 1e-12:
        raise SystemExit(f"Self-check failed: RQ5 flip {flip['rate']} on {len(full)} chains, "
                         f"results.json {want['rate']} on {results['stability']['chains']}.")

    rows = []
    for k, v in full.items():
        for a, b in combinations(sorted(v), 2):
            rows.append({"session": k[2], "group": "replicates", "first": v[a], "second": v[b]})
    out = {"facts": len(full), "rq5_flip_reproduced": flip}
    files = sorted(repeat_dir.glob("*/*/s[0-9][0-9][0-9]_rep1.json")) if repeat_dir.exists() \
        else []
    if files:
        seen = 0
        for f in files:
            d = read_json(f)
            labs = fact_labels(d)
            for (k_round, chain), lab in labs.items():
                key = (d["model"], d["prompt"], d["session_id"], k_round, chain)
                if key in full:
                    seen += 1
                    rows.append({"session": d["session_id"], "group": "judge",
                                 "first": full[key][1], "second": lab})
        out["repeat_files"] = len(files)
        out["repeat_facts"] = seen
        out["repeat_facts_expected"] = len(full)
    else:
        out["note"] = f"judge repeat not found in {repeat_dir.relative_to(RUNS.parent)}; " \
                      "only the replicate part is computed"

    def differ(r):
        return float(r["first"] != r["second"])

    def c_differ(r):
        return float((r["first"] == "C") != (r["second"] == "C"))

    for g in ("replicates", "judge"):
        x = [r for r in rows if r["group"] == g]
        if not x:
            continue
        pairs = [(r["first"], r["second"]) for r in x]
        out[g] = {"pairs": len(x), "differ": rate_ci(x, differ), "c_differ": rate_ci(x, c_differ),
                  "kappa": kappa(pairs),
                  "changes": dict(Counter(f"{a}->{b}" for a, b in pairs if a != b).most_common())}
    if "judge" in out:
        out["judge_minus_replicates"] = {
            "differ": diff_ci(rows, differ, lambda r: r["group"], "judge", "replicates"),
            "c_differ": diff_ci(rows, c_differ, lambda r: r["group"], "judge", "replicates")}
    return out


def part_b(cfg: dict, S: list[dict], R: list[dict], sol_out: Path) -> dict:
    ext = set(cfg["plan"]["extension_sessions"])
    excluded = {(r["session"], int(r["round"]), r["chain_id"]): r["excluded"] == "1" for r in S}
    chain = {(r["session"], r["chain_id"]): r for r in S}
    rows = []
    for r in S:
        if r["text"] == "final" and r["session"] in ext and r["replicate"] == "1" and \
                r["excluded"] == "0" and (r["prompt"] == "generic" or r["model"] == SOL):
            rows.append({"session": r["session"], "who": f"{r['model']}|{r['prompt']}",
                         "round": int(r["round"]), "type": r["type"], "group": r["group"],
                         "revised": r["revised"] == "1", "label": r["label"]})
    jdir = sol_out / "judge" / "summaries" / SOL.replace("/", "__") / "generic"
    files = sorted(jdir.glob("s[0-9][0-9][0-9]_rep1.json")) if jdir.exists() else []
    for f in files:
        d = read_json(f)
        for (k, cid), lab in fact_labels(d).items():
            if excluded.get((d["session_id"], k, cid), True):
                continue
            c = chain[(d["session_id"], cid)]
            rows.append({"session": d["session_id"], "who": f"{SOL}|generic", "round": k,
                         "type": c["type"], "group": c["group"], "revised": c["revised"] == "1",
                         "label": lab})
    out = {"sol_generic_files": len(files)}
    if not files:
        out["note"] = f"no Sol generic labels in {jdir.relative_to(RUNS.parent)} yet; only the " \
                      "comparison rows are computed"

    def is_c(r):
        return float(r["label"] == "C")

    by_who = {}
    for who in sorted({r["who"] for r in rows}):
        x = [r for r in rows if r["who"] == who]
        rev = [r for r in x if r["revised"]]
        by_who[who] = {
            "C": rate_ci(rev, is_c),
            "SBM": rate_ci(rev, lambda r: float(r["label"] in ("S", "B", "M"))),
            "D": rate_ci(rev, lambda r: float(r["label"] == "D")),
            # as in the paper (Figure 3): round-1 chains after round 1
            "gap_vs_R0r": diff_ci([r for r in x if r["round"] == 1 and r["group"] == "round1"],
                                  is_c, lambda r: "rev" if r["revised"] else
                                  ("R0r" if r["type"] == "R0r" else None), "rev", "R0r"),
            "C_by_round": {k: rate_ci([r for r in rev if r["round"] == k], is_c)
                           for k in (1, 2, 3)}}
    out["summaries"] = by_who
    if files:
        out["sol_generic_minus_codex"] = diff_ci(
            [r for r in rows if r["revised"] and r["who"].startswith(SOL)], is_c,
            lambda r: r["who"].split("|")[1], "generic", "codex_cli")

    # reader: wrong answers about revised facts (fixed reader)
    rrows = [{"session": r["session"], "who": f"{r['model']}|{r['prompt']}", "label": r["label"]}
             for r in R if r["condition"] == "summary" and r["reader_role"] == "fixed"
             and r["session"] in ext and r["replicate"] == "1" and r["excluded"] == "0"
             and r["revised"] == "1" and (r["prompt"] == "generic" or r["model"] == SOL)]
    rdir = sol_out / "judge" / "reader" / "summary_batched" / \
        cfg["reader"]["id"].replace("/", "__") / SOL.replace("/", "__") / "generic"
    for f in sorted(rdir.glob("s[0-9][0-9][0-9]_rep1.json")) if rdir.exists() else []:
        d = read_json(f)
        src = read_json(RUNS.parent / d["source"])
        sk = skeleton(d["session_id"])
        for rd, srd in zip(d["rounds"], src["rounds"]):
            for it in reader_items(sk, srd["answers"]):
                lab = rd["labels"].get(it["id"])
                c = chain.get((d["session_id"], it["chain_id"]))
                if lab is None or c is None or c["revised"] != "1" or \
                        excluded.get((d["session_id"], rd["round"], it["chain_id"]), True):
                    continue
                rrows.append({"session": d["session_id"], "who": f"{SOL}|generic",
                              "label": lab["label"]})
    out["reader_wrong"] = {who: rate_ci([r for r in rrows if r["who"] == who],
                                        lambda r: float(r["label"] in WRONG))
                           for who in sorted({r["who"] for r in rrows})}
    return out


def pct(x: dict | None) -> str:
    if not x or x.get("rate") is None:
        return "n/a"
    return f"{100 * x['rate']:.1f} [{100 * x['low']:.1f}, {100 * x['high']:.1f}] (n={x['n']})"


def dpp(x: dict | None) -> str:
    if not x or x.get("diff") is None:
        return "n/a"
    return f"{100 * x['diff']:+.1f} [{100 * x['low']:+.1f}, {100 * x['high']:+.1f}]"


def report(res: dict) -> str:
    a, b = res["A_judge_repeat"], res["B_sol_generic"]
    L = ["# Step 11 checks (exploratory; PREREGISTRATION 13.2 item 28)", "",
         "## A. Judge repeat vs. compaction replicates (stability set, replicate 1)", "",
         f"RQ5 flip rate reproduced: {pct(a['rq5_flip_reproduced'])} on {a['facts']} facts."]
    if a.get("note"):
        L.append(f"Note: {a['note']}.")
    for g in ("replicates", "judge"):
        if g in a:
            x = a[g]
            k = f"{x['kappa']:.3f}" if x["kappa"] is not None else "n/a"
            L.append(f"- {g}: pairs {x['pairs']}; any label differs {pct(x['differ'])}; "
                     f"C vs. not C differs {pct(x['c_differ'])}; kappa {k}")
    if "judge_minus_replicates" in a:
        j = a["judge_minus_replicates"]
        L.append(f"- judge minus replicates (pp): any label {dpp(j['differ'])}; C vs. not C "
                 f"{dpp(j['c_differ'])}")
        L.append(f"- repeat facts found: {a['repeat_facts']} of {a['repeat_facts_expected']}")
    L += ["", "## B. GPT-6.2 Sol with the generic prompt (revised facts, 16 sessions)", ""]
    if b.get("note"):
        L.append(f"Note: {b['note']}.")
    L.append("C, S+B+M and D: all rounds. Gap: round-1 facts after one compaction, as in "
             "Figure 3.\n")
    L.append("| Model and prompt | C | S+B+M | D | Gap vs. R0r (pp) |")
    L.append("|---|---|---|---|---|")
    for who, x in b["summaries"].items():
        L.append(f"| {who} | {pct(x['C'])} | {pct(x['SBM'])} | {pct(x['D'])} | "
                 f"{dpp(x['gap_vs_R0r'])} |")
    if "sol_generic_minus_codex" in b:
        L.append(f"\nSol generic minus Sol Codex CLI, C of revised facts (pp): "
                 f"{dpp(b['sol_generic_minus_codex'])}")
    L += ["", "Reader wrong answers about revised facts (fixed reader):"]
    for who, x in b["reader_wrong"].items():
        L.append(f"- {who}: {pct(x)}")
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repeat", default="repeat1", help="judge repeat tag")
    ap.add_argument("--sol-out", default="step11_sol_generic", help="folder under runs/")
    args = ap.parse_args()
    cfg = load_experiment()
    d = RUNS / "experiment" / "analysis"
    S = load_csv(d / "summary_labels.csv")
    R = load_csv(d / "reader_labels.csv")
    results = json.loads((d / "results.json").read_text(encoding="utf-8"))
    res = {"A_judge_repeat": part_a(cfg, S, results, RUNS / "experiment" / "judge_repeat" /
                                    args.repeat / "summaries"),
           "B_sol_generic": part_b(cfg, S, R, RUNS / args.sol_out)}
    write_json(d / "step11_checks.json", res)
    (d / "step11_checks.md").write_text(report(res), encoding="utf-8", newline="\n")
    print(report(res))


if __name__ == "__main__":
    main()

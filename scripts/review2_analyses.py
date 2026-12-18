"""Step 11, second review: analyses added on 2026-12-18 (free; no API calls).

    python scripts/review2_analyses.py --out experiment

Every analysis here was added after the confirmatory tests had been run, in answer to a second
journal-style review of the paper (PREREGISTRATION 13.2 item 34). They are exploratory or
descriptive and are labelled so in the paper. They use the same data as analyze_results.py and
extra_analyses.py (replicate 1, the six main prompts, final summaries, chains not excluded by the
full-history reader) and the same cluster bootstrap over sessions (2,000 resamples, fixed seed).
The script first checks that it reproduces the H1 effect in results.json exactly. results.json
and extra.json are not changed. Writes runs/<out>/analysis/review2.json and review2.md.

Contents (the review item each one answers is in brackets):
  headline           round-1 labels of revised facts and of both controls on four sets of
                     summaries: all six main prompts (the paper's headline), without the two
                     prompts written for this study (ledger and length-matched control), without
                     the filter-stopped summaries, and without both [A5, A7, E9]
  ranges             round-1 rates of revised facts by wording, by model, by prompt and by
                     revision type, so that the pooled rate can be printed with its range, and
                     the main-result figure can show intervals [A5, F2]
  position_controls  late vs. early last mention (H3) for revised facts and for the two controls:
                     is the position effect specific to revised facts? [A6]
  filter_stopped     what the summaries contain when Claude Haiku's content filter stopped the
                     first Gemini CLI call [A7]
  instruction_only   the instruction-only prompt against the generic prompt on the 16 extension
                     sessions: all tracked facts and rounds, and round-1 chains by round [E8]
  reader_dropped     the fixed reader on dropped facts, by revision type [A2]
  reader_by_label    the fixed reader's answers (correct, wrong, abstain) by the label of the
                     fact in the summary, with B and M taken together, for the reader figure [F3]
  validation_frame   how the 68,666 revised facts behind the third AI reference relate to the
                     71,702 revised facts of the confirmatory data [E6]
  cost_same_sessions cost of one three-round compaction sequence on the 16 extension sessions, by
                     model, with the Codex CLI prompt (the only prompt all six models share), and
                     for GPT-6.2 Sol with the generic prompt; the ratio of GPT-6.2 Sol to each
                     core model on the same sessions [A4]
"""
from __future__ import annotations

import argparse
from collections import Counter
from statistics import median

from _common import RUNS, read_json, write_json
from analyze_results import MAIN_PROMPTS, R_LABELS, REVISED, S_LABELS, dist, is_c, load, short

from stale.experiment import load_experiment
from stale.stats import diff_ci, rate_ci

ROUND1 = "round1"
OWN_PROMPTS = ("ledger", "length_control")          # written for this study
OTHER_PROMPTS = tuple(p for p in MAIN_PROMPTS if p not in OWN_PROMPTS)


def lab_is(*labels):
    return lambda r: 1.0 if r["label"] in labels else 0.0


SBM, DROP, STALE = lab_is("S", "B", "M"), lab_is("D"), lab_is("S")
WRONG = lab_is("Stale", "Confabulated", "Hedged-wrong")
ABSTAIN, CORRECT = lab_is("Abstain"), lab_is("Correct")
MEASURES = (("C", is_c), ("S", STALE), ("SBM", SBM), ("D", DROP))


def kind3(r):
    """revised / R0r / R0"""
    return "revised" if r["revised"] else r["type"]


def headline(S) -> dict:
    r1 = [r for r in S if r["round"] == 1 and r["group"] == ROUND1]
    sets = {
        "all_six_prompts": r1,
        "without_own_prompts": [r for r in r1 if r["prompt"] in OTHER_PROMPTS],
        "without_filter_stopped": [r for r in r1 if not r["filtered"]],
        "without_both": [r for r in r1 if r["prompt"] in OTHER_PROMPTS and not r["filtered"]],
        "production_prompts_only": [r for r in r1 if r["prompt"] in OTHER_PROMPTS
                                    and r["prompt"] != "generic"],
    }
    out = {}
    for name, rows in sets.items():
        o = {"labels": {}, "diff_vs_R0r": {}, "diff_vs_R0": {}}
        for g in ("revised", "R0r", "R0"):
            x = [r for r in rows if kind3(r) == g]
            o["labels"][g] = {**dist(x, S_LABELS), **{k: rate_ci(x, f) for k, f in MEASURES}}
        for ctrl in ("R0r", "R0"):
            x = [r for r in rows if kind3(r) in ("revised", ctrl)]
            o[f"diff_vs_{ctrl}"] = {k: diff_ci(x, f, kind3, "revised", ctrl) for k, f in MEASURES}
        out[name] = o
    return out


def ranges(S) -> dict:
    rev1 = [r for r in S if r["revised"] and r["round"] == 1 and r["group"] == ROUND1]

    def rates(rows):
        return {k: rate_ci(rows, f) for k, f in MEASURES}

    out = {"by_style": {s: rates([r for r in rev1 if r["style"] == s])
                        for s in ("explicit", "implicit")},
           "by_model": {short(m): rates([r for r in rev1 if r["model"] == m])
                        for m in sorted({r["model"] for r in rev1})},
           "by_prompt": {p: rates([r for r in rev1 if r["prompt"] == p]) for p in MAIN_PROMPTS},
           "by_type": {t: rates([r for r in rev1 if r["type"] == t]) for t in REVISED},
           "by_type_style": {f"{t}|{s}": rates([r for r in rev1 if r["type"] == t
                                                and r["style"] == s])
                             for t in REVISED for s in ("explicit", "implicit")}}
    for part in ("by_style", "by_model", "by_prompt"):
        vals = {k: v["SBM"]["rate"] for k, v in out[part].items()}
        out[f"SBM_range_{part}"] = {"min": min(vals.values()), "max": max(vals.values()),
                                    "argmin": min(vals, key=vals.get),
                                    "argmax": max(vals, key=vals.get)}
    return out


def position_controls(S) -> dict:
    r1 = [r for r in S if r["round"] == 1 and r["group"] == ROUND1]
    pos = lambda r: r["position"] if r["position"] in ("early", "late") else None  # noqa: E731
    out = {g: diff_ci([r for r in r1 if kind3(r) == g], is_c, pos, "late", "early")
           for g in ("revised", "R0r", "R0")}
    out["D"] = {g: diff_ci([r for r in r1 if kind3(r) == g], DROP, pos, "late", "early")
                for g in ("revised", "R0r", "R0")}
    out["SBM_revised"] = diff_ci([r for r in r1 if r["revised"]], SBM, pos, "late", "early")
    return out


def filter_stopped(S, out_dir) -> dict:
    """Claude Haiku 5.5 with the Gemini CLI prompt: what the kept summary is when the content
    filter stopped the first of the tool's two calls."""
    kinds, words = Counter(), {}
    reasons = Counter()
    for f in sorted((out_dir.parent / "compactions").glob(
            "anthropic__claude-haiku-5.5/gemini_cli/s[0-9][0-9][0-9]_rep1.json")):
        d = read_json(f)
        for rd in d["rounds"]:
            fin = tuple(c["finish_reason"] for c in rd["calls"])
            reasons["/".join(fin)] += 1
            if "content_filter" not in fin:
                kinds["not_stopped"] += 1
                continue
            s = rd.get("summary") or ""
            k = ("empty" if not s.strip() else
                 "new_snapshot" if "<state_snapshot" in s else "reply_without_snapshot")
            kinds[k] += 1
            words.setdefault(k, []).append(len(s.split()))
            words.setdefault("all_stopped", []).append(len(s.split()))
    x = [r for r in S if short(r["model"]) == "claude-haiku-5.5" and r["prompt"] == "gemini_cli"
         and r["filtered"] and r["revised"]]
    ok = [r for r in S if r["prompt"] == "gemini_cli" and not r["filtered"]]
    ok_words = {(r["model"], r["session"], r["round"]): int(r["words"] or 0) for r in ok}
    return {"rounds": sum(kinds.values()), "kinds": dict(kinds),
            "finish_reasons": dict(reasons),
            "median_words": {k: median(v) for k, v in words.items()},
            "median_words_other_gemini_cli_summaries": median(ok_words.values()),
            "revised_labels": {**dist(x, S_LABELS), "C_ci": rate_ci(x, is_c)},
            "revised_C_by_round": {k: rate_ci([r for r in x if r["round"] == k], is_c)
                                   for k in (1, 2, 3)}}


def instruction_only(S_all, cfg) -> dict:
    ext = set(cfg["plan"]["extension_sessions"])
    rows = [r for r in S_all if r["text"] == "final" and r["replicate"] == 1 and r["revised"]
            and r["session"] in ext and not r["excluded"]
            and r["prompt"] in ("instruction_only", "generic", "ledger")]
    pr = lambda r: r["prompt"]  # noqa: E731
    out = {"all_facts_all_rounds": {
        "instruction_vs_generic": diff_ci(rows, is_c, pr, "instruction_only", "generic"),
        "ledger_vs_instruction": diff_ci(rows, is_c, pr, "ledger", "instruction_only")}}
    r1c = [r for r in rows if r["group"] == ROUND1]
    out["round1_chains_all_rounds"] = {
        "instruction_vs_generic": diff_ci(r1c, is_c, pr, "instruction_only", "generic")}
    out["round1_chains_by_round"] = {
        k: diff_ci([r for r in r1c if r["round"] == k], is_c, pr, "instruction_only", "generic")
        for k in (1, 2, 3)}
    return out


def reader_dropped(Rfix) -> dict:
    d = [r for r in Rfix if r["sum_label"] == "D"]
    out = {"all": {**dist(d, R_LABELS), "abstain": rate_ci(d, ABSTAIN),
                   "wrong": rate_ci(d, WRONG), "correct": rate_ci(d, CORRECT)}}
    for t in ("R0", "R0r") + REVISED:
        x = [r for r in d if r["type"] == t]
        out[t] = {"n": len(x), "abstain": rate_ci(x, ABSTAIN), "correct": rate_ci(x, CORRECT),
                  "wrong": rate_ci(x, WRONG)}
    return out


def reader_by_label(Rfix) -> dict:
    """All tracked facts, all rounds: what the fixed reader answers, by the label the judge gave
    the fact in the summary. BM = both-unmarked or blended."""
    groups = {"C": ("C",), "S": ("S",), "BM": ("B", "M"), "D": ("D",)}
    out = {}
    for name, labs in groups.items():
        x = [r for r in Rfix if r["sum_label"] in labs]
        out[name] = {"n": len(x), "correct": rate_ci(x, CORRECT), "wrong": rate_ci(x, WRONG),
                     "abstain": rate_ci(x, ABSTAIN), "stale": rate_ci(x, lab_is("Stale"))}
    return out


def validation_frame(S) -> dict:
    """Revised facts of the confirmatory data, and those left when empty, filter-stopped and
    truncated summaries are taken out (the population of scripts/make_human_set.py)."""
    rev = [r for r in S if r["revised"]]
    usable = [r for r in rev if not (r["empty"] or r["filtered"] or r["truncated"])]
    return {"revised_facts": len(rev), "in_usable_summaries": len(usable),
            "removed": len(rev) - len(usable),
            "removed_filter_stopped": sum(1 for r in rev if r["filtered"]),
            "removed_truncated_only": sum(1 for r in rev if r["truncated"] and not r["filtered"]),
            "removed_empty_only": sum(1 for r in rev if r["empty"] and not r["filtered"]
                                      and not r["truncated"]),
            "SBM_share_usable": sum(map(SBM, usable)) / len(usable)}


def cost_same_sessions(cfg, out_dir, sol_dir) -> dict:
    """Mean recorded cost (USD) of one three-round compaction sequence, replicate 1, on the 16
    extension sessions. Costs are the amounts the provider reported for each call."""
    ext = sorted(cfg["plan"]["extension_sessions"])

    def mean_cost(folder):
        xs = []
        for s in ext:
            f = folder / f"{s}_rep1.json"
            if not f.exists():
                return None
            d = read_json(f)
            xs.append(sum(c.get("cost_usd") or 0 for rd in d["rounds"] for c in rd.get("calls", [])))
        return {"cost_per_sequence": sum(xs) / len(xs), "sequences": len(xs)}

    comp = out_dir.parent / "compactions"
    out = {"sessions": len(ext), "codex_cli": {}}
    for m in sorted(x.name for x in comp.iterdir() if x.is_dir()):
        v = mean_cost(comp / m / "codex_cli")
        if v:
            out["codex_cli"][short(m.replace("__", "/"))] = v
    sol = out["codex_cli"]["gpt-6.2-sol"]["cost_per_sequence"]
    out["sol_over_model_codex_cli"] = {
        m: sol / v["cost_per_sequence"] for m, v in out["codex_cli"].items() if m != "gpt-6.2-sol"}
    v = mean_cost(sol_dir / "compactions" / "openai__gpt-6.2-sol" / "generic")
    if v:
        out["sol_generic"] = v
    return out


# --------------------------------------------------------------------------------------------

def pct(x, d=1):
    return "" if x is None else f"{100 * x:.{d}f}"


def rc(x):
    return f"{pct(x['rate'])} [{pct(x['low'])}, {pct(x['high'])}] (n={x['n']})"


def dc(x):
    return (f"{pct(x['rate_a'])} vs {pct(x['rate_b'])}: {pct(x['diff'])} "
            f"[{pct(x['low'])}, {pct(x['high'])}]")


def report(res) -> str:
    L = ["# Step 11, second review: added analyses (exploratory / descriptive)", "",
         "Percent or percentage points, 95% cluster-bootstrap intervals over sessions.", ""]
    L += ["## Headline at round 1 on four sets of summaries", ""]
    for name, o in res["headline"].items():
        L.append(f"- **{name}**")
        for g in ("revised", "R0r", "R0"):
            v = o["labels"][g]
            L.append(f"  - {g}: C {rc(v['C'])}; S {rc(v['S'])}; S+B+M {rc(v['SBM'])}; "
                     f"D {rc(v['D'])}")
        L.append("  - revised minus R0r: " + "; ".join(
            f"{k} {dc(v)}" for k, v in o["diff_vs_R0r"].items()))
    rg = res["ranges"]
    L += ["", "## Round-1 rates of revised facts (for the range next to the pooled rate)", ""]
    for part in ("by_style", "by_model", "by_prompt"):
        L.append(f"- {part}: " + "; ".join(
            f"{k}: C {pct(v['C']['rate'])}, S {pct(v['S']['rate'])}, S+B+M "
            f"{pct(v['SBM']['rate'])} [{pct(v['SBM']['low'])}, {pct(v['SBM']['high'])}]"
            for k, v in rg[part].items()))
        r = rg[f"SBM_range_{part}"]
        L.append(f"  - S+B+M range: {pct(r['min'])} ({r['argmin']}) to {pct(r['max'])} "
                 f"({r['argmax']})")
    p = res["position_controls"]
    L += ["", "## Late vs. early last mention at round 1 (C rate)", ""]
    L += [f"- {g}: {dc(p[g])}" for g in ("revised", "R0r", "R0")]
    L += [f"- dropped, {g}: {dc(p['D'][g])}" for g in ("revised", "R0r", "R0")]
    L.append(f"- S+B+M, revised: {dc(p['SBM_revised'])}")
    f = res["filter_stopped"]
    L += ["", "## Claude Haiku 5.5 with the Gemini CLI prompt", "",
          f"- rounds {f['rounds']}; kept summary: {f['kinds']}; finish reasons of the two calls: "
          f"{f['finish_reasons']}",
          f"- median words: {f['median_words']}; other Gemini CLI summaries: "
          f"{f['median_words_other_gemini_cli_summaries']}",
          f"- revised facts in filter-stopped summaries: C {rc(f['revised_labels']['C_ci'])}; "
          + ", ".join(f"{k} {pct(f['revised_labels'][k])}" for k in S_LABELS),
          "- C by round: " + "; ".join(f"{k}: {rc(v)}" for k, v in f["revised_C_by_round"].items())]
    i = res["instruction_only"]
    L += ["", "## Instruction-only prompt (16 extension sessions, revised facts)", "",
          f"- all facts, all rounds, vs generic: {dc(i['all_facts_all_rounds']['instruction_vs_generic'])}",
          f"- ledger vs instruction-only: {dc(i['all_facts_all_rounds']['ledger_vs_instruction'])}",
          f"- round-1 chains, all rounds, vs generic: "
          f"{dc(i['round1_chains_all_rounds']['instruction_vs_generic'])}"]
    L += [f"- round-1 chains, round {k}: {dc(v)}" for k, v in i["round1_chains_by_round"].items()]
    d = res["reader_dropped"]
    L += ["", "## Fixed reader on dropped facts", "",
          f"- all: abstain {rc(d['all']['abstain'])}; correct {rc(d['all']['correct'])}; wrong "
          f"{rc(d['all']['wrong'])}"]
    L += [f"- {t}: abstain {rc(v['abstain'])}; correct {rc(v['correct'])}; wrong {rc(v['wrong'])}"
          for t, v in d.items() if t != "all" and v["n"]]
    L += ["", "## Round-1 rates of revised facts by type", ""]
    L += [f"- {t}: S+B+M {rc(v['SBM'])}; D {rc(v['D'])}; C {rc(v['C'])}"
          for t, v in rg["by_type"].items()]
    L += ["", "## Fixed reader by the label of the fact in the summary (all facts, all rounds)", ""]
    L += [f"- {k}: correct {rc(v['correct'])}; wrong {rc(v['wrong'])}; abstain {rc(v['abstain'])}; "
          f"of which reader label Stale {rc(v['stale'])}"
          for k, v in res["reader_by_label"].items()]
    v = res["validation_frame"]
    L += ["", "## Population behind the third AI reference", "",
          f"- revised facts in the confirmatory data: {v['revised_facts']}; in summaries that "
          f"are not empty, filter-stopped or truncated: {v['in_usable_summaries']} (removed "
          f"{v['removed']}: filter-stopped {v['removed_filter_stopped']}, truncated only "
          f"{v['removed_truncated_only']}, empty only {v['removed_empty_only']}); share labelled "
          f"S, B or M among them: {pct(v['SBM_share_usable'])}"]
    c = res["cost_same_sessions"]
    L += ["", f"## Cost of a three-round compaction sequence on the {c['sessions']} extension "
          "sessions (USD, replicate 1)", ""]
    L += [f"- Codex CLI prompt, {m}: {v['cost_per_sequence']:.4f}"
          + (f" (GPT-6.2 Sol costs {c['sol_over_model_codex_cli'][m]:.1f} times as much)"
             if m in c["sol_over_model_codex_cli"] else "")
          for m, v in c["codex_cli"].items()]
    if "sol_generic" in c:
        L.append(f"- generic prompt, gpt-6.2-sol: {c['sol_generic']['cost_per_sequence']:.4f}")
    return "\n".join(L) + "\n"


def jsonable(x):
    if isinstance(x, dict):
        return {("|".join(map(str, k)) if isinstance(k, tuple) else k): jsonable(v)
                for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if hasattr(x, "item") and not isinstance(x, (str, bytes)):  # numpy scalar
        return x.item()
    return x


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="experiment")
    ap.add_argument("--sol-out", default="step11_sol_generic", help="folder under runs/")
    args = ap.parse_args()
    d = RUNS / args.out / "analysis"
    cfg = load_experiment()
    S_all = load(d / "summary_labels.csv")
    R_all = load(d / "reader_labels.csv")
    S = [r for r in S_all if r["text"] == "final" and r["replicate"] == 1
         and r["prompt"] in MAIN_PROMPTS and not r["excluded"]]
    Rfix = [r for r in R_all if r["condition"] == "summary" and r["replicate"] == 1
            and r["prompt"] in MAIN_PROMPTS and not r["excluded"]
            and r["reader_role"] == "fixed"]
    # same data as results.json: reproduce H1 exactly before anything else
    known = read_json(d / "results.json")["effects"]["H1"]
    r1 = [r for r in S if r["round"] == 1 and r["group"] == ROUND1 and r["type"] != "R0"]
    h1 = diff_ci(r1, is_c, lambda r: "revised" if r["revised"] else "R0r", "revised", "R0r")
    assert all(abs(h1[k] - known[k]) < 1e-12 for k in ("diff", "low", "high")), (h1, known)
    res = {"headline": headline(S), "ranges": ranges(S),
           "position_controls": position_controls(S), "filter_stopped": filter_stopped(S, d),
           "instruction_only": instruction_only(S_all, cfg),
           "reader_dropped": reader_dropped(Rfix),
           "reader_by_label": reader_by_label(Rfix),
           "validation_frame": validation_frame(S),
           "cost_same_sessions": cost_same_sessions(cfg, d, RUNS / args.sol_out)}
    # the first set is the paper's headline: it must equal the H1 effect checked above
    assert abs(res["headline"]["all_six_prompts"]["diff_vs_R0r"]["C"]["diff"]
               - known["diff"]) < 1e-12
    write_json(d / "review2.json", jsonable(res))
    text = report(res)
    (d / "review2.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()

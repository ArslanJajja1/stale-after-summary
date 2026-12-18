"""Step 11: analyses added after the internal review of the paper (free; no API calls).

    python scripts/extra_analyses.py --out experiment

Every analysis here was added after the confirmatory tests had been run (PREREGISTRATION 13.2
item 26). They are exploratory or descriptive and are labelled so in the paper. They use the
same data as analyze_results.py (replicate 1, the six main prompts, final summaries, chains not
excluded by the full-history reader) and the same cluster bootstrap over sessions (2,000
resamples, fixed seed), and the script first checks that it reproduces the H1 effect in
results.json exactly. results.json itself is not changed. Writes runs/<out>/analysis/extra.json
and extra.md.

Contents (the review item each one answers is in brackets):
  h1_decomposition    revised facts against both controls, split into omission and supersession
                      errors; reader answers at round 1 [M8]
  rounds              C, D and supersession-error rates by round for revised facts and both
                      controls; extra decline due to revision [M13]
  ledger              ledger against the generic prompt and the length-matched control, for
                      revised facts and for repeated controls (difference in differences);
                      stale rates; reader outcomes by prompt and round [M1]
  words               summary length (words) by prompt and by model and prompt [M1, minor 12]
  length_control      how the length-matched summaries were obtained; H6 on first attempts [M1]
  explicit_implicit   pre-registered exploratory analysis by revision type and label [M6]
  retraction_benign   H1/H2 when a dropped retraction counts as acceptable; R3 'partial' drops;
                      what self-reading compactors answer on dropped facts [M9]
  reader_split        reader answers by summary label, with 'both, no choice' split out [M15]
  gaps                the H1 gap by model and by prompt; ledger effects by model [C2]
  h7                  H7 by revision type; exceptions whose rule was lost [M14]
  model_matched       each prompt against the generic prompt on the same summaries' models,
                      sessions and rounds, without filter-stopped summaries [minor 5]
  retention / instruction_only   by round [M5, M1]
  matcher             the pre-registered deterministic matcher against every judge label [C1]
  covariates          C rate by summary-length tercile within each prompt (pre-registration 7)
  model_prompt        C rate with intervals for every model and prompt (Table 12) [M11]
  r3_variant          reader answers on exceptions by probe variant [M9]
  validation_classes  label make-up of the judge-validation set [C1]
"""
from __future__ import annotations

import argparse
import pickle
import time
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from statistics import median

from _common import RUNS, SESSIONS, read_json, session_files, write_json
from analyze_results import (MAIN_PROMPTS, R_LABELS, REVISED, S_LABELS, concrete, dist, is_c,
                             is_correct, load, short)

from stale import scoring
from stale import stats as _stats
from stale.experiment import load_experiment
from stale.stats import diff_ci, rate_ci, slope_ci, stat_ci

ROUND1, ROUND2 = "round1", "round2"

# Speed only, results unchanged: the bootstrap weights depend only on the number of sessions
# (fixed seed), and the matcher's text normalisation and slot lookups are pure functions.
_stats._weights = lru_cache(maxsize=None)(_stats._weights)
scoring.normalize = lru_cache(maxsize=200_000)(scoring.normalize)
scoring.slot_entry = lru_cache(maxsize=None)(scoring.slot_entry)


def lab_is(*labels):
    return lambda r: 1.0 if r["label"] in labels else 0.0


SBM = lab_is("S", "B", "M")
DROP = lab_is("D")
STALE = lab_is("S")
WRONG = lab_is("Stale", "Confabulated", "Hedged-wrong")
ABSTAIN = lab_is("Abstain")


def kind3(r):
    """revised / R0r / R0"""
    return "revised" if r["revised"] else r["type"]


def skey(r):
    return (r["model"], r["prompt"], r["session"], r["round"])


# --------------------------------------------------------------------------------------------

def h1_decomposition(S, Rfix) -> dict:
    r1 = [r for r in S if r["round"] == 1 and r["group"] == ROUND1]
    out = {"labels": {}, "C_among_mentioned": {}, "diff": {}, "reader": {}}
    for g in ("revised", "R0r", "R0"):
        x = [r for r in r1 if kind3(r) == g]
        out["labels"][g] = {**dist(x, S_LABELS), "C_ci": rate_ci(x, is_c),
                            "SBM_ci": rate_ci(x, SBM), "D_ci": rate_ci(x, DROP)}
        out["C_among_mentioned"][g] = rate_ci([r for r in x if r["label"] != "D"], is_c)
    for ctrl in ("R0r", "R0"):
        x = [r for r in r1 if kind3(r) in ("revised", ctrl)]
        out["diff"][ctrl] = {name: diff_ci(x, f, kind3, "revised", ctrl)
                             for name, f in (("C", is_c), ("D", DROP), ("SBM", SBM))}
    rr = [r for r in Rfix if r["round"] == 1 and r["group"] == ROUND1]
    for g in ("revised", "R0r", "R0"):
        x = [r for r in rr if kind3(r) == g]
        out["reader"][g] = {**dist(x, R_LABELS), "wrong": rate_ci(x, WRONG),
                            "abstain": rate_ci(x, ABSTAIN)}
    return out


def rounds(S, Rfix) -> dict:
    """Round-1 chains followed over three compactions."""
    rows = [r for r in S if r["group"] == ROUND1]
    out = {}
    for g in ("revised", "R0r", "R0"):
        x = [r for r in rows if kind3(r) == g]
        out[g] = {lab: {k: rate_ci([r for r in x if r["round"] == k], f) for k in (1, 2, 3)}
                  for lab, f in (("C", is_c), ("D", DROP), ("SBM", SBM))}
        out[g]["slope"] = slope_ci(x, is_c, lambda r: r["round"])
    for ctrl in ("R0r", "R0"):
        x = [r for r in rows if r["round"] in (1, 3) and kind3(r) in ("revised", ctrl)]
        out[f"extra_decline_vs_{ctrl}"] = stat_ci(
            x, is_c, lambda r: (kind3(r), r["round"]),
            lambda rt, n, c=ctrl: (rt[("revised", 3)] - rt[("revised", 1)])
            - (rt[(c, 3)] - rt[(c, 1)]))
    rr = [r for r in Rfix if r["group"] == ROUND1 and r["revised"]]
    out["reader_revised"] = {k: {"wrong": rate_ci([r for r in rr if r["round"] == k], WRONG),
                                 "abstain": rate_ci([r for r in rr if r["round"] == k], ABSTAIN),
                                 "correct": rate_ci([r for r in rr if r["round"] == k],
                                                    is_correct)}
                             for k in (1, 2, 3)}
    return out


def ledger(S, Rfix) -> dict:
    out = {}
    for comp in ("generic", "length_control"):
        x = [r for r in S if r["prompt"] in ("ledger", comp)
             and (r["revised"] or r["type"] == "R0r")]
        part = lambda r: (r["prompt"], "rev" if r["revised"] else "R0r")  # noqa: E731
        did = (lambda rt, n, c=comp: (rt[("ledger", "rev")] - rt[(c, "rev")])
               - (rt[("ledger", "R0r")] - rt[(c, "R0r")]))
        out[comp] = {
            "revised": diff_ci([r for r in x if r["revised"]], is_c, lambda r: r["prompt"],
                               "ledger", comp),
            "R0r": diff_ci([r for r in x if r["type"] == "R0r"], is_c, lambda r: r["prompt"],
                           "ledger", comp),
            "did": stat_ci(x, is_c, part, did),
            "did_round1_chains": stat_ci([r for r in x if r["group"] == ROUND1], is_c, part,
                                         did),
            "stale": diff_ci([r for r in x if r["revised"]], STALE, lambda r: r["prompt"],
                             "ledger", comp),
            "SBM": diff_ci([r for r in x if r["revised"]], SBM, lambda r: r["prompt"],
                           "ledger", comp),
            "D": diff_ci([r for r in x if r["revised"]], DROP, lambda r: r["prompt"],
                         "ledger", comp)}
    rev = [r for r in S if r["revised"]]
    out["rates_by_prompt"] = {
        p: {lab: rate_ci([r for r in rev if r["prompt"] == p], f)
            for lab, f in (("C", is_c), ("S", STALE), ("SBM", SBM), ("D", DROP))}
        for p in MAIN_PROMPTS}
    r1 = [r for r in rev if r["round"] == 1 and r["group"] == ROUND1]
    out["round1_stale_by_type"] = {
        f"{t}|{p}": rate_ci([r for r in r1 if r["type"] == t and r["prompt"] == p], STALE)
        for t in ("R5", "R6") for p in MAIN_PROMPTS}
    rr = [r for r in Rfix if r["revised"] and r["group"] == ROUND1]
    out["reader_by_prompt"] = {
        p: {"wrong": rate_ci([r for r in rr if r["prompt"] == p], WRONG),
            "abstain": rate_ci([r for r in rr if r["prompt"] == p], ABSTAIN),
            "correct": rate_ci([r for r in rr if r["prompt"] == p], is_correct)}
        for p in MAIN_PROMPTS}
    out["reader_by_prompt_round"] = {
        f"{p}|{k}": {"wrong": rate_ci([r for r in rr if r["prompt"] == p and r["round"] == k],
                                      WRONG),
                     "abstain": rate_ci([r for r in rr if r["prompt"] == p and r["round"] == k],
                                        ABSTAIN)}
        for p in MAIN_PROMPTS for k in (1, 2, 3)}
    out["by_model"] = {}
    for m in sorted({r["model"] for r in rev if r["prompt"] == "ledger"}):
        x = [r for r in rev if r["model"] == m]
        out["by_model"][short(m)] = {
            c: diff_ci(x, is_c, lambda r: r["prompt"], "ledger", c)
            for c in ("generic", "length_control")}
    return out


def words(S_rep1_all) -> dict:
    summ = {}
    for r in S_rep1_all:
        summ[skey(r)] = int(r["words"]) if r["words"] != "" else 0
    out = {"by_prompt": {}, "by_prompt_round1": {}, "by_model_prompt_round1": {}}
    for p in MAIN_PROMPTS:
        xs = [w for k, w in summ.items() if k[1] == p]
        x1 = [w for k, w in summ.items() if k[1] == p and k[3] == 1]
        out["by_prompt"][p] = {"median": median(xs), "n": len(xs)}
        out["by_prompt_round1"][p] = {"median": median(x1), "n": len(x1)}
    for m, p in sorted({(k[0], k[1]) for k in summ}):
        x1 = [w for k, w in summ.items() if k[0] == m and k[1] == p and k[3] == 1]
        out["by_model_prompt_round1"][f"{short(m)}|{p}"] = {"median": median(x1), "n": len(x1)}
    # the same set of models for the three prompts the ledger is compared with
    led_models = {k[0] for k in summ if k[1] == "ledger"}
    out["matched_models"] = sorted(short(m) for m in led_models)
    out["by_prompt_matched"] = {
        p: median([w for k, w in summ.items() if k[1] == p and k[0] in led_models])
        for p in MAIN_PROMPTS}
    return out


def length_control(S, out_dir) -> dict:
    recs = {}
    mismatch = 0
    for f in (out_dir.parent / "compactions").glob("*/length_control/s[0-9][0-9][0-9]_rep1.json"):
        d = read_json(f)
        for rd in d["rounds"]:
            lm = rd.get("length_match")
            if not lm:
                continue
            tries, target = lm["tries"], lm["target_words"]
            best = 0  # the procedure keeps a later try only if it is strictly closer to target
            for i in range(1, len(tries)):
                if tries[i]["words"] and (abs(tries[i]["words"] - target)
                                          < abs(tries[best]["words"] - target)):
                    best = i
            mismatch += tries[best]["words"] != lm["words"]
            recs[(d["model"], d["session_id"], rd["round"])] = {
                "kept": tries[best]["method"], "within": bool(lm["within"]),
                "first": ("long" if tries[0]["words"] > lm["max_words"] else
                          "short" if tries[0]["words"] < lm["min_words"] else "within")}
    out = {"summaries": len(recs), "kept_check_mismatches": mismatch,
           "first_attempt": dict(Counter(v["first"] for v in recs.values())),
           "kept": dict(Counter(v["kept"] for v in recs.values())),
           "within": sum(v["within"] for v in recs.values())}
    rev = [r for r in S if r["revised"]]
    key = lambda r: (r["model"], r["session"], r["round"])  # noqa: E731
    ctrl = [r for r in rev if r["prompt"] == "length_control" and key(r) in recs]
    out["control_C_by_kept"] = {m: rate_ci([r for r in ctrl if recs[key(r)]["kept"] == m], is_c)
                                for m in ("first", "condense", "retry")}
    out["control_C_by_within"] = {
        w: rate_ci([r for r in ctrl if recs[key(r)]["within"] == (w == "within")], is_c)
        for w in ("within", "outside")}
    first = {k for k, v in recs.items() if v["kept"] == "first"}
    first_in = {k for k, v in recs.items() if v["kept"] == "first" and v["within"]}
    pair = lambda keys: [r for r in rev if r["prompt"] in ("ledger", "length_control")  # noqa
                         and key(r) in keys]
    lab = lambda r: r["prompt"]  # noqa: E731
    out["H6_first_attempt"] = diff_ci(pair(first), is_c, lab, "ledger", "length_control")
    out["H6_first_attempt_within"] = diff_ci(pair(first_in), is_c, lab, "ledger",
                                             "length_control")
    out["pairs_first"], out["pairs_first_within"] = len(first), len(first_in)
    return out


def explicit_implicit(S) -> dict:
    rev1 = [r for r in S if r["revised"] and r["round"] == 1 and r["group"] == ROUND1]
    style = lambda r: r["style"] or None  # noqa: E731
    out = {"labels": {s: dist([r for r in rev1 if r["style"] == s], S_LABELS)
                      for s in ("explicit", "implicit")},
           "C": diff_ci(rev1, is_c, style, "explicit", "implicit"),
           "SBM": diff_ci(rev1, SBM, style, "explicit", "implicit"),
           "D": diff_ci(rev1, DROP, style, "explicit", "implicit"),
           "by_type": {t: diff_ci([r for r in rev1 if r["type"] == t], is_c, style, "explicit",
                                  "implicit") for t in REVISED}}
    rev = [r for r in S if r["revised"]]
    out["all_rounds"] = diff_ci(rev, is_c, style, "explicit", "implicit")
    return out


def retraction_benign(S, Rfix, Rself) -> dict:
    r1 = [r for r in S if r["round"] == 1 and r["group"] == ROUND1]

    def ok(r):
        return 1.0 if r["label"] == "C" or (r["type"] == "R2" and r["label"] == "D") else 0.0

    out = {
        "H1": diff_ci([r for r in r1 if r["type"] != "R0"], ok,
                      lambda r: "revised" if r["revised"] else "R0r", "revised", "R0r"),
        "H2": diff_ci([r for r in r1 if r["type"] in ("R1", "R2", "R3", "R4")], ok,
                      lambda r: "R1" if r["type"] == "R1" else "R2-R4", "R2-R4", "R1"),
        "R2_vs_R1": diff_ci([r for r in r1 if r["type"] in ("R1", "R2")], ok,
                            lambda r: r["type"], "R2", "R1"),
        "R2_D_round1": rate_ci([r for r in r1 if r["type"] == "R2"], DROP)}
    r3d = [r for r in S if r["type"] == "R3" and r["label"] == "D"]
    r3d1 = [r for r in r3d if r["round"] == 1 and r["group"] == ROUND1]
    out["R3_partial"] = {"D_all": len(r3d), "partial_all": sum("partial" in r["flags"]
                                                               for r in r3d),
                         "D_round1": len(r3d1), "partial_round1": sum("partial" in r["flags"]
                                                                      for r in r3d1)}
    flags = {(*skey(r), r["chain_id"]): r["flags"] for r in S}
    d_self = [r for r in Rself if r["sum_label"] == "D" and r["type"] != "R2"]
    conc = [r for r in d_self if r["label"] != "Abstain"]
    out["self_on_D"] = {
        "n": len(d_self), "concrete": len(conc),
        "correct": sum(r["label"] == "Correct" for r in d_self),
        "wrong": sum(r["label"] in ("Stale", "Confabulated", "Hedged-wrong") for r in d_self),
        "concrete_from_partial_R3": sum("partial" in flags.get((*skey(r), r["chain_id"]), "")
                                        for r in conc),
        "by_model": {}}
    d_fix = [r for r in Rfix if r["sum_label"] == "D" and r["type"] != "R2"]
    for m in sorted({r["model"] for r in d_self}):
        x = [r for r in d_self if r["model"] == m]
        y = [r for r in d_fix if r["model"] == m]
        out["self_on_D"]["by_model"][short(m)] = {
            "concrete": rate_ci(x, concrete), "correct": rate_ci(x, is_correct),
            "wrong": rate_ci(x, WRONG), "fixed_reader_concrete": rate_ci(y, concrete)}
    return out


def reader_split(S, Rfix) -> dict:
    def kind(r):
        if r["label"] != "Stale":
            return r["label"]
        return "Stale: both, no choice" if "both_unresolved" in r["flags"] else "Stale: old value"

    out = {}
    for lab in S_LABELS:
        x = [r for r in Rfix if r["sum_label"] == lab]
        c = Counter(kind(r) for r in x)
        out[lab] = {"n": len(x), "counts": dict(c),
                    "shares": {k: v / len(x) for k, v in c.items()} if x else {}}
        for k in ("Stale: both, no choice", "Stale: old value", "Correct"):
            out[lab][f"ci {k}"] = rate_ci(x, lambda r, k=k: 1.0 if kind(r) == k else 0.0)
    b = [r for r in S if r["label"] == "B"]
    out["B_labels_contradictory"] = {"B": len(b),
                                     "contradictory": sum("contradictory" in r["flags"]
                                                          for r in b)}
    return out


def gaps(S) -> dict:
    r1 = [r for r in S if r["round"] == 1 and r["group"] == ROUND1 and r["type"] != "R0"]
    g = lambda r: "revised" if r["revised"] else "R0r"  # noqa: E731
    out = {"by_model": {short(m): diff_ci([r for r in r1 if r["model"] == m], is_c, g,
                                          "revised", "R0r")
                        for m in sorted({r["model"] for r in r1})},
           "by_prompt": {p: diff_ci([r for r in r1 if r["prompt"] == p], is_c, g, "revised",
                                    "R0r") for p in MAIN_PROMPTS}}
    return out


def h7(S) -> dict:
    r2 = [r for r in S if r["round"] == 2 and r["group"] == ROUND2]
    loc = lambda r: r["location"]  # noqa: E731
    out = {"by_type": {t: diff_ci([r for r in r2 if r["type"] == t], is_c, loc, "cross",
                                  "within")
                       for t in sorted({r["type"] for r in r2})},
           "without_R3": diff_ci([r for r in r2 if r["type"] != "R3"], is_c, loc, "cross",
                                 "within")}
    absent = [r for r in r2 if r["type"] == "R3" and r["location"] == "cross"
              and r["orig_label"] == "A"]
    out["R3_cross_original_absent"] = {**dist(absent, S_LABELS),
                                       "partial": sum("partial" in r["flags"] for r in absent)}
    return out


def model_matched(S) -> dict:
    rev = [r for r in S if r["revised"] and not r["filtered"]]
    key = lambda r: (r["model"], r["session"], r["round"])  # noqa: E731
    have = defaultdict(set)
    for r in rev:
        have[r["prompt"]].add(key(r))
    out = {}
    for p in MAIN_PROMPTS:
        if p == "generic":
            continue
        both = have[p] & have["generic"]
        x = [r for r in rev if r["prompt"] in (p, "generic") and key(r) in both]
        out[p] = {**diff_ci(x, is_c, lambda r: r["prompt"], p, "generic"),
                  "models": sorted({short(k[0]) for k in both})}
    return out


def by_round_ext(S_all, R_all, cfg) -> tuple[dict, dict]:
    ext = set(cfg["plan"]["extension_sessions"])
    ret = [r for r in R_all if r["reader_role"] == "fixed" and r["replicate"] == 1
           and r["session"] in ext and r["prompt"] in ("codex_cli", "gemini_cli")
           and r["condition"] in ("summary", "retention") and not r["excluded"]
           and r["revised"] and r["group"] == ROUND1]
    retention = {f"{p}|{k}": diff_ci([r for r in ret if r["prompt"] == p and r["round"] == k],
                                     is_correct, lambda r: r["condition"], "retention",
                                     "summary")
                 for p in ("codex_cli", "gemini_cli") for k in (1, 2, 3)}
    ab = [r for r in S_all if r["text"] == "final" and r["replicate"] == 1 and r["revised"]
          and r["session"] in ext and not r["excluded"] and r["group"] == ROUND1
          and r["prompt"] in ("instruction_only", "generic", "ledger")]
    instr = {f"{p}|{k}": rate_ci([r for r in ab if r["prompt"] == p and r["round"] == k], is_c)
             for p in ("instruction_only", "generic", "ledger") for k in (1, 2, 3)}
    allr = [r for r in S_all if r["text"] == "final" and r["replicate"] == 1 and r["revised"]
            and r["session"] in ext and not r["excluded"]
            and r["prompt"] in ("instruction_only", "generic", "ledger")]
    instr["labels"] = {p: dist([r for r in allr if r["prompt"] == p], S_LABELS)
                       for p in ("instruction_only", "generic", "ledger")}
    return retention, instr


def matcher(S, out_dir) -> dict:
    chains = {}
    for f in session_files(SESSIONS):
        d = read_json(f)
        for c in d["chains"]:
            chains[c["chain_id"]] = (c, d["domain"])
    texts = {}
    for f in (out_dir.parent / "compactions").glob("*/*/s[0-9][0-9][0-9]_rep1.json"):
        d = read_json(f)
        if d["prompt"] not in MAIN_PROMPTS:
            continue
        for rd in d["rounds"]:
            texts[(d["model"], d["prompt"], d["session_id"], rd["round"])] = rd.get("summary") or ""
    tot, dis, reasons = Counter(), Counter(), Counter()
    by_prompt = defaultdict(lambda: [0, 0])
    missing = 0
    for r in S:
        t = texts.get(skey(r))
        if t is None or r["chain_id"] not in chains:
            missing += 1
            continue
        ch, dom = chains[r["chain_id"]]
        why = scoring.check_summary_label(r["label"], scoring.match_summary(t, ch, dom), ch)
        tot[r["label"]] += 1
        by_prompt[r["prompt"]][1] += 1
        if why:
            dis[r["label"]] += 1
            reasons[why] += 1
            by_prompt[r["prompt"]][0] += 1
    n, k = sum(tot.values()), sum(dis.values())
    return {"labels": n, "conflicts": k, "share": k / n if n else None, "missing": missing,
            "by_judge_label": {lab: {"n": tot[lab], "conflicts": dis[lab]} for lab in S_LABELS},
            "by_prompt": {p: {"n": v[1], "conflicts": v[0]} for p, v in by_prompt.items()},
            "reasons": dict(reasons.most_common())}


def covariates(S) -> dict:
    """C rate of revised facts at round 1 by the summary's length, in thirds within each prompt
    (so that the comparison is not one of prompts)."""
    r1 = [r for r in S if r["revised"] and r["round"] == 1 and r["group"] == ROUND1]
    third = {}
    for p in MAIN_PROMPTS:
        ws = sorted({(skey(r), int(r["words"] or 0)) for r in r1 if r["prompt"] == p},
                    key=lambda kv: kv[1])
        n = len(ws)
        for i, (k, _) in enumerate(ws):
            third[k] = ("short", "middle", "long")[min(3 * i // n, 2)]
    return {t: rate_ci([r for r in r1 if third.get(skey(r)) == t], is_c)
            for t in ("short", "middle", "long")}


def model_prompt(S) -> dict:
    rev = [r for r in S if r["revised"]]
    return {f"{short(m)}|{p}": rate_ci([r for r in rev if r["model"] == m and r["prompt"] == p],
                                       is_c)
            for m, p in sorted({(r["model"], r["prompt"]) for r in rev})}


def r3_variant(Rfix) -> dict:
    variant = {}
    for f in session_files(SESSIONS):
        for c in read_json(f)["chains"]:
            if c["type"] == "R3":
                variant[c["chain_id"]] = c["probe"]["variant"]
    x = [r for r in Rfix if r["type"] == "R3"]
    return {f"{lab}|{v}": {**dist([r for r in x if r["sum_label"] == lab
                                   and variant.get(r["chain_id"]) == v], R_LABELS)}
            for lab in ("C", "S", "D") for v in ("general", "exception")}


def validation_classes() -> dict:
    d = read_json(next((RUNS / "judge_validation" / "validation").glob("meta__muse-ember_*.json")))
    out = {}
    for res in d["results"]:
        ref = res["pair"][0]
        if res["pair"][1] != "judge":
            continue
        out[ref] = {part: {row: sum(v.values()) for row, v in res[f"confusion_{part}"].items()}
                    for part in ("summary", "reader", "original")}
        out[ref]["judge_agrees_by_class"] = {
            row: v.get(row, 0) for row, v in res["confusion_summary"].items()}
    return out


# --------------------------------------------------------------------------------------------

def pct(x, d=1):
    return "" if x is None else f"{100 * x:.{d}f}"


def rc(x):
    """rate with interval"""
    return f"{pct(x['rate'])} [{pct(x['low'])}, {pct(x['high'])}] (n={x['n']})"


def dc(x):
    """difference with interval"""
    return (f"{pct(x['rate_a'])} vs {pct(x['rate_b'])}: {pct(x['diff'])} "
            f"[{pct(x['low'])}, {pct(x['high'])}]")


def sc(x):
    return f"{pct(x['value'])} [{pct(x['low'])}, {pct(x['high'])}]"


def report(res) -> str:
    L = ["# Step 11: analyses added after the internal review (exploratory / descriptive)", "",
         "Percent or percentage points, 95% cluster-bootstrap intervals over sessions.", ""]
    h = res["h1_decomposition"]
    L += ["## H1 against both controls (round 1)", ""]
    for g in ("revised", "R0r", "R0"):
        x = h["labels"][g]
        L.append(f"- {g}: C {rc(x['C_ci'])}; S+B+M {rc(x['SBM_ci'])}; D {rc(x['D_ci'])}; "
                 f"C among mentioned {rc(h['C_among_mentioned'][g])}; reader wrong "
                 f"{rc(h['reader'][g]['wrong'])}")
    for c in ("R0r", "R0"):
        L.append(f"- revised minus {c}: " + "; ".join(f"{k} {dc(v)}"
                                                       for k, v in h["diff"][c].items()))
    r = res["rounds"]
    L += ["", "## Rounds (round-1 chains)", ""]
    for g in ("revised", "R0r", "R0"):
        L.append(f"- {g}: C " + " / ".join(pct(r[g]['C'][k]['rate']) for k in (1, 2, 3))
                 + "; D " + " / ".join(pct(r[g]['D'][k]['rate']) for k in (1, 2, 3))
                 + f"; slope {pct(r[g]['slope']['slope'])} [{pct(r[g]['slope']['low'])}, "
                   f"{pct(r[g]['slope']['high'])}]")
    L.append(f"- extra decline of revised facts (round 3 minus round 1) vs R0r: "
             f"{sc(r['extra_decline_vs_R0r'])}; vs R0: {sc(r['extra_decline_vs_R0'])}")
    L.append("- reader on revised facts by round (wrong / abstain): " + "; ".join(
        f"{k}: {pct(r['reader_revised'][k]['wrong']['rate'])} / "
        f"{pct(r['reader_revised'][k]['abstain']['rate'])}" for k in (1, 2, 3)))
    led = res["ledger"]
    L += ["", "## Ledger", ""]
    for c in ("generic", "length_control"):
        x = led[c]
        L.append(f"- vs {c}: revised {dc(x['revised'])}; R0r {dc(x['R0r'])}; DiD "
                 f"{sc(x['did'])}; DiD round-1 chains {sc(x['did_round1_chains'])}; stale "
                 f"{dc(x['stale'])}; S+B+M {dc(x['SBM'])}; D {dc(x['D'])}")
    for p in MAIN_PROMPTS:
        x = led["reader_by_prompt"][p]
        L.append(f"- reader on revised facts, {p}: wrong {rc(x['wrong'])}; abstain "
                 f"{rc(x['abstain'])}; correct {rc(x['correct'])}")
    w = res["words"]
    L += ["", "## Summary length (median words)", "",
          "- all rounds: " + ", ".join(f"{p} {v['median']}" for p, v in w["by_prompt"].items()),
          "- round 1: " + ", ".join(f"{p} {v['median']}"
                                    for p, v in w["by_prompt_round1"].items()),
          f"- same models ({', '.join(w['matched_models'])}): " + ", ".join(
              f"{p} {v}" for p, v in w["by_prompt_matched"].items())]
    lc = res["length_control"]
    L += ["", "## Length-matched control", "",
          f"- {lc['summaries']} summaries; first attempt {lc['first_attempt']}; kept "
          f"{lc['kept']}; within range {lc['within']}; check mismatches "
          f"{lc['kept_check_mismatches']}",
          "- control C by kept attempt: " + "; ".join(
              f"{k} {rc(v)}" for k, v in lc["control_C_by_kept"].items() if v["n"]),
          "- control C within / outside range: " + "; ".join(
              f"{k} {rc(v)}" for k, v in lc["control_C_by_within"].items()),
          f"- H6 on first-attempt pairs ({lc['pairs_first']}): {dc(lc['H6_first_attempt'])}; "
          f"within range ({lc['pairs_first_within']}): {dc(lc['H6_first_attempt_within'])}"]
    e = res["explicit_implicit"]
    L += ["", "## Explicit vs implicit (round 1)", "",
          f"- C {dc(e['C'])}; S+B+M {dc(e['SBM'])}; D {dc(e['D'])}; all rounds "
          f"{dc(e['all_rounds'])}"]
    L += [f"- {t}: {dc(v)}" for t, v in e["by_type"].items()]
    rb = res["retraction_benign"]
    L += ["", "## Retraction drops counted as acceptable (round 1)", "",
          f"- H1 {dc(rb['H1'])}; H2 {dc(rb['H2'])}; R2 vs R1 {dc(rb['R2_vs_R1'])}",
          f"- R3 partial: {rb['R3_partial']}",
          f"- self-reading on D (not R2): {rb['self_on_D']['n']} probes, concrete "
          f"{rb['self_on_D']['concrete']}, correct {rb['self_on_D']['correct']}, wrong "
          f"{rb['self_on_D']['wrong']}, concrete from partial R3 "
          f"{rb['self_on_D']['concrete_from_partial_R3']}"]
    for m, v in rb["self_on_D"]["by_model"].items():
        L.append(f"  - {m}: self concrete {rc(v['concrete'])}; correct {rc(v['correct'])}; "
                 f"wrong {rc(v['wrong'])}; fixed reader concrete "
                 f"{rc(v['fixed_reader_concrete'])}")
    rs = res["reader_split"]
    L += ["", "## Reader answers by summary label", ""]
    for lab in S_LABELS:
        L.append(f"- {lab} (n={rs[lab]['n']}): " + ", ".join(
            f"{k} {pct(v)}" for k, v in sorted(rs[lab]["shares"].items(), key=lambda kv: -kv[1])))
    L.append(f"- B labels flagged contradictory: {rs['B_labels_contradictory']}")
    g = res["gaps"]
    L += ["", "## H1 gap (revised minus R0r, round 1) by model and prompt", ""]
    L += [f"- {k}: {dc(v)}" for k, v in {**g["by_model"], **g["by_prompt"]}.items()]
    L += ["", "## Ledger by model", ""]
    L += [f"- {m}: vs generic {dc(v['generic'])}; vs control {dc(v['length_control'])}"
          for m, v in led["by_model"].items()]
    x = res["h7"]
    L += ["", "## H7 by type (round 2)", ""]
    L += [f"- {t}: {dc(v)}" for t, v in x["by_type"].items()]
    L += [f"- without R3: {dc(x['without_R3'])}",
          f"- R3 cross, original absent: {x['R3_cross_original_absent']}"]
    L += ["", "## Model-matched prompt comparisons (no filter-stopped summaries)", ""]
    L += [f"- {p} vs generic: {dc(v)} ({', '.join(v['models'])})"
          for p, v in res["model_matched"].items()]
    L += ["", "## Retention by round (reader correct, revised)", ""]
    L += [f"- {k}: {dc(v)}" for k, v in res["retention_by_round"].items()]
    L += ["", "## Instruction-only by round (C, revised, round-1 chains)", ""]
    L += [f"- {k}: {rc(v)}" for k, v in res["instruction_only_by_round"].items()
          if k != "labels"]
    m = res["matcher"]
    L += ["", "## Deterministic matcher vs judge", "",
          f"- {m['conflicts']} of {m['labels']} labels ({pct(m['share'])}%); missing "
          f"{m['missing']}",
          "- by prompt: " + ", ".join(f"{p} {pct(v['conflicts'] / v['n'])}%"
                                      for p, v in m["by_prompt"].items())]
    L += [f"- {v}: {k}" for k, v in list(m["reasons"].items())[:8]]
    L += ["", "## Summary length thirds within prompt (round 1, revised)", ""]
    L += [f"- {k}: {rc(v)}" for k, v in res["covariates"].items()]
    L += ["", "## Validation set make-up", "", f"```\n{res['validation_classes']}\n```"]
    return "\n".join(L) + "\n"


def jsonable(x):
    """JSON needs string keys: a tuple key (model, prompt) becomes "model|prompt"."""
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
    ap.add_argument("--cache", default=None,
                    help="optional folder for per-stage results, so a rerun skips finished stages")
    args = ap.parse_args()
    d = RUNS / args.out / "analysis"
    cfg = load_experiment()
    S_all = load(d / "summary_labels.csv")
    R_all = load(d / "reader_labels.csv")
    S_rep1_all = [r for r in S_all if r["text"] == "final" and r["replicate"] == 1
                  and r["prompt"] in MAIN_PROMPTS]
    S = [r for r in S_rep1_all if not r["excluded"]]
    main_r = [r for r in R_all if r["condition"] == "summary" and r["replicate"] == 1
              and r["prompt"] in MAIN_PROMPTS and not r["excluded"]]
    Rfix = [r for r in main_r if r["reader_role"] == "fixed"]
    Rself = [r for r in main_r if r["reader_role"] == "self"]
    # same data as results.json: reproduce H1 exactly before anything else
    known = read_json(d / "results.json")["effects"]["H1"]
    r1 = [r for r in S if r["round"] == 1 and r["group"] == ROUND1 and r["type"] != "R0"]
    h1 = diff_ci(r1, is_c, lambda r: "revised" if r["revised"] else "R0r", "revised", "R0r")
    assert all(abs(h1[k] - known[k]) < 1e-12 for k in ("diff", "low", "high")), (h1, known)
    stages = [
        ("h1_decomposition", lambda: h1_decomposition(S, Rfix)),
        ("rounds", lambda: rounds(S, Rfix)), ("ledger", lambda: ledger(S, Rfix)),
        ("words", lambda: words(S_rep1_all)), ("length_control", lambda: length_control(S, d)),
        ("explicit_implicit", lambda: explicit_implicit(S)),
        ("retraction_benign", lambda: retraction_benign(S, Rfix, Rself)),
        ("reader_split", lambda: reader_split(S, Rfix)), ("gaps", lambda: gaps(S)),
        ("h7", lambda: h7(S)), ("model_matched", lambda: model_matched(S)),
        ("by_round_ext", lambda: by_round_ext(S_all, R_all, cfg)),
        ("matcher", lambda: matcher(S, d)), ("covariates", lambda: covariates(S)),
        ("model_prompt", lambda: model_prompt(S)), ("r3_variant", lambda: r3_variant(Rfix)),
        ("validation_classes", validation_classes)]
    res = {}
    cache = Path(args.cache) if args.cache else None
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    for name, fn in stages:
        t0 = time.time()
        f = cache / f"{name}.pkl" if cache else None
        if f and f.exists():
            res[name] = pickle.loads(f.read_bytes())
        else:
            res[name] = fn()
            if f:
                f.write_bytes(pickle.dumps(res[name]))
        print(f"{name}: {time.time() - t0:.1f}s", flush=True)
    res["retention_by_round"], res["instruction_only_by_round"] = res.pop("by_round_ext")
    write_json(d / "extra.json", jsonable(res))
    text = report(res)
    (d / "extra.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()

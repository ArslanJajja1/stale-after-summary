"""Analyse the human check of the judge's labels (PREREGISTRATION 13.2 item 29; free).

    python scripts/analyze_human_validation.py --primary FILE [--second FILE]
    python scripts/analyze_human_validation.py --simulate      # test on made-up labels

FILE is a label file exported from runs/human_validation/label_tool_full.html (primary
annotator, all 480 items) or label_tool_overlap.html (second annotator, part 1, 161 items).
Written, and fixed in the pre-registration, before anyone labels. The analysis plan:

1. Human-human agreement on part 1: Cohen's kappa and raw agreement, summary facts (C/S/B/M/D)
   and answers (five labels) separately, and on "supersession error (S, B or M) or not";
   95% intervals by a bootstrap over sessions.
2. The primary annotator's labels are the reference. For each label of the judge: the share of
   its items the annotator gives the same label (precision), unweighted within the stratum and
   weighted to the population of the stratum's (model, prompt) cells. For S, B and M also the
   share the annotator calls any supersession error.
3. Population estimates, with each item's sampling weight: the share of revised facts a person
   would label S, B, M and S+B+M, next to the judge's share in the same population; the judge's
   recall of each human label; and the weighted confusion matrix.
4. Human-judge kappa on the sample (unweighted; a stratified sample, so it describes the sample).
5. Stopping rule: only the parts the primary labeler finished are used (each part is a balanced
   third of the sample); parts 1 and 2 must be finished, part 3 is the target. The weights are
   recomputed for the items used.
6. Decision rules (pre-registered): (a) all numbers above are reported whatever they show;
   (b) if the weighted human precision of the judge's B or of its M label is below 0.70, the
   paper reports B and M only merged ("unmarked or blended") in its main text, with the split
   as exploratory; (c) the human-estimated S+B+M share is reported in the results next to every
   judge-based S+B+M headline rate.
7. Items marked "unsure" stay in; a sensitivity check leaves them out.

Writes runs/human_validation/analysis/human_validation.json and .md (--out changes the folder;
--annotator the report's wording: item 31, labels from an AI annotator).
"""
from __future__ import annotations

import argparse
import math
import random
from collections import Counter

import numpy as np
from _common import RUNS, read_json, write_json

from stale.agreement import bootstrap_ci, cohen_kappa, confusion, raw_agreement
from stale.stats import N_BOOT, SEED, _weights

HV = RUNS / "human_validation"
SUM_LABELS = ("C", "S", "B", "M", "D")
ANS_LABELS = ("Correct", "Stale", "Confabulated", "Abstain", "Hedged-wrong")
SBM = {"S", "B", "M"}
THRESHOLD = 0.70


def load_labels(path, fingerprint: str) -> dict:
    d = read_json(path)
    if d.get("fingerprint") != fingerprint:
        raise SystemExit(f"{path}: label set {d.get('fingerprint')}, expected {fingerprint}.")
    return {i: r for i, r in d["labels"].items() if r.get("label")}


def wshare(items: list[dict], num, den=lambda i: 1.0, weighted: bool = True) -> dict:
    """sum(w*num)/sum(w*den) over items, with a 95% interval by a bootstrap over sessions."""
    items = [i for i in items if den(i)]
    if not items:
        return {"value": None, "low": None, "high": None, "n": 0}
    sess = sorted({i["session_id"] for i in items})
    ix = {s: k for k, s in enumerate(sess)}
    a, b = np.zeros(len(sess)), np.zeros(len(sess))
    for i in items:
        w = i["weight"] if weighted else 1.0
        a[ix[i["session_id"]]] += w * num(i)
        b[ix[i["session_id"]]] += w * den(i)
    W = _weights(len(sess), N_BOOT, SEED)
    with np.errstate(invalid="ignore", divide="ignore"):
        boot = (W @ a) / (W @ b)
    lo, hi = np.nanpercentile(boot, [2.5, 97.5])
    return {"value": float(a.sum() / b.sum()), "low": float(lo), "high": float(hi),
            "n": len(items)}


def kappa_block(a: list[str], b: list[str], clusters: list[str]) -> dict:
    if not a:
        return {"kappa": None, "low": None, "high": None, "agreement": None, "n": 0}
    k = cohen_kappa(a, b)
    lo, hi = bootstrap_ci(a, b, clusters, seed=SEED)
    return {"kappa": None if math.isnan(k) else k, "low": None if math.isnan(lo) else lo,
            "high": None if math.isnan(hi) else hi, "agreement": raw_agreement(a, b), "n": len(a)}


def simulate(key: dict, p_same: float, seed: int, base: dict | None = None,
             ids: list[str] | None = None) -> dict:
    """Made-up labels: the judge's label with probability p_same (or base's label), else
    another label at random. For testing only."""
    rng = random.Random(seed)
    out = {}
    for i in ids or key:
        k = key[i]
        labs = SUM_LABELS if "summary_label" not in k else ANS_LABELS
        src = (base or {}).get(i, {}).get("label") or k["judge_label"]
        lab = src if rng.random() < p_same else rng.choice([x for x in labs if x != src])
        out[i] = {"label": lab, "flags": [], "unsure": rng.random() < 0.05}
    return out


def reweight(items: list[dict], frame: dict) -> None:
    """Sampling weights for the items actually used: cell population / items used from the cell,
    then scaled within each stratum so that the stratum's weights add up to its population (a
    (model, prompt) cell with no item used is represented by the stratum's other cells)."""
    fkey = lambda i: ("reader:" if i["kind"] == "reader" else "") + i["stratum"]  # noqa: E731
    n = Counter((fkey(i), i["model"], i["prompt"]) for i in items)
    raw = {i["id"]: i["cell_population"] / n[(fkey(i), i["model"], i["prompt"])] for i in items}
    tot: Counter = Counter()
    for i in items:
        tot[fkey(i)] += raw[i["id"]]
    for i in items:
        i["weight"] = raw[i["id"]] * frame[fkey(i)] / tot[fkey(i)]


def finished_parts(key: dict, labels: dict) -> list[int]:
    parts = sorted({k["part"] for k in key.values()})
    return [p for p in parts if all(i in labels for i, k in key.items() if k["part"] == p)]


def analyse(key: dict, frame: dict, primary: dict, second: dict | None, drop_unsure=False) -> dict:
    items = []
    for i, k in key.items():
        if i not in primary or (drop_unsure and primary[i].get("unsure")):
            continue
        items.append(k | {"id": i, "human": primary[i]["label"],
                          "human_flags": primary[i].get("flags", []),
                          "kind": "reader" if "summary_label" in k else "summary"})
    reweight(items, frame)
    S = [i for i in items if i["kind"] == "summary"]
    R = [i for i in items if i["kind"] == "reader"]
    res: dict = {"n_labeled": {"summary": len(S), "reader": len(R)},
                 "n_items": {"summary": sum("summary_label" not in k for k in key.values()),
                             "reader": sum("summary_label" in k for k in key.values())}}

    # 2. precision of each judge label (weighted to its stratum's cells, and unweighted)
    prec = {}
    for lab in SUM_LABELS:
        its = [i for i in S if i["judge_label"] == lab]
        prec[lab] = {"weighted": wshare(its, lambda i: i["human"] == i["judge_label"]),
                     "unweighted": wshare(its, lambda i: i["human"] == i["judge_label"],
                                          weighted=False)}
        if lab in SBM:
            prec[lab]["any_sbm"] = wshare(its, lambda i: i["human"] in SBM)
    its = [i for i in S if i["judge_label"] in SBM]
    prec["SBM"] = {"weighted": wshare(its, lambda i: i["human"] in SBM),
                   "unweighted": wshare(its, lambda i: i["human"] in SBM, weighted=False)}
    for st in sorted({i["stratum"] for i in S}):
        its = [i for i in S if i["stratum"] == st]
        prec[f"stratum:{st}"] = {"weighted": wshare(its, lambda i: i["human"] == i["judge_label"])}
    flag = [i for i in S if i["stratum"] == "D_partial"]
    prec["flag:partial"] = {"weighted": wshare(flag, lambda i: "partial" in i["human_flags"])}
    res["summary_precision"] = prec

    rprec = {}
    for lab in ANS_LABELS:
        its = [i for i in R if i["judge_label"] == lab]
        if its:
            rprec[lab] = {"weighted": wshare(its, lambda i: i["human"] == i["judge_label"]),
                          "unweighted": wshare(its, lambda i: i["human"] == i["judge_label"],
                                               weighted=False)}
    both = [i for i in R if i["stratum"] == "Stale_both"]
    rprec["flag:both_unresolved"] = {"weighted": wshare(
        both, lambda i: i["human"] == "Stale" and "both_unresolved" in i["human_flags"])}
    res["reader_precision"] = rprec

    # 3. population estimates (summary facts; the frame is every stratum of the sample)
    N = sum(frame[st] for st in frame if not st.startswith("reader:"))
    judge_pop = Counter()
    for i in S:  # self-check: the weights give back the judge's own shares in the frame
        judge_pop[i["judge_label"]] += i["weight"]
    pop = {}
    for name, labs in (("S", {"S"}), ("B", {"B"}), ("M", {"M"}), ("SBM", SBM)):
        pop[name] = {"human": wshare(S, lambda i, L=labs: i["human"] in L),
                     "judge": wshare(S, lambda i, L=labs: i["judge_label"] in L),
                     "human_minus_judge": wshare(
                         S, lambda i, L=labs: (i["human"] in L) - (i["judge_label"] in L))}
    recall = {lab: wshare(S, lambda i, l=lab: i["judge_label"] == l,
                          lambda i, l=lab: i["human"] == l) for lab in SUM_LABELS}
    recall["SBM"] = wshare(S, lambda i: i["judge_label"] in SBM, lambda i: i["human"] in SBM)
    wconf = {h: {j: 0.0 for j in SUM_LABELS} for h in SUM_LABELS}
    for i in S:
        wconf[i["human"]][i["judge_label"]] += i["weight"]
    tot = sum(sum(r.values()) for r in wconf.values())
    res["population"] = {
        "frame_facts": N, "weighted_total": tot,
        "judge_shares_from_weights": {k: v / tot for k, v in sorted(judge_pop.items())},
        "rates": pop, "judge_recall_of_human_label": recall,
        "weighted_confusion_human_rows_judge_cols":
            {h: {j: v / tot for j, v in r.items()} for h, r in wconf.items()}}

    # 4. human-judge kappa on the sample
    res["human_judge"] = {
        "summary": kappa_block([i["human"] for i in S], [i["judge_label"] for i in S],
                               [i["session_id"] for i in S]),
        "reader": kappa_block([i["human"] for i in R], [i["judge_label"] for i in R],
                              [i["session_id"] for i in R]),
        "summary_confusion_human_rows_judge_cols": confusion(
            [i["human"] for i in S], [i["judge_label"] for i in S], SUM_LABELS),
        "reader_confusion_human_rows_judge_cols": confusion(
            [i["human"] for i in R], [i["judge_label"] for i in R], ANS_LABELS)}

    # 1. human-human agreement on the overlap
    if second:
        both_ids = [i for i in key if i in primary and i in second]
        ss = [i for i in both_ids if "summary_label" not in key[i]]
        rr = [i for i in both_ids if "summary_label" in key[i]]
        lab = lambda d, i: d[i]["label"]  # noqa: E731
        res["human_human"] = {
            "summary": kappa_block([lab(primary, i) for i in ss], [lab(second, i) for i in ss],
                                   [key[i]["session_id"] for i in ss]),
            "summary_sbm_vs_not": kappa_block(
                [str(lab(primary, i) in SBM) for i in ss], [str(lab(second, i) in SBM) for i in ss],
                [key[i]["session_id"] for i in ss]),
            "summary_b_m_merged": kappa_block(
                [lab(primary, i).replace("M", "B") for i in ss],
                [lab(second, i).replace("M", "B") for i in ss],
                [key[i]["session_id"] for i in ss]),
            "reader": kappa_block([lab(primary, i) for i in rr], [lab(second, i) for i in rr],
                                  [key[i]["session_id"] for i in rr]),
            "summary_confusion_primary_rows_second_cols": confusion(
                [lab(primary, i) for i in ss], [lab(second, i) for i in ss], SUM_LABELS)}

    # 5. decision rule (b)
    pb = prec["B"]["weighted"]["value"]
    pm = prec["M"]["weighted"]["value"]
    low = [x for x in (pb, pm) if x is not None]
    res["decision"] = {
        "threshold": THRESHOLD, "precision_B": pb, "precision_M": pm,
        "merge_B_and_M": bool(low) and min(low) < THRESHOLD}
    res["unsure_share"] = sum(bool(primary[i].get("unsure")) for i in key if i in primary) / \
        max(1, sum(i in primary for i in key))
    return res


def fmt(x: dict | None, signed=False) -> str:
    if not x or x.get("value") is None:
        return "n/a"
    f = (lambda v: f"{100 * v:+.1f}") if signed else (lambda v: f"{100 * v:.1f}")
    return f"{f(x['value'])} [{f(x['low'])}, {f(x['high'])}] (n={x['n']})"


def kfmt(x: dict) -> str:
    if not x or x.get("kappa") is None:
        return "n/a"
    lo = "n/a" if x["low"] is None else f"{x['low']:.2f}"
    hi = "n/a" if x["high"] is None else f"{x['high']:.2f}"
    return f"{x['kappa']:.2f} [{lo}, {hi}], agreement {100 * x['agreement']:.1f}% (n={x['n']})"


def report(res: dict, sens: dict, label: str, who: str = "person") -> str:
    """Markdown report; who names the annotator (item 31: the report wording only)."""
    W = who[0].upper() + who[1:]
    L = [f"# Check of the judge's labels: {who}{label}", "",
         f"Labeled: {res['n_labeled']['summary']} of {res['n_items']['summary']} summary facts, "
         f"{res['n_labeled']['reader']} of {res['n_items']['reader']} answers. "
         f"Marked unsure: {100 * res['unsure_share']:.1f}%.", ""]
    if "human_human" in res:
        hh = res["human_human"]
        L += ["## 1. Agreement between the two people (part 1)", "",
              f"- Summary facts, five labels: {kfmt(hh['summary'])}",
              f"- Summary facts, B and M merged: {kfmt(hh['summary_b_m_merged'])}",
              f"- Summary facts, S/B/M or not: {kfmt(hh['summary_sbm_vs_not'])}",
              f"- Answers: {kfmt(hh['reader'])}", ""]
    p = res["summary_precision"]
    L += [f"## 2. How often the {who} agrees with the judge's label (precision, %)", "",
          f"| Judge label | Weighted | Unweighted | {W} says S, B or M |", "|---|---|---|---|"]
    for lab in (*SUM_LABELS, "SBM"):
        L.append(f"| {lab} | {fmt(p[lab]['weighted'])} | {fmt(p[lab]['unweighted'])} | "
                 f"{fmt(p[lab].get('any_sbm')) if lab in SBM else ''} |")
    L += ["", f"Flag partial confirmed on D-partial items: {fmt(p['flag:partial']['weighted'])}", ""]
    rp = res["reader_precision"]
    L += ["| Judge label (answers) | Weighted | Unweighted |", "|---|---|---|"]
    for lab in ANS_LABELS:
        if lab in rp:
            L.append(f"| {lab} | {fmt(rp[lab]['weighted'])} | {fmt(rp[lab]['unweighted'])} |")
    L += ["", f"Stale + both_unresolved confirmed on flagged items: "
          f"{fmt(rp['flag:both_unresolved']['weighted'])}", ""]
    pop = res["population"]
    L += ["## 3. Shares of revised facts (population estimate, %)", "",
          f"Frame: {pop['frame_facts']:,} revised facts (weights sum to {pop['weighted_total']:,.0f}).",
          "", f"| Label | {W} | Judge | {W} minus judge |", "|---|---|---|---|"]
    for lab in ("S", "B", "M", "SBM"):
        r = pop["rates"][lab]
        L.append(f"| {lab} | {fmt(r['human'])} | {fmt(r['judge'])} | "
                 f"{fmt(r['human_minus_judge'], signed=True)} |")
    L += ["", f"Judge's recall of each {who} label (weighted, %): " + "; ".join(
        f"{k} {fmt(v)}" for k, v in pop["judge_recall_of_human_label"].items()), ""]
    hj = res["human_judge"]
    L += [f"## 4. {W}-judge kappa on the sample", "",
          f"- Summary facts: {kfmt(hj['summary'])}", f"- Answers: {kfmt(hj['reader'])}", "",
          "## 5. Decision rule", "",
          f"Weighted precision of B {fmt(p['B']['weighted'])}, of M {fmt(p['M']['weighted'])}; "
          f"threshold {100 * THRESHOLD:.0f}%. "
          + ("**B and M are reported merged in the main text.**" if res["decision"]["merge_B_and_M"]
             else "B and M stay separate."), "",
          "## 6. Without items marked unsure", "",
          f"S+B+M precision {fmt(sens['summary_precision']['SBM']['weighted'])}; "
          f"{who} S+B+M share {fmt(sens['population']['rates']['SBM']['human'])}.", ""]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--primary", help="label file from label_tool_full.html")
    ap.add_argument("--second", help="label file from label_tool_overlap.html")
    ap.add_argument("--simulate", action="store_true", help="test on made-up labels")
    ap.add_argument("--annotator", default="person",
                    help="who labeled, for the report's wording only (item 31)")
    ap.add_argument("--out", default="analysis",
                    help="output folder under runs/human_validation/ (item 31)")
    ap.add_argument("--simulate-parts", default="1,2,3",
                    help="with --simulate: parts the made-up primary labeler finished")
    a = ap.parse_args()
    K = read_json(HV / "label_key.json")
    key, frame = K["items"], K["strata_population"]
    if a.simulate:
        sim_parts = {int(x) for x in a.simulate_parts.split(",")}
        primary = simulate(key, 0.8, 1, ids=[i for i in key if key[i]["part"] in sim_parts])
        second = simulate(key, 0.85, 2, base=primary,
                          ids=[i for i in key if key[i]["part"] == 1])
        out, label = HV / "analysis" / "simulated", "SIMULATED labels (a test, not data), "
        # self-check: labels equal to the judge's give precision 1, kappa 1, no difference
        same = {i: {"label": k["judge_label"], "flags": [], "unsure": False}
                for i, k in key.items()}
        chk = analyse(key, frame, same, same)
        assert abs(chk["summary_precision"]["SBM"]["weighted"]["value"] - 1) < 1e-12
        assert abs(chk["human_judge"]["summary"]["kappa"] - 1) < 1e-12
        assert abs(chk["population"]["rates"]["SBM"]["human_minus_judge"]["value"]) < 1e-12
        n_frame = sum(v for s, v in frame.items() if not s.startswith("reader:"))
        assert abs(chk["population"]["weighted_total"] - n_frame) < 1e-6
        print("Self-check passed: judge labels as human labels give precision 1, kappa 1, "
              "weights summing to the frame.")
    else:
        if not a.primary:
            raise SystemExit("Give --primary FILE (or --simulate).")
        primary = load_labels(a.primary, K["fingerprint_full"])
        second = load_labels(a.second, K["fingerprint_overlap"]) if a.second else None
        out, label = HV / a.out, ""
    # stopping rule: only parts the primary labeler finished; parts 1 and 2 at least
    done = finished_parts(key, primary)
    if not {1, 2} <= set(done):
        raise SystemExit(f"Finished parts: {done}. Parts 1 and 2 must be finished first.")
    if second is not None and 1 not in finished_parts(
            {i: k for i, k in key.items() if k["part"] == 1}, second):
        raise SystemExit("The second labeler has not finished part 1.")
    key = {i: k for i, k in key.items() if k["part"] in done}
    label = f" ({label}parts used: {', '.join(map(str, done))})"
    res = analyse(key, frame, primary, second)
    sens = analyse(key, frame, primary, second, drop_unsure=True)
    res["parts_used"] = done
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "human_validation.json", {"main": res, "without_unsure": sens,
                                               "simulated": a.simulate})
    md = report(res, sens, label, a.annotator)
    (out / "human_validation.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()

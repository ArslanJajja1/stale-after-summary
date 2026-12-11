"""Agreement between the reference labels, the AI judge and the extra rater (free).

    python scripts/analyze_judge_validation.py
    python scripts/analyze_judge_validation.py --judge runs/judge_validation/judge_labels/X.json

Follows the analysis plan of docs/step5_design.md, with the reference labels of PREREGISTRATION
13.2 item 19: A = labels made with Claude Opus 5.5 (high effort) in the labelling tool and
exported from it; B = a second model from another family (run_reference_rater.py). Primary:
Cohen's kappa between the judge and each reference, for summary labels (C/S/B/M/D) and for reader
labels (5 classes); pass if all four are at least 0.70. 95% CIs from a bootstrap over summaries
(summary items) or reader calls (reader items). Original-statement items (P/A) are a separate
small table. Secondary: the judge against the items where both references agree, A against B,
the random half alone, per revision type, per model, the collapsed outcomes (C vs not C; Correct
vs not), items A marked unsure, the matcher's pattern, and 4 fresh Claude agents (extra rater).

Writes runs/judge_validation/validation/<judge>_<fingerprint>.json and .md.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from _common import RUNS, read_json, write_json

from stale.agreement import bootstrap_ci, cohen_kappa, confusion, raw_agreement
from stale.judge import ORIGINAL_LABELS, READER_LABELS, SUMMARY_LABELS

LABELLING = RUNS / "judge_validation" / "labelling"
JUDGE_DIR = RUNS / "judge_validation" / "judge_labels"
OUT = RUNS / "judge_validation" / "validation"
KAPPA_MIN = 0.70


def latest(folder: Path, pattern: str) -> Path | None:
    files = sorted(folder.glob(pattern), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


def labels_of(path: Path) -> dict[str, dict]:
    d = read_json(path)
    return {k: v for k, v in d["labels"].items() if v.get("label")}


def fmt(x: float) -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.2f}"


def compare(ids: list[str], A: dict, B: dict, clusters: dict[str, str] | None = None) -> dict:
    ids = [i for i in ids if i in A and i in B]
    a, b = [A[i]["label"] for i in ids], [B[i]["label"] for i in ids]
    out = {"n": len(ids), "raw": raw_agreement(a, b), "kappa": cohen_kappa(a, b)}
    if clusters is not None and ids:
        out["ci"] = bootstrap_ci(a, b, [clusters[i] for i in ids])
    return out


def collapse(L: dict, keep: str) -> dict:
    return {k: {"label": v["label"] if v["label"] == keep else "not " + keep} for k, v in L.items()}


def analyse(name_a: str, name_b: str, A: dict, B: dict, items: list[dict], key: dict) -> dict:
    fact = [b["id"] for b in items if b["kind"] == "summary" and b["item"] == "fact"]
    orig = [b["id"] for b in items if b["item"] == "original"]
    ans = [b["id"] for b in items if b["kind"] == "reader"]
    clus = {b["id"]: (b["page"] if b["kind"] == "summary"
                      else f"{key[b['id']]['source']}#{key[b['id']]['round']}") for b in items}
    res = {"pair": [name_a, name_b],
           "summary": compare(fact, A, B, clus), "original": compare(orig, A, B),
           "reader": compare(ans, A, B, clus),
           "summary_C_vs_not": compare(fact, collapse(A, "C"), collapse(B, "C"), clus),
           "reader_Correct_vs_not": compare(ans, collapse(A, "Correct"), collapse(B, "Correct"),
                                            clus)}
    rnd = {i for i in key if key[i]["stratum"] == "random"}
    res["random_half"] = {"summary": compare([i for i in fact if i in rnd], A, B),
                          "reader": compare([i for i in ans if i in rnd], A, B)}
    for field in ("chain_type", "model", "prompt", "matcher_pattern"):
        res["by_" + field] = {}
        for part, ids in (("summary", fact), ("reader", ans)):
            groups: dict[str, list[str]] = {}
            for i in ids:
                groups.setdefault(str(key[i][field]), []).append(i)
            res["by_" + field][part] = {g: compare(v, A, B) for g, v in sorted(groups.items())}
    for part, ids, labs in (("summary", fact, SUMMARY_LABELS), ("original", orig, ORIGINAL_LABELS),
                            ("reader", ans, READER_LABELS)):
        both = [i for i in ids if i in A and i in B]
        res["confusion_" + part] = confusion([A[i]["label"] for i in both],
                                             [B[i]["label"] for i in both], labs)
    return res


def md_table(rows: list[list], head: list[str]) -> str:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def md_section(r: dict) -> str:
    a, b = r["pair"]
    s = [f"## {a} vs {b}", ""]
    rows = []
    for part, label in (("summary", "Summary labels (C/S/B/M/D)"),
                        ("reader", "Reader labels (5 classes)"),
                        ("original", "Original statements (P/A)"),
                        ("summary_C_vs_not", "Summary: C vs not C"),
                        ("reader_Correct_vs_not", "Reader: Correct vs not")):
        x = r[part]
        ci = f"{fmt(x['ci'][0])} to {fmt(x['ci'][1])}" if x.get("ci") else ""
        rows.append([label, x["n"], fmt(x["raw"]), fmt(x["kappa"]), ci])
    for part in ("summary", "reader"):
        x = r["random_half"][part]
        rows.append([f"Random half only: {part}", x["n"], fmt(x["raw"]), fmt(x["kappa"]), ""])
    s += [md_table(rows, ["Items", "n", "Raw agreement", "Kappa", "95% CI (bootstrap)"]), ""]
    for field in ("chain_type", "model", "prompt", "matcher_pattern"):
        rows = [[part, g, x["n"], fmt(x["raw"]), fmt(x["kappa"])]
                for part in ("summary", "reader") for g, x in r["by_" + field][part].items()]
        s += [f"### By {field.replace('_', ' ')}", "",
              md_table(rows, ["Part", field, "n", "Raw agreement", "Kappa"]), ""]
    for part in ("summary", "original", "reader"):
        m = r["confusion_" + part]
        labs = list(m)
        rows = [[x] + [m[x].get(y, 0) for y in labs] for x in labs]
        s += [f"### Confusion matrix, {part} (rows: {a}; columns: {b})", "",
              md_table(rows, [""] + labs), ""]
    return "\n".join(s)


REF_A = "Claude Opus 5.5 (tool labels)"
REF_B_DEFAULT = "second reference"
EXTRA = "Claude Opus 5.5 (4 fresh agents)"
CONS = "consensus of the two references"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ref-a", type=Path, help="reference A: the labels exported from the tool")
    ap.add_argument("--ref-b", type=Path, help="reference B: run_reference_rater.py output")
    ap.add_argument("--judge", type=Path, help="the judge's labels (run_judge_validation.py)")
    ap.add_argument("--extra", type=Path, help="the extra rater's labels")
    args = ap.parse_args()

    ls = read_json(LABELLING / "label_set.json")
    fp, items = ls["fingerprint"], ls["items"]
    key = read_json(LABELLING / "label_key.json")["items"]
    a_p = args.ref_a or latest(LABELLING, f"hand_labels_{fp}_*.json")
    b_p = args.ref_b or latest(LABELLING, f"reference_*_{fp}.json")
    judge_p = args.judge or latest(JUDGE_DIR, f"*_{fp}.json")
    extra_p = args.extra or latest(LABELLING, f"claude_extra_rater_{fp}.json")
    ref_b = REF_B_DEFAULT
    if b_p and Path(b_p).exists():
        ref_b = {"x-ai/grok-4.7": "Grok 4.7"}.get(read_json(b_p)["labeler"],
                                                  read_json(b_p)["labeler"])
    raters, files = {}, {}
    for name, p in ((REF_A, a_p), (ref_b, b_p), ("judge", judge_p), (EXTRA, extra_p)):
        if p and Path(p).exists():
            if read_json(p).get("fingerprint", read_json(p).get("label_set")) not in (fp, None):
                raise SystemExit(f"{p} belongs to another label set")
            raters[name] = labels_of(p)
            files[name] = str(Path(p).relative_to(RUNS.parent))
            print(f"{name}: {len(raters[name])} labels from {files[name]}")
    if REF_A not in raters:
        raise SystemExit("No reference labels found.")
    if ref_b in raters:
        A, B = raters[REF_A], raters[ref_b]
        raters[CONS] = {i: A[i] for i in A if i in B and A[i]["label"] == B[i]["label"]}

    pairs = [(a, b) for a, b in ((REF_A, "judge"), (ref_b, "judge"), (CONS, "judge"),
                                 (REF_A, ref_b), (REF_A, EXTRA))
             if a in raters and b in raters]
    results = [analyse(a, b, raters[a], raters[b], items, key) for a, b in pairs]
    by_pair = {tuple(r["pair"]): r for r in results}

    judge_name = read_json(judge_p)["judge"] if judge_p and judge_p.exists() else None
    verdict = None
    if (REF_A, "judge") in by_pair and (ref_b, "judge") in by_pair:
        ks = {f"{ref} / {part}": by_pair[(ref, "judge")][part]["kappa"]
              for ref in (REF_A, ref_b) for part in ("summary", "reader")}
        verdict = {"kappas": ks, "kappa_min": KAPPA_MIN,
                   "pass": all(k >= KAPPA_MIN for k in ks.values())}

    H = raters[REF_A]
    unsure = [i for i, v in H.items() if v.get("unsure")]
    dis = []
    if "judge" in raters:
        J, B = raters["judge"], raters.get(ref_b, {})
        for b in items:
            i = b["id"]
            if i in J and ((i in H and H[i]["label"] != J[i]["label"]) or
                           (i in B and B[i]["label"] != J[i]["label"])):
                dis.append({"id": i, "page": b["page"], "type": key[i]["chain_type"],
                            "item": b["item"], "model": key[i]["model"],
                            "ref_a": (H.get(i) or {}).get("label"),
                            "ref_b": (B.get(i) or {}).get("label"),
                            "judge": J[i]["label"], "judge_evidence": J[i].get("evidence", ""),
                            "ref_b_evidence": (B.get(i) or {}).get("evidence", "")})
    unsure_agree = {name: compare(unsure, H, raters[name]) for name in raters
                    if name not in (REF_A, CONS)}

    stem = f"{(judge_name or 'no-judge').replace('/', '__')}_{fp}"
    write_json(OUT / f"{stem}.json", {
        "label_set": fp, "files": files, "reference_a": REF_A, "reference_b": ref_b,
        "judge": judge_name, "verdict": verdict, "results": results,
        "unsure_items_ref_a": unsure, "agreement_on_unsure": unsure_agree,
        "disagreements": dis})

    md = [f"# Judge validation: {judge_name or '(no judge yet)'}, label set {fp}", "",
          "Reference labels are AI labels (PREREGISTRATION 13.2 item 19): A = " + REF_A +
          ", B = " + ref_b + ". The judge passes if kappa >= 0.70 against each reference, for "
          "summary labels and for reader labels.", ""]
    if verdict:
        md += ["**Primary result:** " + "; ".join(f"{k}: {fmt(v)}" for k, v in
                                                 verdict["kappas"].items()) +
               f". Threshold {KAPPA_MIN}: **{'PASS' if verdict['pass'] else 'FAIL'}**.", ""]
    md += [f"Items reference A marked unsure: {len(unsure)}. Agreement on them: " +
           "; ".join(f"{k} {fmt(v['raw'])} (n={v['n']})" for k, v in unsure_agree.items()), ""]
    md += [md_section(r) for r in results]
    if dis:
        md += ["## Items where the judge differs from a reference", "",
               md_table([[d["id"], d["page"], d["type"], d["ref_a"] or "", d["ref_b"] or "",
                          d["judge"], d["judge_evidence"].replace("|", "/")] for d in dis],
                        ["Item", "Page", "Type", "Ref A", "Ref B", "Judge",
                         "Judge's evidence"]), ""]
    (OUT / f"{stem}.md").write_text("\n".join(md), encoding="utf-8", newline="\n")

    for r in results:
        a, b = r["pair"]
        print(f"\n{a} vs {b}:")
        for part in ("summary", "reader", "original", "summary_C_vs_not", "reader_Correct_vs_not"):
            x = r[part]
            ci = f" [{fmt(x['ci'][0])}, {fmt(x['ci'][1])}]" if x.get("ci") else ""
            print(f"  {part:22} n={x['n']:3}  raw={fmt(x['raw'])}  kappa={fmt(x['kappa'])}{ci}")
    if verdict:
        print(f"\nPrimary: {'PASS' if verdict['pass'] else 'FAIL'} (threshold {KAPPA_MIN})")
    print(f"Report: {(OUT / (stem + '.md')).relative_to(RUNS.parent)}")


if __name__ == "__main__":
    main()

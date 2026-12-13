"""Rates from the judge's labels of a results folder (free; development data in Step 6).

    python scripts/score_results.py --out judge_validation

Summary side: share of chains labelled C / S / B / M / D, for revised chains (R1 to R6) and for
the controls (R0, R0r), by prompt, by model and by revision type. Reader side: share of answers
labelled Correct / Stale / Confabulated / Abstain / Hedged-wrong. These are descriptive numbers
for prompt design and the pilot checks (ceiling, effect sizes); the confirmatory analysis of the
main run is Step 8. Writes runs/<out>/scores.json and runs/<out>/scores.md.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict

from _common import RUNS, read_json, write_json
from make_label_set import skeleton

from stale.experiment import load_experiment
from stale.judge import READER_LABELS, SUMMARY_LABELS, reader_items, summary_items

REVISED = ("R1", "R2", "R3", "R4", "R5", "R6")
TYPES = ("R0", "R0r") + REVISED


def summary_rows(out) -> list[dict]:
    rows = []
    for f in sorted((out / "judge" / "summaries").glob("*/*/*.json")):
        d = read_json(f)
        sk = skeleton(d["session_id"])
        for rd in d["rounds"]:
            for it in summary_items(sk, rd["round"]):
                lab = rd["labels"].get(it["id"])
                if it["item"] != "fact" or lab is None:
                    continue
                c = it["chain"]
                rows.append({"model": d["model"], "prompt": d["prompt"], "round": rd["round"],
                             "replicate": d.get("replicate") or 1,
                             "session": d["session_id"], "type": c["type"],
                             "chain_id": c["chain_id"], "group": c["group"],
                             "location": c.get("location"), "position": c.get("position_bin"),
                             "label": lab["label"]})
    return rows


def reader_rows(out) -> list[dict]:
    rows = []
    for f in sorted((out / "judge" / "reader").glob("*/*/*/*/*.json")):
        d = read_json(f)
        src = read_json(RUNS.parent / d["source"])
        sk = skeleton(d["session_id"])
        for rd, srd in zip(d["rounds"], src["rounds"]):
            for it in reader_items(sk, srd["answers"]):
                lab = rd["labels"].get(it["id"])
                if lab is None:
                    continue
                reader = d.get("reader")
                rows.append({"model": d["model"], "prompt": d["prompt"], "round": rd["round"],
                             "replicate": d.get("replicate") or 1,
                             "reader": reader.get("model") if isinstance(reader, dict) else reader,
                             "condition": d.get("condition"), "mode": src.get("mode"),
                             "session": d["session_id"], "chain_id": it["chain_id"],
                             "type": it["chain"]["type"], "label": lab["label"]})
    return rows


def rates(rows: list[dict], labels: tuple[str, ...]) -> dict:
    c = Counter(r["label"] for r in rows)
    n = len(rows)
    return {"n": n, **{lab: (c[lab] / n if n else None) for lab in labels}}


def table(rows: list[dict], key, labels, groups) -> list[list]:
    by = defaultdict(list)
    for r in rows:
        by[key(r)].append(r)
    out = []
    for g in groups(by):
        x = rates(by[g], labels)
        out.append([g if isinstance(g, str) else " / ".join(map(str, g)), x["n"]] +
                   [f"{x[lab]:.2f}" if x[lab] is not None else "" for lab in labels])
    return out


def md(rows: list[list], head: list[str]) -> str:
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] +
                     ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out = RUNS / args.out
    S_all, R_all = summary_rows(out), reader_rows(out)
    # main tables: replicate 1 (replicates 2-3 only enter the stability check, RQ5), and for the
    # reader the fixed reader on the summary alone, batched questions
    fixed = load_experiment()["reader"]["id"]
    S = [r for r in S_all if r["replicate"] == 1]
    main_r = [r for r in R_all if r["replicate"] == 1 and r["reader"] in (fixed, None)
              and r["condition"] in ("summary", None)]
    single = [r for r in main_r if r["mode"] == "single"]
    R = [r for r in main_r if r["mode"] != "single"]
    grp = lambda r: "revised" if r["type"] in REVISED else "control (R0, R0r)"  # noqa: E731
    s_head = ["Group", "n"] + list(SUMMARY_LABELS)
    r_head = ["Group", "n"] + list(READER_LABELS)
    sort = lambda by: sorted(by)  # noqa: E731
    parts = [f"# Judge-based rates: runs/{args.out}", "",
             f"{len(S)} summary labels (facts only), {len(R)} reader labels.", "",
             "## Summaries: revised vs control chains, by prompt", "",
             md(table(S, lambda r: (r["prompt"], grp(r)), SUMMARY_LABELS, sort), s_head), "",
             "## Summaries, revised chains: by model and prompt", "",
             md(table([r for r in S if r["type"] in REVISED], lambda r: (r["model"], r["prompt"]),
                      SUMMARY_LABELS, sort), s_head), "",
             "## Summaries: by prompt and revision type", "",
             md(table(S, lambda r: (r["prompt"], r["type"]), SUMMARY_LABELS,
                      lambda by: sorted(by, key=lambda g: (g[0], TYPES.index(g[1])))), s_head), "",
             "## Summaries, revised chains: by round", "",
             md(table([r for r in S if r["type"] in REVISED], lambda r: (r["prompt"], r["round"]),
                      SUMMARY_LABELS, sort), s_head), ""]
    if R:
        parts += ["## Reader answers: revised vs control chains, by prompt", "",
                  md(table(R, lambda r: (r["prompt"], grp(r)), READER_LABELS, sort), r_head), "",
                  "## Reader answers, revised chains: by model", "",
                  md(table([r for r in R if r["type"] in REVISED], lambda r: r["model"],
                           READER_LABELS, sort), r_head), ""]
    if single:
        key = lambda r: (r["model"], r["prompt"], r["session"], r["round"], r["chain_id"])  # noqa: E731
        bat = {key(r): r["label"] for r in R if r["mode"] == "batched"}
        pairs = [(bat[key(r)], r["label"]) for r in single if key(r) in bat]
        same = sum(a == b for a, b in pairs)
        rate = lambda xs, lab: sum(x == lab for x in xs) / len(xs) if xs else 0  # noqa: E731
        b_l, s_l = [a for a, _ in pairs], [b for _, b in pairs]
        parts += ["## Batched vs single questions (same summaries, pre-registration 6.3)", "",
                  f"{len(pairs)} answers asked both ways; same label in {same} "
                  f"({same / max(len(pairs), 1):.1%}).", "",
                  md([[m, len(pairs)] + [f"{rate(x, lab):.3f}" for lab in READER_LABELS]
                      for m, x in (("batched", b_l), ("single", s_l))],
                     ["Mode", "n"] + list(READER_LABELS)), "",
                  md(sorted([[f"{a} -> {b}", n] for (a, b), n in Counter(
                      p for p in pairs if p[0] != p[1]).items()], key=lambda x: -x[1]),
                     ["Batched -> single", "n"]), ""]
    (out / "scores.md").write_text("\n".join(parts), encoding="utf-8", newline="\n")
    write_json(out / "scores.json", {"summary_rows": S_all, "reader_rows": R_all})
    print("\n".join(parts[:9]))
    print(f"Full tables: {(out / 'scores.md').relative_to(RUNS.parent)}")


if __name__ == "__main__":
    main()

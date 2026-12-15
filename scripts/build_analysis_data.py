"""Flat tables of every judge label for the Step 8 analysis (free; no API calls).

    python scripts/build_analysis_data.py --out experiment

Reads runs/<out>/judge/ (summaries, first drafts, reader answers, baselines), the compaction
files (summary length, empty summaries, finish reasons, length control) and the skeletons, and
writes runs/<out>/analysis/:

  summary_labels.csv  one row per fact in one summary (final summaries and Gemini CLI first
                      drafts), with the chain's design factors and the full-history reader's
                      label for the same chain and round (the exclusion rule, pre-registration 10)
  reader_labels.csv   one row per reader answer (fixed reader on summaries, retention and first
                      drafts; self-reading), with the summary label it was drawn from
  baseline_labels.csv one row per baseline answer (full history, no history)
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from _common import RUNS, read_json
from make_label_set import skeleton

from stale.experiment import load_experiment
from stale.judge import reader_items, summary_items

REVISED = {"R1", "R2", "R3", "R4", "R5", "R6"}

S_COLS = ["text", "model", "core", "prompt", "replicate", "round", "session", "domain", "length",
          "ext_session", "chain_id", "slot", "kind", "type", "revised", "style", "group",
          "location", "position", "label", "C", "flags", "orig_label", "empty", "filtered",
          "truncated", "words", "ledger_words", "within", "fh_label", "excluded"]
R_COLS = ["condition", "reader_role", "reader", "selection", "model", "core", "prompt",
          "replicate", "round", "session", "domain", "length", "chain_id", "slot", "kind", "type",
          "revised", "group", "location", "position", "label", "flags", "sum_label", "fh_label",
          "excluded"]
B_COLS = ["condition", "round", "session", "domain", "length", "chain_id", "slot", "kind",
          "type", "revised", "group", "location", "position", "label", "flags"]


def chain_fields(sk: dict, c: dict) -> dict:
    return {"session": sk["session_id"], "domain": sk["domain"], "length": sk["length_level"],
            "chain_id": c["chain_id"], "slot": f"{sk['domain']}:{c['slot']}", "kind": c["kind"],
            "type": c["type"], "revised": int(c["type"] in REVISED), "group": c["group"],
            "location": c.get("location") or "", "position": c.get("position_bin") or ""}


def flags(lab: dict) -> str:
    return "|".join(lab.get("flags") or [])


def baselines(out: Path) -> tuple[list[dict], dict]:
    rows, full = [], {}
    for f in sorted((out / "judge" / "baselines").glob("*/*/s[0-9][0-9][0-9].json")):
        d = read_json(f)
        src = read_json(out.parent.parent / d["source"])
        sk = skeleton(d["session_id"])
        for rd, srd in zip(d["rounds"], src["rounds"]):
            for it in reader_items(sk, srd["answers"]):
                lab = rd["labels"].get(it["id"])
                if lab is None:
                    continue
                rows.append({"condition": d["condition"], "round": rd["round"],
                             **chain_fields(sk, it["chain"]), "label": lab["label"],
                             "flags": flags(lab)})
                if d["condition"] == "full_history":
                    full[(d["session_id"], rd["round"], it["chain_id"])] = lab["label"]
    return rows, full


def summaries(out: Path, cfg: dict, full: dict) -> tuple[list[dict], dict]:
    core = set(cfg["plan"]["core_models"])
    ext = set(cfg["plan"]["extension_sessions"])
    rows, by_key = [], {}
    for text, folder in (("final", "summaries"), ("first_draft", "first_drafts")):
        for f in sorted((out / "judge" / folder).glob("*/*/s[0-9][0-9][0-9]_rep*.json")):
            d = read_json(f)
            comp = read_json(out / "compactions" / f.relative_to(out / "judge" / folder))
            sk = skeleton(d["session_id"])
            crounds = {r["round"]: r for r in comp["rounds"]}
            orig, file_rows = {}, []
            for rd in d["rounds"]:
                k = rd["round"]
                cr = crounds[k]
                summary = cr.get("first_draft") if text == "first_draft" else cr["summary"]
                reasons = [c.get("finish_reason") for c in cr.get("calls", [])]
                lm = cr.get("length_match") or {}
                items = summary_items(sk, k)
                for it in items:
                    lab = rd["labels"].get(it["id"])
                    if lab is not None and it["item"] == "original":
                        orig[it["chain_id"]] = lab["label"]
                for it in items:
                    lab = rd["labels"].get(it["id"])
                    if it["item"] != "fact" or lab is None:
                        continue
                    fh = full.get((d["session_id"], k, it["chain_id"]))
                    row = {"text": text, "model": d["model"], "core": int(d["model"] in core),
                           "prompt": d["prompt"], "replicate": d.get("replicate") or 1,
                           "round": k, **chain_fields(sk, it["chain"]),
                           "ext_session": int(d["session_id"] in ext),
                           "style": it["chain"].get("style") or "", "label": lab["label"],
                           "C": int(lab["label"] == "C"), "flags": flags(lab),
                           "orig_label": "", "empty": int(not (summary or "").strip()),
                           "filtered": int("content_filter" in reasons),
                           "truncated": int("length" in reasons),
                           "words": cr.get("words") if text == "final" else
                           len((summary or "").split()),
                           "ledger_words": lm.get("target_words", ""),
                           "within": "" if not lm else int(bool(lm.get("within"))),
                           "fh_label": fh or "", "excluded": int(fh != "Correct")}
                    file_rows.append(row)
                    by_key[(text, d["model"], d["prompt"], row["replicate"], d["session_id"], k,
                            it["chain_id"])] = lab["label"]
            # original statement of each cross-boundary chain in the round-1 summary (item 5)
            for row in file_rows:
                row["orig_label"] = orig.get(row["chain_id"], "")
            rows.extend(file_rows)
    return rows, by_key


def readers(out: Path, cfg: dict, full: dict, sum_labels: dict) -> list[dict]:
    core = set(cfg["plan"]["core_models"])
    fixed = cfg["reader"]["id"]
    rows = []
    for f in sorted((out / "judge" / "reader").glob("*/*/*/*/s[0-9][0-9][0-9]_rep*.json")):
        d = read_json(f)
        src = read_json(out.parent.parent / d["source"])
        sk = skeleton(d["session_id"])
        reader = d["reader"]["model"] if isinstance(d.get("reader"), dict) else d.get("reader")
        cond = d.get("condition") or "summary"
        text = "first_draft" if cond == "first_draft" else "final"
        rep = d.get("replicate") or 1
        for rd, srd in zip(d["rounds"], src["rounds"]):
            k = rd["round"]
            for it in reader_items(sk, srd["answers"]):
                lab = rd["labels"].get(it["id"])
                if lab is None:
                    continue
                fh = full.get((d["session_id"], k, it["chain_id"]))
                rows.append({"condition": cond,
                             "reader_role": "fixed" if reader == fixed else "self",
                             "reader": reader, "selection": src.get("selection") or "all",
                             "model": d["model"], "core": int(d["model"] in core),
                             "prompt": d["prompt"], "replicate": rep, "round": k,
                             **chain_fields(sk, it["chain"]), "label": lab["label"],
                             "flags": flags(lab),
                             "sum_label": sum_labels.get((text, d["model"], d["prompt"], rep,
                                                          d["session_id"], k, it["chain_id"]), ""),
                             "fh_label": fh or "", "excluded": int(fh != "Correct")})
    return rows


def write(path: Path, cols: list[str], rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="experiment")
    args = ap.parse_args()
    out = RUNS / args.out
    cfg = load_experiment()
    dest = out / "analysis"
    dest.mkdir(exist_ok=True)
    b_rows, full = baselines(out)
    s_rows, sum_labels = summaries(out, cfg, full)
    r_rows = readers(out, cfg, full, sum_labels)
    write(dest / "baseline_labels.csv", B_COLS, b_rows)
    write(dest / "summary_labels.csv", S_COLS, s_rows)
    write(dest / "reader_labels.csv", R_COLS, r_rows)
    print(f"{len(b_rows)} baseline, {len(s_rows)} summary and {len(r_rows)} reader labels -> "
          f"{dest.relative_to(RUNS.parent)}")


if __name__ == "__main__":
    main()

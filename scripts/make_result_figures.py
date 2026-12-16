"""Paper figures from the Step 8 results and the Step 11 analyses (free, no network).

    python scripts/make_result_figures.py --out experiment

Reads runs/<out>/analysis/results.json and extra.json and writes to paper/figures/ (PDF, plus a
PNG preview):
  rounds  C rate of round-1 facts after compactions 1, 2 and 3: (a) revised facts, repeated and
          single-mention controls; (b) revised facts by prompt. 95% cluster-bootstrap intervals.
  forest  supersession gap (revised minus R0r, round 1) by model and by prompt, with intervals
The Step 8 figures fact_types and error_labels are no longer used in the paper (their numbers
are in Tables 3 and 6); the functions are kept so that the Step 8 outputs can be rebuilt.
Every number in a figure is also in a table or the text of the paper. Text is at least 8 pt at
column width. Colours: the validated categorical palette of the dataviz method (light mode),
fixed order.
"""
from __future__ import annotations

import argparse
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from _common import ROOT, RUNS  # noqa: E402

TEXT, MUTED, GRID = "#191919", "#666666", "#d9d9d9"
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
GRAY = "#8a8a8a"
TYPE_NAMES = {"R0": "single control", "R0r": "repeated control", "R1": "update",
              "R2": "retraction", "R3": "exception", "R4": "scope narrowing",
              "R5": "reversion", "R6": "multi-step update"}
PROMPT_NAMES = {"anthropic_api": "Anthropic API", "codex_cli": "Codex CLI",
                "gemini_cli": "Gemini CLI", "generic": "Generic", "ledger": "Ledger (ours)",
                "length_control": "Length-matched control"}
PROMPTS = ["anthropic_api", "codex_cli", "gemini_cli", "generic", "length_control", "ledger"]


def style() -> None:
    plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.edgecolor": MUTED,
                         "axes.labelcolor": TEXT, "xtick.color": MUTED, "ytick.color": MUTED,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "pdf.fonttype": 42})


def save(fig, name: str) -> None:
    out = ROOT / "paper" / "figures" / name
    fig.savefig(out.with_suffix(".pdf"), bbox_inches="tight")
    fig.savefig(out.with_suffix(".png"), dpi=200, bbox_inches="tight")
    plt.close(fig)


def fact_types(res: dict) -> None:
    by = res["prevalence"]["round1_by_type"]
    order = ["R0", "R0r", "R1", "R2", "R3", "R4", "R5", "R6"]
    fig, ax = plt.subplots(figsize=(3.0, 2.1))
    for i, t in enumerate(order):
        y = len(order) - 1 - i
        c = by[t]["C_ci"]
        col = GRAY if t in ("R0", "R0r") else BLUE
        ax.plot([100 * c["low"], 100 * c["high"]], [y, y], color=col, lw=2,
                solid_capstyle="round")
        ax.plot(100 * c["rate"], y, "o", color=col, ms=4.5, mec="white", mew=1)
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels([f"{TYPE_NAMES[t]} ({t})" for t in reversed(order)], color=TEXT)
    ax.set_xlabel("Facts kept current after one compaction (%)")
    ax.set_xlim(70, 100)
    ax.grid(axis="x", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    save(fig, "fact_types")


def error_labels(res: dict) -> None:
    by = res["prevalence"]["by_prompt"]
    labs = [("S", "stale", BLUE), ("B", "both, unmarked", ORANGE), ("M", "blended", AQUA),
            ("D", "dropped", YELLOW)]
    fig, ax = plt.subplots(figsize=(3.0, 1.9))
    for i, p in enumerate(PROMPTS):
        y = len(PROMPTS) - 1 - i
        left = 0.0
        for lab, _, col in labs:
            w = 100 * by[p][lab]
            ax.barh(y, w, left=left, height=0.62, color=col, edgecolor="white", linewidth=1)
            left += w
    ax.set_yticks(range(len(PROMPTS)))
    ax.set_yticklabels([PROMPT_NAMES[p] for p in reversed(PROMPTS)], color=TEXT)
    ax.set_xlabel("Revised facts, all rounds (%)")
    ax.grid(axis="x", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for _, _, c in labs]
    ax.legend(handles, [f"{n} ({lab})" for lab, n, _ in labs], loc="lower center",
              bbox_to_anchor=(0.4, 1.0), ncol=2, frameon=False, fontsize=6,
              handlelength=1.0, columnspacing=1.0)
    save(fig, "error_labels")


def _label_ends(ax, ends, x, gap) -> None:
    """Direct labels at the right end of lines, nudged apart so that they never overlap."""
    ends.sort()
    for i in range(1, len(ends)):
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + gap)
    for y, name in ends:
        ax.text(x, y, name, va="center", fontsize=8, color=TEXT)


def _line(ax, xs, pts, colour, lw=1.6, ls="-", z=2) -> None:
    ys = [100 * p["rate"] for p in pts]
    lo = [100 * (p["rate"] - p["low"]) for p in pts]
    hi = [100 * (p["high"] - p["rate"]) for p in pts]
    ax.errorbar(xs, ys, yerr=[lo, hi], color=colour, lw=lw, ls=ls, marker="o", ms=3.5,
                mec="white", mew=0.8, elinewidth=0.8, capsize=0, zorder=z)


def rounds(res: dict, extra: dict) -> None:
    fig, (a, b) = plt.subplots(2, 1, figsize=(3.0, 4.3), gridspec_kw={"hspace": 0.45})
    # (a) revised facts and the two controls
    r = extra["rounds"]
    ends = []
    for key, name, col in (("revised", "Revised", BLUE), ("R0r", "Repeated control", ORANGE),
                           ("R0", "Single-mention control", AQUA)):
        pts = [r[key]["C"][str(k)] if str(k) in r[key]["C"] else r[key]["C"][k] for k in (1, 2, 3)]
        _line(a, [1, 2, 3], pts, col, z=3 if key == "revised" else 2)
        ends.append([100 * pts[-1]["rate"], name])
    _label_ends(a, ends, 3.1, 3.2)
    a.set_title("(a) Revised facts and controls, all prompts", fontsize=8, loc="left", color=TEXT)
    # (b) revised facts by prompt
    by = res["prevalence"]["by_round_prompt"]
    colours = {"ledger": BLUE, "length_control": ORANGE, "generic": AQUA,
               "anthropic_api": "#5c5c5c", "codex_cli": "#8a8a8a", "gemini_cli": "#b3b3b3"}
    ends = []
    for p in PROMPTS:
        pts = [by[f"{p}|{k}"] for k in (1, 2, 3)]
        _line(b, [1, 2, 3], pts, colours[p], lw=2 if p in ("ledger", "length_control", "generic")
              else 1.3, z=3 if p == "ledger" else 2)
        ends.append([100 * pts[-1]["rate"], PROMPT_NAMES[p].replace(" (ours)", "")
                     .replace("Length-matched control", "Length-matched")])
    nf = res["prevalence"]["by_round_prompt_nofilter"]
    pts = [nf[f"gemini_cli|{k}"] for k in (1, 2, 3)]
    _line(b, [1, 2, 3], pts, colours["gemini_cli"], lw=1.3, ls=(0, (3, 1.5)))
    ends.append([100 * pts[-1]["rate"], "Gemini CLI, no filter-stopped"])
    _label_ends(b, ends, 3.1, 2.9)
    b.set_title("(b) Revised facts by prompt", fontsize=8, loc="left", color=TEXT)
    for ax in (a, b):
        ax.set_xticks([1, 2, 3])
        ax.set_xlim(0.85, 3.0)
        ax.set_ylabel("C rate (%)")
        ax.grid(axis="y", color=GRID, lw=0.5)
        ax.set_axisbelow(True)
    b.set_xlabel("Compaction round")
    save(fig, "rounds")


MODEL_ROWS = [("claude-haiku-5.5", "Claude Haiku 5.5"), ("gpt-6-luna", "GPT-6 Luna"),
              ("deepseek-v4.1-flash-1017", "DeepSeek V4.1 Flash"), ("qwen4-35b-a3b", "Qwen4 35B"),
              ("gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite$^\\dagger$"),
              ("gpt-6.2-sol", "GPT-6.2 Sol$^\\dagger$")]


def forest(extra: dict) -> None:
    g = extra["gaps"]
    rows = [(name, g["by_model"][m]) for m, name in MODEL_ROWS if m in g["by_model"]]
    rows.append(None)
    rows += [(PROMPT_NAMES[p].replace(" (ours)", "").replace("Length-matched control",
                                                            "Length-matched"), g["by_prompt"][p])
             for p in PROMPTS]
    fig, ax = plt.subplots(figsize=(3.0, 2.9))
    n = len(rows)
    labels, ticks = [], []
    for i, row in enumerate(rows):
        y = n - 1 - i
        if row is None:
            ax.axhline(y, color=GRID, lw=0.8)
            continue
        name, v = row
        ax.plot([100 * v["low"], 100 * v["high"]], [y, y], color=BLUE, lw=1.8,
                solid_capstyle="round")
        ax.plot(100 * v["diff"], y, "o", color=BLUE, ms=4.5, mec="white", mew=1, zorder=3)
        labels.append(name)
        ticks.append(y)
    ax.axvline(0, color=MUTED, lw=0.8)
    ax.set_yticks(ticks)
    ax.set_yticklabels(labels, color=TEXT)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("Revised minus repeated control, round 1 (points)")
    ax.grid(axis="x", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    save(fig, "forest")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="experiment")
    args = ap.parse_args()
    d = RUNS / args.out / "analysis"
    res = json.loads((d / "results.json").read_text(encoding="utf-8"))
    extra = json.loads((d / "extra.json").read_text(encoding="utf-8"))
    style()
    rounds(res, extra)
    forest(extra)
    print("Wrote paper/figures/rounds, forest (.pdf, .png)")


if __name__ == "__main__":
    main()

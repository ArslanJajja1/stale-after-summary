"""Paper figures from the Step 8 results (free, no network).

    python scripts/make_result_figures.py --out experiment

Reads runs/<out>/analysis/results.json and writes to paper/figures/ (PDF, plus a PNG preview):
  fact_types   round-1 C rate by revision type, with cluster-bootstrap 95% intervals
  error_labels share of S, B, M and D among revised facts, by prompt (all rounds)
  rounds       C rate of round-1 revised chains after compactions 1, 2 and 3, by prompt
Every number in a figure is also in a table of the paper (the figures carry no value labels).
Colours: the validated categorical palette of the dataviz method (light mode), fixed order.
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
    plt.rcParams.update({"font.family": "serif", "font.size": 7, "axes.edgecolor": MUTED,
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


def rounds(res: dict) -> None:
    by = res["prevalence"]["by_round_prompt"]
    colours = {"ledger": BLUE, "length_control": ORANGE, "generic": AQUA,
               "anthropic_api": "#5c5c5c", "codex_cli": "#8a8a8a", "gemini_cli": "#b3b3b3"}
    fig, ax = plt.subplots(figsize=(3.0, 2.1))
    ends = []
    for p in PROMPTS:
        ys = [100 * by[f"{p}|{k}"]["rate"] for k in (1, 2, 3)]
        lw = 2 if p in ("ledger", "length_control", "generic") else 1.4
        ax.plot([1, 2, 3], ys, color=colours[p], lw=lw, marker="o", ms=3.5, mec="white",
                mew=0.8, zorder=3 if p == "ledger" else 2)
        ends.append([ys[-1], PROMPT_NAMES[p]])
    # Gemini CLI without the summaries Claude Haiku's content filter cut short (dashed)
    nf = res["prevalence"]["by_round_prompt_nofilter"]
    ys = [100 * nf[f"gemini_cli|{k}"]["rate"] for k in (1, 2, 3)]
    ax.plot([1, 2, 3], ys, color=colours["gemini_cli"], lw=1.4, ls=(0, (3, 1.5)), marker="o",
            ms=3.5, mec="white", mew=0.8, zorder=2)
    ends.append([ys[-1], "Gemini CLI, excl. filtered"])
    # end labels, nudged apart so they never overlap
    ends.sort()
    gap = 2.4
    for i in range(1, len(ends)):
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + gap)
    for y, name in ends:
        ax.text(3.08, y, name, va="center", fontsize=6, color=TEXT)
    ax.set_xticks([1, 2, 3])
    ax.set_xticklabels(["1", "2", "3"])
    ax.set_xlabel("Compaction round")
    ax.set_ylabel("Revised facts kept current (%)")
    ax.set_xlim(0.85, 3.0)
    ax.grid(axis="y", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    save(fig, "rounds")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="experiment")
    args = ap.parse_args()
    res = json.loads((RUNS / args.out / "analysis" / "results.json").read_text(encoding="utf-8"))
    style()
    fact_types(res)
    error_labels(res)
    rounds(res)
    print("Wrote paper/figures/fact_types, error_labels, rounds (.pdf, .png)")


if __name__ == "__main__":
    main()

"""Paper figures from the Step 8 results and the Step 11 analyses (free, no network).

    python scripts/make_result_figures.py --out experiment

Reads runs/<out>/analysis/results.json, extra.json and review2.json and writes to paper/figures/
(PDF, plus a PNG preview):
  outcomes  after one compaction: share of facts with an outdated-value error (labels S, B, M)
            and share dropped (D), for revised facts, the two controls and each revision type
  rounds    (a) dropped facts and outdated-value errors after compactions 1, 2 and 3, for revised
            facts and both controls; (b) current rate of revised facts at rounds 1 and 3 by prompt
  reader    what the fixed reader answers, by the label of the fact in the summary
  forest    current rate of revised facts minus repeated controls (round 1), by model and prompt
Intervals are 95% cluster-bootstrap intervals over sessions. Every number in a figure is also in
a table or the text of the paper.

Design (dataviz method, light mode, static image): one colour per meaning in every figure --
blue = kept current / correct, orange = outdated-value error / wrong answer, aqua = dropped /
abstains; the two rounds of the dumbbell use two steps of the blue ramp. The colours were
checked with the method's validator (validate_palette.js: categorical #257de0,#f47230,#00b894;
ordinal #84b9f3,#257de0,#0f4a96). Marks are thin, bars have a rounded data end, touching fills
are separated by a white gap, markers carry a white ring, text is in ink colours (never in a
series colour) and is at least 7 pt at the printed size.

The Step 8 figures fact_types and error_labels are no longer used in the paper; their functions
are kept at the end so that the Step 8 outputs can be rebuilt (--legacy).
"""
from __future__ import annotations

import argparse
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import PathPatch  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402

from _common import ROOT, RUNS  # noqa: E402

# ink and chrome
TEXT, MUTED, GRID, BASE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
# one colour per meaning (categorical slots 1-3, validated as a set)
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
# two steps of the blue ramp for "round 1 -> round 3" (validated as an ordinal ramp)
BLUE_LIGHT, BLUE_DARK = "#84b9f3", "#0f4a96"
GRAY = "#8a8a8a"                      # legacy figures only

COL, WIDE = 3.03, 6.30                # column and text width of the paper, inches
FS, FS_SMALL = 8.0, 7.0               # font sizes, points
MINUS = "\u2212"

TYPE_NAMES = {"R0": "Single-mention control", "R0r": "Repeated control", "R1": "Update",
              "R2": "Retraction", "R3": "Exception", "R4": "Scope narrowing",
              "R5": "Reversion", "R6": "Multi-step update"}
PROMPT_NAMES = {"anthropic_api": "Anthropic API", "codex_cli": "Codex CLI",
                "gemini_cli": "Gemini CLI", "generic": "Generic", "ledger": "Ledger",
                "length_control": "Length-matched"}
PROMPTS = ["anthropic_api", "codex_cli", "gemini_cli", "generic", "length_control", "ledger"]
MODEL_ROWS = [("claude-haiku-5.5", "Claude Haiku 5.5"), ("gpt-6-luna", "GPT-6 Luna"),
              ("deepseek-v4.1-flash-1017", "DeepSeek V4.1 Flash"),
              ("qwen4-35b-a3b", "Qwen4 35B-A3B"),
              ("gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite\u2020"),
              ("gpt-6.2-sol", "GPT-6.2 Sol\u2020")]


# ------------------------------------------------------------------------------ helpers

def style() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": FS, "axes.edgecolor": BASE, "axes.linewidth": 0.8,
        "axes.labelcolor": MUTED, "axes.labelsize": FS, "xtick.color": MUTED,
        "ytick.color": MUTED, "xtick.labelsize": FS_SMALL, "ytick.labelsize": FS_SMALL,
        "xtick.major.size": 0, "ytick.major.size": 0, "xtick.major.pad": 3,
        "ytick.major.pad": 3, "axes.spines.top": False, "axes.spines.right": False,
        "pdf.fonttype": 42, "ps.fonttype": 42, "axes.unicode_minus": False})


def save(fig, name: str) -> None:
    out = ROOT / "paper" / "figures" / name
    fig.savefig(out.with_suffix(".pdf"))
    fig.savefig(out.with_suffix(".png"), dpi=300)
    plt.close(fig)


def axes_in(fig, left, bottom, width, height):
    """Axes placed in inches from the lower-left corner of the figure."""
    w, h = fig.get_figwidth(), fig.get_figheight()
    return fig.add_axes([left / w, bottom / h, width / w, height / h])


def per_point(ax) -> tuple[float, float]:
    """Data units per typographic point along x and y (limits and position must be final)."""
    fig, bb = ax.figure, ax.get_position()
    w = fig.get_figwidth() * 72 * bb.width
    h = fig.get_figheight() * 72 * bb.height
    (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
    return abs(x1 - x0) / w, abs(y1 - y0) / h


def hbar(ax, x0, x1, y, thick, colour, radius=3.0, rounded=True) -> None:
    """Horizontal bar from x0 to x1 centred on y, `thick` points thick. The data end (x1) is
    rounded with `radius` points; the start is square."""
    if x1 <= x0:
        return
    dx, dy = per_point(ax)
    t = thick * dy / 2
    rx = min(radius * dx, x1 - x0) if rounded else 0.0
    ry = min(radius * dy, t) if rounded else 0.0
    k = 0.5523
    v = [(x0, y - t), (x1 - rx, y - t),
         (x1 - rx + k * rx, y - t), (x1, y - t + ry - k * ry), (x1, y - t + ry),
         (x1, y + t - ry),
         (x1, y + t - ry + k * ry), (x1 - rx + k * rx, y + t), (x1 - rx, y + t),
         (x0, y + t), (x0, y - t)]
    c = [MPath.MOVETO, MPath.LINETO, MPath.CURVE4, MPath.CURVE4, MPath.CURVE4, MPath.LINETO,
         MPath.CURVE4, MPath.CURVE4, MPath.CURVE4, MPath.LINETO, MPath.CLOSEPOLY]
    ax.add_patch(PathPatch(MPath(v, c), facecolor=colour, edgecolor="none", lw=0, zorder=3))


def grid(ax, axis="x") -> None:
    ax.grid(axis=axis, color=GRID, lw=0.6)
    ax.set_axisbelow(True)


def dot(ax, x, y, colour, size=6.0, z=5) -> None:
    """Marker with a white ring (about 8 px across at print size, 2 px ring)."""
    ax.plot([x], [y], "o", ms=size, mfc=colour, mec="white", mew=1.4, zorder=z,
            clip_on=False)


def swatch(colour):
    return Line2D([], [], marker="s", ls="", ms=6.5, mfc=colour, mec="none")


def dot_key(colour):
    return Line2D([], [], marker="o", ls="", ms=6.0, mfc=colour, mec="white", mew=1.0)


def line_key(colour):
    return Line2D([], [], color=colour, lw=1.6, marker="o", ms=5.0, mfc=colour, mec="white",
                  mew=1.0)


def legend(fig, handles, labels, x, y, ncol=3) -> None:
    """Legend placed in inches from the lower-left corner (left edge, vertical centre)."""
    w, h = fig.get_figwidth(), fig.get_figheight()
    fig.legend(handles, labels, loc="center left", bbox_to_anchor=(x / w, y / h), ncol=ncol,
               frameon=False, fontsize=FS_SMALL, labelcolor=MUTED, handlelength=1.3,
               handletextpad=0.4, columnspacing=1.2, borderpad=0, borderaxespad=0)


def pct(x: float, d: int = 1) -> str:
    return f"{100 * x:.{d}f}"


def signed(x: float) -> str:
    """Percentage-point difference with a real minus sign, from the unrounded value."""
    s = f"{abs(100 * x):.1f}"
    return (MINUS if x < 0 else "+") + s


# ------------------------------------------------------------------------------ figures

def outcomes(rev: dict) -> None:
    """Outdated-value errors and dropped facts after one compaction, by fact group and type."""
    head = rev["headline"]["all_six_prompts"]["labels"]
    by_type = rev["ranges"]["by_type"]
    top = [("All revised facts", head["revised"]), ("Repeated control", head["R0r"]),
           ("Single-mention control", head["R0"])]
    types = sorted(by_type.items(), key=lambda kv: -kv[1]["SBM"]["rate"])
    rows, y = [], 0.0
    for name, v in top:
        rows.append((y, name, v))
        y += 1
    header_y = y + 0.05
    y += 0.95
    for t, v in types:
        rows.append((y, TYPE_NAMES[t], v))
        y += 1

    fig = plt.figure(figsize=(COL, 3.10))
    ax = axes_in(fig, 1.20, 0.42, COL - 1.20 - 0.05, 3.10 - 0.42 - 0.30)
    ax.set_xlim(0, 24)
    ax.set_ylim(y - 0.45, -0.60)
    dx, _ = per_point(ax)
    for yc, _, v in rows:
        for off, key, col in ((-0.20, "SBM", ORANGE), (0.20, "D", AQUA)):
            m = v[key]
            hbar(ax, 0, 100 * m["rate"], yc + off, 5.0, col, radius=2.5)
            ax.plot([100 * m["low"], 100 * m["high"]], [yc + off] * 2, color=TEXT, lw=0.6,
                    zorder=4, solid_capstyle="butt")
            ax.text(100 * max(m["high"], m["rate"]) + 3.0 * dx, yc + off, pct(m["rate"]),
                    va="center", ha="left", fontsize=FS_SMALL, color=TEXT)
    ax.set_yticks([r[0] for r in rows])
    ax.set_yticklabels([r[1] for r in rows], color=TEXT, fontsize=FS)
    ax.text(-0.02, header_y, "Revised facts by type", transform=ax.get_yaxis_transform(),
            ha="right", va="center", fontsize=FS_SMALL, color=MUTED)
    ax.set_xticks([0, 5, 10, 15, 20])
    ax.set_xlabel("Share of facts after one compaction (%)", loc="right")
    ax.spines["left"].set_color(BASE)
    ax.spines["bottom"].set_visible(False)
    grid(ax)
    legend(fig, [swatch(ORANGE), swatch(AQUA)], ["Outdated-value errors", "Dropped"],
           1.20, 3.10 - 0.13, ncol=2)
    save(fig, "outcomes")


def rounds(res: dict, extra: dict) -> None:
    """(a) dropped facts and outdated-value errors by round; (b) current rate by prompt."""
    fig = plt.figure(figsize=(WIDE, 2.50))
    H = 2.50
    # ---- (a) three small panels
    r = extra["rounds"]
    pw, gap, left, bottom, ph = 0.86, 0.12, 0.40, 0.42, 1.60
    panels = [("revised", "Revised facts"), ("R0r", "Repeated control"),
              ("R0", "Single-mention control")]
    for i, (key, title) in enumerate(panels):
        ax = axes_in(fig, left + i * (pw + gap), bottom, pw, ph)
        ax.set_xlim(0.72, 4.05)
        ax.set_ylim(0, 28)
        for meas, col in (("D", AQUA), ("SBM", ORANGE)):
            pts = [r[key][meas][str(k)] for k in (1, 2, 3)]
            ys = [100 * p["rate"] for p in pts]
            ax.fill_between([1, 2, 3], [100 * p["low"] for p in pts],
                            [100 * p["high"] for p in pts], color=col, alpha=0.16, lw=0,
                            zorder=2)
            ax.plot([1, 2, 3], ys, color=col, lw=1.6, solid_capstyle="round", zorder=3)
            for x, yv in zip((1, 2, 3), ys):
                dot(ax, x, yv, col, size=5.5)
            ax.text(3.22, max(ys[-1], 1.4), pct(pts[-1]["rate"]), va="center", ha="left",
                    fontsize=FS_SMALL, color=TEXT)
        ax.set_xticks([1, 2, 3])
        ax.set_yticks([0, 10, 20])
        if i:
            ax.set_yticklabels([])
        else:
            ax.set_ylabel("Share of facts (%)")
        ax.spines["left"].set_visible(False)
        ax.set_title(title, fontsize=FS_SMALL, color=TEXT, loc="left", pad=3)
        grid(ax, "y")
        if i == 1:
            ax.set_xlabel("Compaction round")
    fig.text(left / WIDE, (H - 0.11) / H, "(a)", fontsize=FS, color=TEXT, fontweight="bold",
             va="center")
    legend(fig, [line_key(AQUA), line_key(ORANGE)], ["Dropped", "Outdated-value errors"],
           left + 0.24, H - 0.115, ncol=2)

    # ---- (b) dumbbell: current rate of revised facts, round 1 -> round 3, by prompt
    by = res["prevalence"]["by_round_prompt"]
    nf = res["prevalence"]["by_round_prompt_nofilter"]
    rows = [(PROMPT_NAMES[p], None, by[f"{p}|1"], by[f"{p}|3"]) for p in PROMPTS]
    rows.append(("Gemini CLI", "(not filter-stopped)", nf["gemini_cli|1"], nf["gemini_cli|3"]))
    rows.sort(key=lambda t: -t[3]["rate"])
    bl = left + 3 * pw + 2 * gap + 0.30 + 1.02
    bw = WIDE - bl - 0.50
    ax = axes_in(fig, bl, bottom, bw, ph + 0.10)
    ax.set_xlim(64, 93)
    ax.set_ylim(len(rows) - 0.5, -0.5)
    for i, (name, sub, a, b) in enumerate(rows):
        ax.plot([100 * b["rate"], 100 * a["rate"]], [i, i], color=BASE, lw=1.6, zorder=2,
                solid_capstyle="round")
        dot(ax, 100 * a["rate"], i, BLUE_LIGHT)
        dot(ax, 100 * b["rate"], i, BLUE_DARK)
        ax.text(1.03, i, signed(b["rate"] - a["rate"]), transform=ax.get_yaxis_transform(),
                va="center", ha="left", fontsize=FS_SMALL, color=TEXT)
        if sub:
            ax.text(-0.04, i - 0.20, name, transform=ax.get_yaxis_transform(), ha="right",
                    va="center", fontsize=FS, color=TEXT)
            ax.text(-0.04, i + 0.25, sub, transform=ax.get_yaxis_transform(), ha="right",
                    va="center", fontsize=FS_SMALL, color=MUTED)
        else:
            ax.text(-0.04, i, name, transform=ax.get_yaxis_transform(), ha="right",
                    va="center", fontsize=FS, color=TEXT)
    ax.text(1.03, -0.80, "Change", transform=ax.get_yaxis_transform(), va="center", ha="left",
            fontsize=FS_SMALL, color=MUTED)
    ax.set_yticks([])
    ax.set_xticks([70, 80, 90])
    ax.set_xlabel("Revised facts kept current (%)")
    ax.spines["left"].set_visible(False)
    grid(ax)
    fig.text((bl - 1.02) / WIDE, (H - 0.11) / H, "(b)", fontsize=FS, color=TEXT,
             fontweight="bold", va="center")
    legend(fig, [dot_key(BLUE_LIGHT), dot_key(BLUE_DARK)], ["Round 1", "Round 3"],
           bl - 1.02 + 0.24, H - 0.115, ncol=2)
    widest = max(100 * (v["high"] - v["low"]) / 2 for v in list(by.values()) + list(nf.values()))
    print(f"  rounds (b): widest 95% interval is +/- {widest:.1f} points")
    save(fig, "rounds")


def reader(rev: dict) -> None:
    """What the fixed reader answers, by the label of the fact in the summary."""
    rb = rev["reader_by_label"]
    rows = [("Current", "C"), ("Stale", "S"), ("Both-unmarked\nor blended", "BM"),
            ("Dropped", "D")]
    parts = [("correct", BLUE), ("wrong", ORANGE), ("abstain", AQUA)]
    fig = plt.figure(figsize=(COL, 1.95))
    ax = axes_in(fig, 1.10, 0.42, COL - 1.10 - 0.12, 1.95 - 0.42 - 0.32)
    ax.set_xlim(0, 100)
    ax.set_ylim(len(rows) - 0.5, -0.5)
    dx, _ = per_point(ax)
    gap = 1.2 * dx                       # white gap between touching segments (about 2 px)
    rend = fig.canvas.get_renderer()
    for i, (_, key) in enumerate(rows):
        shares = [100 * rb[key][p]["rate"] for p, _ in parts]
        assert abs(sum(shares) - 100) < 1e-6, (key, shares)
        tiny = [w < 3 * gap for w in shares]     # a sliver keeps its width: neighbours give the gap
        x = 0.0
        for j, ((_, col), w) in enumerate(zip(parts, shares)):
            last = j == len(parts) - 1
            cut0 = 0 if j == 0 or tiny[j] else (gap if tiny[j - 1] else gap / 2)
            cut1 = 0 if last or tiny[j] else (gap if tiny[j + 1] else gap / 2)
            x0, x1 = x + cut0, x + w - cut1
            hbar(ax, x0, x1, i, 11.0, col, radius=3.0, rounded=last)
            # the share is printed inside the segment only where it fits with padding
            t = ax.text(x0 + 3.5 * dx, i, f"{w:.1f}", va="center", ha="left",
                        fontsize=FS_SMALL, color="white", fontweight="bold", zorder=6)
            need = t.get_window_extent(rend).width * 72 / fig.dpi + 7.0
            if (x1 - x0) / dx < need:
                t.remove()
            x += w
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows], color=TEXT, fontsize=FS, linespacing=1.05)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel("Share of the reader's answers (%)")
    ax.spines["left"].set_color(BASE)
    ax.spines["bottom"].set_visible(False)
    grid(ax)
    fig.text(0.09 / COL, (0.42 + (1.95 - 0.42 - 0.32) / 2) / 1.95, "Fact in the summary",
             fontsize=FS, color=MUTED, va="center", ha="center", rotation=90)
    legend(fig, [swatch(BLUE), swatch(ORANGE), swatch(AQUA)], ["Correct", "Wrong", "Abstains"],
           1.10, 1.95 - 0.13, ncol=3)
    save(fig, "reader")


def forest(extra: dict) -> None:
    """Current rate of revised facts minus repeated controls at round 1, by model and prompt."""
    g = extra["gaps"]
    rows = [("By model", None)]
    rows += [(name, g["by_model"][m]) for m, name in MODEL_ROWS if m in g["by_model"]]
    rows += [("By prompt", None)]
    rows += [(PROMPT_NAMES[p], g["by_prompt"][p]) for p in PROMPTS]
    fig = plt.figure(figsize=(COL, 3.05))
    ax = axes_in(fig, 1.24, 0.56, COL - 1.24 - 0.40, 3.05 - 0.56 - 0.06)
    ax.set_xlim(-27, 2.5)
    ax.set_ylim(len(rows) - 0.4, -0.6)
    for i, (name, v) in enumerate(rows):
        if v is None:
            ax.text(-0.04, i, name, transform=ax.get_yaxis_transform(), ha="right",
                    va="center", fontsize=FS_SMALL, color=MUTED)
            continue
        ax.plot([100 * v["low"], 100 * v["high"]], [i, i], color=BLUE, lw=1.6,
                solid_capstyle="round", zorder=3)
        dot(ax, 100 * v["diff"], i, BLUE)
        ax.text(-0.04, i, name, transform=ax.get_yaxis_transform(), ha="right", va="center",
                fontsize=FS, color=TEXT)
        ax.text(1.04, i, signed(v["diff"]), transform=ax.get_yaxis_transform(), ha="left",
                va="center", fontsize=FS_SMALL, color=TEXT)
    ax.axvline(0, color=BASE, lw=0.8, zorder=1)
    ax.set_yticks([])
    ax.set_xticks([-20, -10, 0])
    ax.set_xticklabels([f"{MINUS}20", f"{MINUS}10", "0"])
    ax.set_xlabel("Current rate of revised facts minus\nrepeated controls, round 1 (points)")
    ax.spines["left"].set_visible(False)
    grid(ax)
    save(fig, "forest")


# ------------------------------------------------------------------------------ legacy (Step 8)

LEGACY_TYPES = {"R0": "single control", "R0r": "repeated control", "R1": "update",
                "R2": "retraction", "R3": "exception", "R4": "scope narrowing",
                "R5": "reversion", "R6": "multi-step update"}


def legacy_style() -> None:
    plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.edgecolor": MUTED,
                         "axes.labelcolor": TEXT, "xtick.color": MUTED, "ytick.color": MUTED,
                         "xtick.major.size": 3.5, "ytick.major.size": 3.5,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "pdf.fonttype": 42})


def legacy_save(fig, name: str) -> None:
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
    ax.set_yticklabels([f"{LEGACY_TYPES[t]} ({t})" for t in reversed(order)], color=TEXT)
    ax.set_xlabel("Facts kept current after one compaction (%)")
    ax.set_xlim(70, 100)
    ax.grid(axis="x", color="#d9d9d9", lw=0.5)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    legacy_save(fig, "fact_types")


def error_labels(res: dict) -> None:
    by = res["prevalence"]["by_prompt"]
    labs = [("S", "stale", BLUE), ("B", "both, unmarked", ORANGE), ("M", "blended", AQUA),
            ("D", "dropped", YELLOW)]
    names = {**PROMPT_NAMES, "ledger": "Ledger (ours)", "length_control": "Length-matched control"}
    fig, ax = plt.subplots(figsize=(3.0, 1.9))
    for i, p in enumerate(PROMPTS):
        y = len(PROMPTS) - 1 - i
        left = 0.0
        for lab, _, col in labs:
            w = 100 * by[p][lab]
            ax.barh(y, w, left=left, height=0.62, color=col, edgecolor="white", linewidth=1)
            left += w
    ax.set_yticks(range(len(PROMPTS)))
    ax.set_yticklabels([names[p] for p in reversed(PROMPTS)], color=TEXT)
    ax.set_xlabel("Revised facts, all rounds (%)")
    ax.grid(axis="x", color="#d9d9d9", lw=0.5)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for _, _, c in labs]
    ax.legend(handles, [f"{n} ({lab})" for lab, n, _ in labs], loc="lower center",
              bbox_to_anchor=(0.4, 1.0), ncol=2, frameon=False, fontsize=6,
              handlelength=1.0, columnspacing=1.0)
    legacy_save(fig, "error_labels")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="experiment")
    ap.add_argument("--legacy", action="store_true",
                    help="also rebuild the two Step 8 figures that the paper no longer uses")
    args = ap.parse_args()
    d = RUNS / args.out / "analysis"
    res = json.loads((d / "results.json").read_text(encoding="utf-8"))
    extra = json.loads((d / "extra.json").read_text(encoding="utf-8"))
    rev = json.loads((d / "review2.json").read_text(encoding="utf-8"))
    style()
    outcomes(rev)
    rounds(res, extra)
    reader(rev)
    forest(extra)
    print("Wrote paper/figures/outcomes, rounds, reader, forest (.pdf, .png)")
    if args.legacy:
        legacy_style()
        fact_types(res)
        error_labels(res)
        print("Wrote paper/figures/fact_types, error_labels (.pdf, .png)")


if __name__ == "__main__":
    main()

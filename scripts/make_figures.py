"""Paper figures that come from the dataset design (free, no network).

    python scripts/make_figures.py

Writes paper/figures/session_layout.pdf (and a .png preview): where every fact turn of one
real development-split skeleton sits across the three segments.
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from _common import ROOT, load_skeletons  # noqa: E402

TYPE_NAMES = {"R0": "single control", "R0r": "repeated control", "R1": "update",
              "R2": "retraction", "R3": "exception", "R4": "scope narrowing",
              "R5": "reversion", "R6": "multi-step update"}
ORDER = ["R0", "R0r", "R1", "R2", "R3", "R4", "R5", "R6"]

# Colour by role, shape as a second cue; every row also carries a text label.
STYLE = {
    "control": {"color": "#8a8a8a", "marker": "o", "label": "Round-1 control (R0, R0r)"},
    "revised": {"color": "#257de0", "marker": "o", "label": "Round-1 revised (R1-R6)"},
    "cross": {"color": "#f47230", "marker": "D", "label": "Round-2 cross-boundary"},
    "within": {"color": "#00b894", "marker": "^", "label": "Round-2 within-history"},
}
TEXT, MUTED, GRID = "#191919", "#666666", "#d9d9d9"


def pick_session():
    sks = load_skeletons("dev")
    # a 20K session keeps the three segments at readable widths; prefer one whose two extra
    # chains are revised types and whose round-2 pair mixes two kinds, to show more variety
    short = [s for s in sks if s["length_level"] == "20K"]
    for s in short:
        if not set(s["extras"]) & {"R0", "R0r"} and len(set(s["extras"])) == 2 \
                and set(s["round2_pair"]) != {"R3", "R4"}:
            return s
    return short[0]


def main() -> None:
    sk = pick_session()
    seg_len = [s["target_tokens"] / 1000 for s in sk["segments"]]
    offset = [0, seg_len[0], seg_len[0] + seg_len[1]]
    r1 = sorted([c for c in sk["chains"] if c["group"] == "round1"],
                key=lambda c: (ORDER.index(c["type"]), c["chain_id"]))
    r2 = sorted([c for c in sk["chains"] if c["group"] == "round2"],
                key=lambda c: (c["type"], c["location"] != "cross"))
    rows = r1 + r2

    plt.rcParams.update({"font.family": "serif", "font.size": 7, "axes.edgecolor": MUTED,
                         "axes.labelcolor": TEXT, "xtick.color": MUTED, "ytick.color": TEXT})
    fig, ax = plt.subplots(figsize=(6.3, 3.0))
    n = len(rows)

    # thirds of segment 1 (position bins) and segment backgrounds
    for k, name in enumerate(["early", "middle", "late"]):
        x0 = seg_len[0] * k / 3
        if k % 2 == 0:
            ax.axvspan(x0, x0 + seg_len[0] / 3, color="#f2f2f2", zorder=0, lw=0)
        ax.text(x0 + seg_len[0] / 6, n - 0.15, f"{name} third", ha="center", va="bottom",
                color=MUTED, fontsize=6)
    for k in range(3):
        end = offset[k] + seg_len[k]
        ax.axvline(end, color=TEXT, lw=0.8, ls=(0, (3, 2)), zorder=1)
        ax.text(end - 0.3, -0.6, f"compaction {k + 1}", ha="right", va="center", fontsize=6,
                color=TEXT)
        ax.text(offset[k] + seg_len[k] / 2, n + 0.55,
                f"Segment {k + 1} ({seg_len[k]:.0f}K)", ha="center", va="bottom",
                fontsize=7, color=TEXT, fontweight="bold")
    if r2:
        ax.axhline(len(r2) - 0.5, color=GRID, lw=0.6, zorder=1)

    for i, c in enumerate(rows):
        y = n - 1 - i
        role = ("control" if c["type"] in ("R0", "R0r") else "revised") \
            if c["group"] == "round1" else c["location"]
        st = STYLE[role]
        xs = [offset[m["segment"] - 1] + m["target_frac"] * seg_len[m["segment"] - 1]
              for m in c["mentions"]]
        ax.plot(xs, [y] * len(xs), color=st["color"], lw=1.0, zorder=2)
        for j, x in enumerate(xs):
            ax.scatter([x], [y], s=22, marker=st["marker"], zorder=3, linewidths=1.0,
                       facecolors="white" if j == 0 else st["color"], edgecolors=st["color"])
        where = f", {c['location']}" if c["location"] else ""
        ax.text(-0.6, y, f"{c['type']} {TYPE_NAMES[c['type']]} ({c['kind']}{where})",
                ha="right", va="center", fontsize=6.3, color=TEXT)

    total = sum(seg_len)
    ax.set_xlim(0, total + 0.3)
    ax.set_ylim(-1.0, n + 1.3)
    ax.set_yticks([])
    ax.set_xticks([x for x in range(0, int(total) + 1, 5)])
    ax.set_xlabel("Position in the session (thousand tokens)", labelpad=4)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)

    handles = [Line2D([0], [0], color=s["color"], marker=s["marker"], lw=1.0, markersize=4.5,
                      markerfacecolor=s["color"], label=s["label"]) for s in STYLE.values()]
    handles.append(Line2D([0], [0], color=MUTED, marker="o", lw=0, markersize=4.5,
                          markerfacecolor="white", label="first mention (hollow)"))
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.0), ncol=3,
               frameon=False, fontsize=6, handlelength=1.6, columnspacing=1.4)
    fig.subplots_adjust(left=0.27, right=0.99, top=0.9, bottom=0.27)
    out = ROOT / "paper" / "figures" / "session_layout"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out.with_suffix(".pdf"))
    fig.savefig(out.with_suffix(".png"), dpi=200)
    print(f"Wrote {out.with_suffix('.pdf')} (session {sk['session_id']})")


if __name__ == "__main__":
    main()

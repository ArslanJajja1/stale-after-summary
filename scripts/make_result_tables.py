"""LaTeX tables of the results (free, no network).

    python scripts/make_result_tables.py --out experiment

Reads runs/<out>/analysis/results.json, extra.json (scripts/extra_analyses.py) and review2.json
(scripts/review2_analyses.py) and writes paper/tables/*.tex, so that every number in the paper's
result tables comes straight from the analysis output:
  hypotheses.tex   H1-H7: rates, difference with 95% CI, odds ratio, Holm p, verdict, and
                   whether the effect is specific to revised facts
  prompts.tex      labels of revised facts by prompt (all rounds), median words, and the
                   difference from the generic prompt on the same models, sessions and rounds
  types.tex        round-1 labels by revision type (appendix)
  reader.tex       fixed reader's answers by the summary's label, Stale split in two (appendix)
                   (prompts, types and reader report B and M merged: PREREGISTRATION items
                   29 and 31, decision rule b; the split stays in the analysis files)
  subsets.tex      round-1 outcomes of revised facts on subsets of the data: without the
                   study's own prompts, without filter-stopped summaries, by wording, by model
                   and by prompt (appendix; PREREGISTRATION item 34)
  position.tex     late vs. early last mention for revised facts and both controls (appendix;
                   item 34)
  model_prompt.tex current rate of revised facts by model and prompt, with intervals (appendix)
  secondary.tex    secondary analyses (appendix)
  main_model.tex   the section 8 model on all revised facts (RQ2; appendix)
  robustness.tex   H1-H7 under the checks: clustered-SE model, core models only, no filtered
                   summaries (appendix)
  transitions.tex  label in one summary vs. the next summary of the same session (appendix)
  by_type.tex      explicit vs. implicit wording and H7 by revision type (appendix)

Words used in the paper (Step 11, second review): "current rate" for the pre-registered
"C rate", "outdated-value errors" for the labels S, B and M together (the pre-registered
"supersession errors"), and "ledger prompt" for the "supersession ledger".
"""
from __future__ import annotations

import argparse
import json

from _common import ROOT, RUNS

PROMPTS = ["anthropic_api", "codex_cli", "gemini_cli", "generic", "length_control", "ledger"]
PROMPT_NAMES = {"anthropic_api": "Anthropic API", "codex_cli": "Codex CLI",
                "gemini_cli": "Gemini CLI", "generic": "Generic", "ledger": "Ledger",
                "length_control": "Length-matched"}
TYPE_NAMES = {"R0": "Single-mention control", "R0r": "Repeated control", "R1": "Update",
              "R2": "Retraction", "R3": "Exception", "R4": "Scope narrowing",
              "R5": "Reversion", "R6": "Multi-step update"}
MODELS = ["claude-haiku-5.5", "gpt-6-luna", "deepseek-v4.1-flash-1017", "qwen4-35b-a3b",
          "gemini-3.5-flash-lite", "gpt-6.2-sol"]
# One name per model, used in every table, figure and sentence of the paper.
MODEL_NAMES = {"claude-haiku-5.5": "Claude Haiku 5.5", "gpt-6-luna": "GPT-6 Luna",
               "deepseek-v4.1-flash-1017": "DeepSeek V4.1 Flash",
               "qwen4-35b-a3b": "Qwen4 35B-A3B",
               "gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite$^\\dagger$",
               "gpt-6.2-sol": "GPT-6.2 Sol$^\\dagger$"}
S_LABELS = ["C", "S", "B", "M", "D"]
MAIN_LABELS = ["C", "S", "BM", "D"]  # B and M merged (items 29 and 31, rule b)
R_LABELS = ["Correct", "Stale", "Confabulated", "Abstain", "Hedged-wrong"]
SHORT_H = {"H1": "Revised facts $<$ repeated controls",
           "H2": "Retraction, exception, narrowing $<$ update",
           "H3": "Late $>$ early last mention",
           "H4": "Decline over rounds 1 to 3",
           "H5": "Reader gives a value for dropped facts",
           "H6": "Ledger $>$ length-matched control",
           "H7": "Cross-boundary $<$ within-history revision"}
# Whether the effect is specific to revised facts: our reading of the exploratory comparisons
# with unchanged control facts (extra.json: rounds, ledger, h7; review2.json: position_controls).
SPECIFIC = {"H1": "yes", "H2": "yes", "H3": "no", "H4": "mostly no", "H5": "--",
            "H6": "in part", "H7": "in part"}
LABEL_KEY = ("C current, S stale, B+M both-unmarked or blended (reported together, "
             "Section~\\ref{sec:scoring}), D dropped")


def merged(v: dict) -> dict:
    """Shares with B and M merged into BM (same denominator, so the shares add)."""
    return {**v, "BM": v["B"] + v["M"]}


def p1(x) -> str:
    return "--" if x is None else f"{100 * x:.1f}"


def pp(x) -> str:
    if x is None:
        return "--"
    v = 100 * x
    return f"${'+' if v > 0 else '-' if v < 0 else ''}{abs(v):.1f}$"


def ci(v: dict, key: str = "diff") -> str:
    return f"{pp(v[key])} [{pp(v['low'])}, {pp(v['high'])}]"


def odds(x: float) -> str:
    return f"{x:.2f}" if x >= 0.1 else f"{x:.3f}"


def pval(p: float) -> str:
    if p < 0.001:
        return "$<$.001"
    return f"{p:.3f}".lstrip("0")


def hypotheses(res) -> str:
    rows = []
    for c in res["confirmatory"]:
        h, e, p = c["hypothesis"], c["effect"], c["primary"]
        if h == "H4":
            rates = f"{p1(e['trend']['rates'][0])}$\\to${p1(e['trend']['rates'][2])}"
            t = e["trend"]
            diff = f"{pp(t['slope'])}/round [{pp(t['low'])}, {pp(t['high'])}]"
        elif h == "H5":
            rates = f"{p1(e['rate_a'])} vs 50"
            diff = ci(e)
        else:
            rates = f"{p1(e['rate_a'])} vs {p1(e['rate_b'])}"
            diff = ci(e)
        if p:
            orr = f"{odds(p['odds_ratio'])} [{odds(p['or_low'])}, {odds(p['or_high'])}]"
            if h == "H5":  # an intercept-only model: odds of a concrete answer, not a ratio
                orr = "odds " + orr
            verdict = "\\yes" if c["supported"] else ("\\no\\,(opp.)" if not c["direction_ok"]
                                                       and c["p_holm"] < 0.05 else "\\no")
            ph = pval(c["p_holm"])
        else:
            orr, verdict, ph = "--", "--", "--"
        rows.append(f"{h} & {SHORT_H[h]} & {rates} & {diff} & {orr} & {ph} & {verdict} & "
                    f"{SPECIFIC[h]} \\\\")
    return "\n".join([
        "\\begin{table*}[t]", "\\centering", "\\small", "\\setlength{\\tabcolsep}{3pt}",
        "\\resizebox{\\textwidth}{!}{%",
        "\\begin{tabular}{@{}l l r r r r c c@{}}", "\\toprule",
        " & Prediction & Rates (\\%) & Difference, pp [95\\% CI] & Odds ratio [95\\% CI] & "
        "$p_{\\text{Holm}}$ & Supported & \\shortstack{Specific to\\\\revised facts?} \\\\",
        "\\midrule", *rows, "\\bottomrule",
        "\\end{tabular}}",
        "\\caption{The seven confirmatory tests, on the first run of every compaction sequence "
        "(six main prompts, all models, 96 test sessions). \\emph{Rates}: current rates of the "
        "two groups (H4: round 1 to round 3; H5: the share of concrete answers against the "
        "predicted 50\\%). \\emph{Difference}: percentage points, computed from unrounded "
        "rates, with a 95\\% cluster-bootstrap interval over sessions (2{,}000 resamples); for "
        "H4 the linear change per round. \\emph{Odds ratio}: from the pre-registered "
        "mixed-effects logistic regression, with a 95\\% Wald interval; for H4 per round. The "
        "fallback model with standard errors clustered by session gives wider intervals "
        "(Appendix Table~\\ref{tab:robustness}). H5 has no comparison group, so its cell gives "
        "the odds of a concrete answer for a typical session and fact template. $p$ values carry a "
        "Holm "
        "correction over the seven tests. (opp.): significant in the direction opposite to the "
        "prediction. \\emph{Last column}: our reading of the exploratory comparisons with "
        "unchanged control facts in Section~\\ref{sec:results}; it is not a pre-registered "
        "test.}",
        "\\label{tab:hypotheses}", "\\end{table*}", ""])


def types(res) -> str:
    by = res["prevalence"]["round1_by_type"]
    rows = []

    def row(name, v):
        m = merged(v)
        return (f"{name} & {v['n']:,} & " + " & ".join(p1(m[x]) for x in MAIN_LABELS) +
                f" & {p1(v['S'] + v['B'] + v['M'])} \\\\")

    for t in ["R0", "R0r", "R1", "R2", "R3", "R4", "R5", "R6"]:
        if t == "R1":
            rows.append("\\midrule")
        rows.append(row(TYPE_NAMES[t], by[t]))
    rows += ["\\midrule", row("All revised facts", res["prevalence"]["round1_by_group"]["revised"])]
    return "\n".join([
        "\\begin{table*}[t]", "\\centering", "\\small",
        "\\begin{tabular}{@{}l r r r r r r@{}}", "\\toprule",
        " & & & & Both-unmarked & & Outdated-value errors \\\\",
        "Type & $n$ & Current & Stale & or blended & Dropped & (the three error labels) \\\\",
        "\\midrule",
        *rows, "\\bottomrule", "\\end{tabular}",
        "\\caption{Labels of facts after one compaction (\\%), all models and the six main "
        "prompts. Both-unmarked and blended facts are reported together "
        "(Section~\\ref{sec:scoring}). The last column is the sum of the stale column and the "
        "both-unmarked or blended column. Figure~\\ref{fig:outcomes} shows the last two "
        "columns.}",
        "\\label{tab:types}", "\\end{table*}", ""])


def prompts(res, extra) -> str:
    by = res["prevalence"]["by_prompt"]
    words = extra["words"]["by_prompt"]
    mm = extra["model_matched"]
    rows = []

    def row(name, w, v, delta):
        return (f"{name} & {w} & {p1(v['C'])} & {delta} & {p1(v['S'] + v['B'] + v['M'])} & "
                f"{p1(v['S'])} & {p1(v['D'])} \\\\")

    for p in PROMPTS:
        delta = "--" if p in ("generic", "gemini_cli") else pp(mm[p]["diff"])
        rows.append(row(PROMPT_NAMES[p], f"{int(words[p]['median'] + 0.5):,}", by[p], delta))
        if p == "gemini_cli":  # nearly all of Claude Haiku's filtered summaries use this prompt
            rows.append(row("Gemini CLI$^{a}$", "--",
                            res["prevalence"]["by_prompt_nofilter"][p], pp(mm[p]["diff"])))
    return "\n".join([
        "\\begin{table}[t]", "\\centering", "\\footnotesize", "\\setlength{\\tabcolsep}{2.4pt}",
        "\\resizebox{\\columnwidth}{!}{%",
        "\\begin{tabular}{@{}l r r r r r r@{}}", "\\toprule",
        "Prompt & Words & Current & $\\Delta$ gen. & Errors & Stale & Dropped \\\\",
        "\\midrule", *rows,
        "\\bottomrule", "\\end{tabular}}",
        "\\caption{Revised facts by prompt, all models and rounds (\\%). Words: median length of "
        "the summaries. Current: current rate. $\\Delta$ gen.: difference in current rate from "
        "the generic prompt on the facts labeled under both prompts, that is, on the same "
        "models, sessions and rounds; it can differ from the difference of the Current column, "
        "which pools all labels. Errors: outdated-value errors (stale, both-unmarked or "
        "blended). Stale: stale facts alone. Dropped: the summary does not mention the fact. "
        f"Each row has {by['generic']['n']:,} labels (Codex CLI "
        f"{by['codex_cli']['n']:,}, as GPT-6.2 Sol also runs it). "
        "$^{a}$The Gemini CLI prompt without the filter-stopped summaries "
        f"({res['prevalence']['by_prompt_nofilter']['gemini_cli']['n']:,} labels; "
        "Section~\\ref{sec:model-prompt}).}",
        "\\label{tab:prompts-labels}",
        "\\end{table}", ""])


def reader(res, extra) -> str:
    by = extra["reader_split"]
    names = {"C": "Current", "S": "Stale", "BM": "Both-unmarked or blended", "D": "Dropped"}
    nb, nm = by["B"]["n"], by["M"]["n"]
    by = {**by, "BM": {"n": nb + nm, "shares": {
        c: (nb * by["B"]["shares"].get(c, 0.0) + nm * by["M"]["shares"].get(c, 0.0)) / (nb + nm)
        for c in set(by["B"]["shares"]) | set(by["M"]["shares"])}}}
    cols = ["Correct", "Stale: old value", "Stale: both, no choice", "Confabulated", "Abstain",
            "Hedged-wrong"]
    rows = [f"{names[k]} & {by[k]['n']:,} & " +
            " & ".join(p1(by[k]["shares"].get(c, 0.0)) for c in cols) + " \\\\"
            for k in MAIN_LABELS]
    return "\n".join([
        "\\begin{table*}[t]", "\\centering", "\\small",
        "\\begin{tabular}{@{}l r r r r r r r@{}}", "\\toprule",
        " & & & \\multicolumn{2}{c}{Stale answer} & & & \\\\", "\\cmidrule(lr){4-5}",
        "Fact in the summary & $n$ & Correct & old value & both, no choice & "
        "Confabulated & Abstain & Hedged-wrong \\\\", "\\midrule",
        *rows, "\\bottomrule", "\\end{tabular}",
        "\\caption{The fixed reader's answers (\\%) by the label of the fact in the summary it "
        "read (all facts, rounds and main prompts). A Stale answer gives the outdated value, or "
        "names the outdated and the current value without choosing. Stale, Confabulated and "
        "Hedged-wrong answers together are the wrong answers of Figure~\\ref{fig:reader}, "
        "which shows the same data.}", "\\label{tab:reader}", "\\end{table*}", ""])


def subsets(res, extra, rev2) -> str:
    """Round-1 outcomes of revised facts on subsets of the data (exploratory, item 34)."""
    h, rg, gaps = rev2["headline"], rev2["ranges"], extra["gaps"]

    def cells(v, gap):
        e = v["SBM"]
        return (f"{v['C']['n']:,} & {p1(v['C']['rate'])} & {p1(e['rate'])} "
                f"[{p1(e['low'])}, {p1(e['high'])}] & {p1(v['D']['rate'])} & {gap} \\\\")

    rows = []
    for key, name in (("all_six_prompts", "All six main prompts (headline)"),
                      ("without_own_prompts", "Without the two prompts we wrote$^{a}$"),
                      ("without_filter_stopped", "Without filter-stopped summaries"),
                      ("without_both", "Without both")):
        rows.append(f"{name} & " + cells(h[key]["labels"]["revised"], ci(h[key]["diff_vs_R0r"]["C"])))
    rows.append("\\midrule")
    for s in ("explicit", "implicit"):
        rows.append(f"{s.capitalize()} wording & " + cells(rg["by_style"][s], "--"))
    rows.append("\\midrule")
    for m in MODELS:
        rows.append(f"{MODEL_NAMES[m]} & " + cells(rg["by_model"][m], ci(gaps["by_model"][m])))
    rows.append("\\midrule")
    for p in PROMPTS:
        rows.append(f"{PROMPT_NAMES[p]} prompt & " + cells(rg["by_prompt"][p],
                                                          ci(gaps["by_prompt"][p])))
    return "\n".join([
        "\\begin{table*}[t]", "\\centering", "\\small", "\\setlength{\\tabcolsep}{5pt}",
        "\\begin{tabular}{@{}l r r r r r@{}}", "\\toprule",
        " & & & Outdated-value & & Gap to repeated \\\\",
        "Revised facts after one compaction & $n$ & Current & errors [95\\% CI] & "
        "Dropped & controls [95\\% CI] \\\\", "\\midrule", *rows,
        "\\bottomrule", "\\end{tabular}",
        "\\caption{The main result on subsets of the data (\\%, round~1; exploratory). The gap "
        "is the current rate of revised facts minus that of repeated controls on the same "
        "subset, in percentage points. Repeated controls are worded explicitly or implicitly "
        "too, but a control has no revision whose wording could differ, so no gap is given by "
        "wording. $^{a}$The ledger and the length-matched control. $^\\dagger$16-session "
        "subset; GPT-6.2 Sol with the Codex CLI prompt. Cluster-bootstrap intervals over "
        "sessions, not corrected for multiple comparisons.}",
        "\\label{tab:subsets}", "\\end{table*}", ""])


def position(rev2) -> str:
    """Late vs. early last mention for revised facts and both controls (exploratory, item 34)."""
    p = rev2["position_controls"]
    rows = []
    for g, name in (("revised", "Revised facts"), ("R0r", "Repeated controls"),
                    ("R0", "Single-mention controls")):
        c, d = p[g], p["D"][g]
        rows.append(f"{name} & {p1(c['rate_a'])} & {p1(c['rate_b'])} & {ci(c)} & {ci(d)} \\\\")
    e = p["SBM_revised"]
    return "\n".join([
        "\\begin{table*}[t]", "\\centering", "\\small",
        "\\begin{tabular}{@{}l r r r r@{}}", "\\toprule",
        " & \\multicolumn{3}{c}{Current rate (\\%)} & Dropped \\\\",
        "\\cmidrule(lr){2-4}\\cmidrule(lr){5-5}",
        "Facts & Late & Early & Late minus early [95\\% CI] & Late minus early [95\\% CI] \\\\",
        "\\midrule", *rows, "\\bottomrule", "\\end{tabular}",
        "\\caption{Position of the last mention before the first compaction (round~1, all "
        "models and main prompts; exploratory). The first row is the H3 comparison. Facts "
        "mentioned late are dropped less often, and this holds for unchanged facts even more "
        "than for revised ones. The share of outdated-value errors among revised facts does "
        f"not depend on position: {p1(e['rate_a'])}\\% late against {p1(e['rate_b'])}\\% early "
        f"(difference {ci(e)}).}}",
        "\\label{tab:position}", "\\end{table*}", ""])


def model_prompt(res, extra) -> str:
    by = extra["model_prompt"]
    rows = []
    for m in MODELS:
        cells = []
        for p in PROMPTS:
            v = by.get(f"{m}|{p}")
            cells.append(f"{p1(v['rate'])} {{\\scriptsize [{p1(v['low'])}, {p1(v['high'])}]}}"
                         if v else "--")
        rows.append(f"{MODEL_NAMES[m]} & " + " & ".join(cells) + " \\\\")
    head = " & ".join(PROMPT_NAMES[p] for p in PROMPTS)
    return "\n".join([
        "\\begin{table*}[t]", "\\centering", "\\small", "\\setlength{\\tabcolsep}{3pt}",
        "\\begin{tabular}{@{}l r r r r r r@{}}", "\\toprule", f"Model & {head} \\\\",
        "\\midrule", *rows, "\\bottomrule", "\\end{tabular}",
        "\\caption{Current rate of revised facts (\\%) by model and prompt, all rounds, with "
        "95\\% cluster-bootstrap intervals. $^\\dagger$16-session subset; in the main "
        "experiment GPT-6.2 Sol runs the Codex CLI prompt only (its exploratory run with the "
        "generic prompt is in Section~\\ref{sec:model-prompt}).}",
        "\\label{tab:model-prompt}", "\\end{table*}", ""])


def secondary(res) -> str:
    s = res["secondary"]
    items = [("Retraction vs.\\ update", s["type_vs_R1"]["R2"]),
             ("Exception vs.\\ update", s["type_vs_R1"]["R3"]),
             ("Scope narrowing vs.\\ update", s["type_vs_R1"]["R4"]),
             ("Single-mention vs.\\ repeated control", s["R0_vs_R0r"]),
             ("Middle vs.\\ early position", s["middle_vs_early"]),
             ("Late vs.\\ middle position", s["late_vs_middle"]),
             ("Ledger vs.\\ generic prompt", s["ledger_vs_generic"]),
             ("H7, original statement kept in summary 1", s["H7_original_present"]),
             ("H6, control within $\\pm$10\\% of its target", s["H6_within_range"])]
    rows = [f"{k} & {p1(v['rate_a'])} vs {p1(v['rate_b'])} & {ci(v)} \\\\" for k, v in items]
    ka = s["kind_adjusted"]
    rows.append("\\midrule")
    for t, v in ka["by_type"].items():
        rows.append(f"{TYPE_NAMES[t]} minus repeated controls of its kind of fact & -- & "
                    f"{ci(v, 'value')} \\\\")
    rows.append(f"H2 on these kind-adjusted rates & -- & {ci(ka['H2_did'], 'value')} \\\\")
    return "\n".join([
        "\\begin{table*}[t]", "\\centering", "\\small",
        "\\begin{tabular}{@{}l r r@{}}", "\\toprule",
        "Comparison & Current rates (\\%) & Difference, pp [95\\% CI] \\\\", "\\midrule", *rows,
        "\\bottomrule", "\\end{tabular}",
        "\\caption{Pre-registered secondary analyses (not in the Holm family). Current rates "
        "are after one compaction, with three exceptions: the ledger row and the H6 row use "
        "all rounds, like H6, and the H7 row uses round~2, like H7. Kind of fact: value, rule "
        "or item (Section~\\ref{sec:slots}). Cluster-bootstrap intervals over sessions.}",
        "\\label{tab:secondary}", "\\end{table*}", ""])


def robustness(res) -> str:
    def prim(t):
        return next((m for m in t.values() if m["primary"] == "TRUE"), None) if t else None

    def cell(m, with_ci=False):
        if not m:
            return "--"
        mid = f" [{odds(m['or_low'])}, {odds(m['or_high'])}]" if with_ci else ""
        return f"{odds(m['odds_ratio'])}{mid} ({pval(m['p'])})"

    rows = []
    for c in res["confirmatory"]:
        h = c["hypothesis"]
        rows.append(f"{h} & {cell(c['primary'], True)} & {cell(c.get('check'), True)} & "
                    f"{cell(prim(res['tests_core'].get(h)))} & "
                    f"{cell(prim(res['tests_nofilter'].get(h)))} \\\\")
    return "\n".join([
        "\\begin{table*}[t]", "\\centering", "\\small",
        "\\begin{tabular}{@{}l r r r r@{}}", "\\toprule",
        " & Primary model & Clustered standard errors & Core models & Not filter-stopped \\\\",
        "\\midrule", *rows, "\\bottomrule", "\\end{tabular}",
        "\\caption{Robustness of the confirmatory tests: odds ratio, 95\\% interval where shown, "
        "and unadjusted $p$ in parentheses. \\emph{Primary model}: the mixed-effects logistic "
        "regression (Wald interval). \\emph{Clustered standard errors}: the pre-registered "
        "fallback, a logistic regression with standard errors clustered by session; its "
        "intervals are the more conservative ones. \\emph{Core models}: the four models run on "
        "all 96 sessions. \\emph{Not filter-stopped}: without the summaries in which a content "
        "filter stopped a call. For H5 the cell gives odds, not an odds ratio; the two models "
        "differ because the fallback has no random effects.}",
        "\\label{tab:robustness}", "\\end{table*}", ""])


def transitions(res) -> str:
    t = res["secondary"]["transitions"]
    rows = []
    for a in S_LABELS:
        n = sum(t[a].values())
        rows.append(f"{a} & {n:,} & " + " & ".join(p1(t[a].get(b, 0) / n) for b in S_LABELS) +
                    " \\\\")
    return "\n".join([
        "\\begin{table}[t]", "\\centering", "\\small", "\\setlength{\\tabcolsep}{3.5pt}",
        "\\begin{tabular}{@{}l r r r r r r@{}}", "\\toprule",
        "From & $n$ & to C & S & B & M & D \\\\", "\\midrule", *rows, "\\bottomrule",
        "\\end{tabular}",
        "\\caption{Label of a fact in one summary (rows) and in the next summary of the same "
        "session (columns, \\%), all facts and consecutive rounds, main prompts. C current, "
        "S stale, B both-unmarked, M blended, D dropped. The line between B and M is the least "
        "reliable of the judge's labels (Appendix~\\ref{app:judge}). Exploratory.}",
        "\\label{tab:transitions}", "\\end{table}", ""])


def by_type(extra) -> str:
    ei = extra["explicit_implicit"]["by_type"]
    h7 = extra["h7"]["by_type"]
    rows = []
    for t in ["R1", "R2", "R3", "R4", "R5", "R6"]:
        e = ei[t]
        cells = [p1(e["rate_a"]), p1(e["rate_b"]), ci(e)]
        h = h7.get(t)
        cells += [p1(h["rate_a"]), p1(h["rate_b"]), ci(h)] if h else ["--", "--", "--"]
        rows.append(f"{TYPE_NAMES[t]} & " + " & ".join(cells) + " \\\\")
    w = extra["h7"]["without_R3"]
    rows += ["\\midrule", "All except exceptions & & & & " f"{p1(w['rate_a'])} & {p1(w['rate_b'])} & "
             f"{ci(w)} \\\\"]
    return "\n".join([
        "\\begin{table*}[t]", "\\centering", "\\small",
        "\\begin{tabular}{@{}l r r r r r r@{}}", "\\toprule",
        " & \\multicolumn{3}{c}{Round 1: explicit vs.\\ implicit wording} & "
        "\\multicolumn{3}{c}{Round 2: cross-boundary vs.\\ within-history (H7)} \\\\",
        "\\cmidrule(lr){2-4}\\cmidrule(lr){5-7}",
        "Type & Explicit & Implicit & Difference [95\\% CI] & Cross & Within & "
        "Difference [95\\% CI] \\\\", "\\midrule", *rows, "\\bottomrule", "\\end{tabular}",
        "\\caption{Current rate (\\%) of revised facts by revision type: explicit against "
        "implicit wording after one compaction, and cross-boundary against within-history "
        "revisions at round 2 (round-2 chains use the first four types only). "
        "Cluster-bootstrap intervals. Exploratory.}",
        "\\label{tab:by-type}", "\\end{table*}", ""])


def main_model(out_dir) -> str | None:
    import csv
    path = out_dir / "main_model.csv"
    if not path.exists():
        return None
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    names = {"typeR2": "Retraction (vs.\\ update)", "typeR3": "Exception",
             "typeR4": "Scope narrowing",
             "typeR5": "Reversion", "typeR6": "Multi-step update",
             "positionmiddle": "Middle (vs.\\ early)", "positionlate": "Late",
             "positionwithin": "Round-2 chain, within-history",
             "positioncross": "Round-2 chain, cross-boundary",
             "length50K": "50K tokens (vs.\\ 20K)", "length80K": "80K tokens",
             "round_f2": "Round 2 (vs.\\ 1)", "round_f3": "Round 3",
             "promptanthropic_api": "Anthropic API (vs.\\ generic)", "promptcodex_cli": "Codex CLI",
             "promptgemini_cli": "Gemini CLI", "promptledger": "Ledger",
             "promptlength_control": "Length-matched"}
    body = []
    by_term = {r["term"]: r for r in rows}
    for t in names:  # in the order above, so each reference level comes first
        r = by_term.get(t)
        if r:
            body.append(f"{names[t]} & {odds(float(r['odds_ratio']))} [{odds(float(r['or_low']))}, "
                        f"{odds(float(r['or_high']))}] & {pval(float(r['p']))} \\\\")
    conv = "converged" if rows and rows[0]["converged"] == "TRUE" else "did not converge"
    n_fmt = f"{int(rows[0]['n']):,}".replace(",", "{,}")
    return "\n".join([
        "\\begin{table}[t]", "\\centering", "\\footnotesize", "\\setlength{\\tabcolsep}{2pt}",
        "\\begin{tabular}{@{}l r r@{}}", "\\toprule", "Term & Odds ratio [95\\% CI] & $p$ \\\\",
        "\\midrule", *body, "\\bottomrule", "\\end{tabular}",
        f"\\caption{{The pre-registered main model (RQ2) of whether a fact is labeled current, "
        f"fitted on every revised fact of the confirmatory data, all rounds ($n={n_fmt}$" +
        f"; {conv}). Mixed-effects logistic regression with random intercepts for session and "
        "fact template; Wald 95\\% intervals. Position is early, middle or late for round-1 "
        "chains and within-history or cross-boundary for round-2 chains. Model and domain terms "
        "are in the model but not shown. These terms are not part of the Holm family.}",
        "\\label{tab:main-model}", "\\end{table}", ""])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="experiment")
    args = ap.parse_args()
    d = RUNS / args.out / "analysis"
    res = json.loads((d / "results.json").read_text(encoding="utf-8"))
    extra = json.loads((d / "extra.json").read_text(encoding="utf-8"))
    rev2 = json.loads((d / "review2.json").read_text(encoding="utf-8"))
    dest = ROOT / "paper" / "tables"
    dest.mkdir(exist_ok=True)

    def write(name, text):
        (dest / f"{name}.tex").write_text(text, encoding="utf-8", newline="\n")

    for name, fn in (("hypotheses", hypotheses), ("types", types),
                     ("secondary", secondary), ("robustness", robustness),
                     ("transitions", transitions)):
        write(name, fn(res))
    for name, fn in (("prompts", prompts), ("reader", reader), ("model_prompt", model_prompt)):
        write(name, fn(res, extra))
    write("by_type", by_type(extra))
    write("subsets", subsets(res, extra, rev2))
    write("position", position(rev2))
    mm = main_model(RUNS / args.out / "analysis")
    if mm:
        write("main_model", mm)
    print("Wrote paper/tables/{hypotheses,types,prompts,reader,model_prompt,secondary,"
          "robustness,transitions,by_type,subsets,position,main_model}.tex")


if __name__ == "__main__":
    main()

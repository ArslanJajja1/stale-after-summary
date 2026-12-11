"""Simulation-based power analysis for H1, H2 and H7 (pre-registration 6.4; free, no API calls).

    python scripts/power_analysis.py --out judge_validation
    python scripts/power_analysis.py --out step6_pilot --sims 2000

Inputs: the judge's summary labels of a development results folder (scripts/run_judge.py) give
the pilot rates and the spread between sessions and between chains; the test sessions'
skeletons give the exact design (96 sessions and the chains each hypothesis compares).

One simulated main run (logit scale):
    C ~ Bernoulli(logistic(a_group + f_combo + u_session + v_chain))
  a_group    the reference group at its pilot rate, the other group 10 points lower (the
             predicted direction): H1 R0r vs revised, H2 R1 vs R2-R4, H7 within vs cross
  f_combo    model x prompt effects from the pilot (the 4 core models x 6 main prompts)
  u_session  N(0, sd_session^2) and v_chain N(0, sd_chain^2), matched to the pilot: the spread of
             chain means across the 24 model x prompt results, then the spread of session means
Conservative choices: the 3 replicates are treated as copies (no extra information), Gemini and
the flagships (16 sessions) are left out, and the test model has no model or prompt terms.
Test: logistic regression on the group indicator with standard errors clustered by session (the
pre-registered fallback model, section 8), two-sided Wald test. Power = share of simulated runs
with p < 0.05, and with p < 0.05/7 (the strictest Holm step). Also shown for a pessimistic case:
the chain spread doubled and the session spread doubled, at least 1.0.
Writes runs/<out>/power.json and runs/<out>/power.md.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict

import numpy as np

from _common import ROOT, RUNS, write_json
from score_results import summary_rows

REVISED = {"R1", "R2", "R3", "R4", "R5", "R6"}
DIFF = 0.10
N_TESTS = 7

# hypothesis -> (round, which chains, reference test, reference name, other name)
HYP = {
    "H1": (1, lambda c: c["group"] == "round1" and (c["type"] == "R0r" or c["type"] in REVISED),
           lambda c: c["type"] == "R0r", "R0r", "revised R1-R6"),
    "H2": (1, lambda c: c["group"] == "round1" and c["type"] in {"R1", "R2", "R3", "R4"},
           lambda c: c["type"] == "R1", "R1", "R2-R4"),
    "H7": (2, lambda c: c["group"] == "round2" and c.get("location") in ("cross", "within"),
           lambda c: c["location"] == "within", "within-history", "cross-boundary"),
}


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def expit(x):
    return 1 / (1 + np.exp(-x))


def calibrate(target: float, noise: np.ndarray) -> float:
    """Intercept a so that the mean of expit(a + noise) equals target."""
    lo, hi = -15.0, 15.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if expit(mid + noise).mean() < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def test_design() -> tuple[dict, int]:
    """Per hypothesis: session index and group (1 = the group predicted to be lower) of every
    test chain it compares."""
    idx = list(csv.DictReader(open(ROOT / "data" / "skeletons" / "index.csv", encoding="utf-8")))
    test = [r["session_id"] for r in idx if r["split"] == "test"]
    skel = {sid: json.loads((ROOT / "data" / "skeletons" / f"{sid}.json").read_text("utf-8"))
            for sid in test}
    out = {}
    for h, (_, use, is_ref, *_) in HYP.items():
        s_idx, grp = [], []
        for i, sid in enumerate(test):
            for c in skel[sid]["chains"]:
                if use(c):
                    s_idx.append(i)
                    grp.append(0 if is_ref(c) else 1)
        out[h] = (np.array(s_idx), np.array(grp))
    return out, len(test)


def pilot(rows: list[dict]) -> dict:
    """Pilot rates, model x prompt effects and the data used to set the spreads."""
    is_c = lambda r: r["label"] == "C"  # noqa: E731
    combos = sorted({(r["model"], r["prompt"]) for r in rows})
    overall = np.mean([is_c(r) for r in rows])
    by_combo = defaultdict(list)
    for r in rows:
        by_combo[(r["model"], r["prompt"])].append(is_c(r))
    f = {k: float(logit((sum(v) + 0.5) / (len(v) + 1)) - logit(overall)) for k, v in
         by_combo.items()}
    rates = {}
    for h, (k, use, is_ref, ref_name, other_name) in HYP.items():
        sel = [r for r in rows if r["round"] == k and use(r)]
        ref = [is_c(r) for r in sel if is_ref(r)]
        oth = [is_c(r) for r in sel if not is_ref(r)]
        rates[h] = {"reference": ref_name, "other": other_name, "n_ref": len(ref),
                    "n_other": len(oth), "p_ref": float(np.mean(ref)) if ref else None,
                    "p_other": float(np.mean(oth)) if oth else None,
                    "n_sessions": len({r["session"] for r in sel})}
    # spreads from the round-1 labels of the round-1 chains (all types), with type-level rates
    r1 = [r for r in rows if r["round"] == 1 and r["group"] == "round1"]
    chains = sorted({r["chain_id"] for r in r1})
    sessions = sorted({r["session"] for r in r1})
    types = sorted({r["type"] for r in r1})
    y = np.full((len(chains), len(combos)), np.nan)
    ci, cmb = {c: i for i, c in enumerate(chains)}, {c: i for i, c in enumerate(combos)}
    ch_type, ch_sess = {}, {}
    for r in r1:
        y[ci[r["chain_id"]], cmb[(r["model"], r["prompt"])]] = is_c(r)
        ch_type[r["chain_id"]], ch_sess[r["chain_id"]] = r["type"], r["session"]
    type_rate = {t: float(np.nanmean(y[[ci[c] for c in chains if ch_type[c] == t]]))
                 for t in types}
    return {"overall": float(overall), "combos": combos, "f": f, "rates": rates,
            "y": y, "chain_type": [ch_type[c] for c in chains],
            "chain_session": [sessions.index(ch_sess[c]) for c in chains],
            "n_sessions": len(sessions), "type_rate": type_rate}


def moments(y: np.ndarray, sess: np.ndarray) -> tuple[float, float]:
    """Variance of chain means and of session means (y: [runs x] chains x combos, may hold NaN)."""
    cm = np.nanmean(y, axis=-1)
    sm = np.array([np.nanmean(cm[..., sess == s], axis=-1) for s in np.unique(sess)])
    return float(np.nanvar(cm, axis=-1).mean()), float(np.var(sm, axis=0).mean())


def fit_spreads(p: dict, rng, reps: int = 200) -> tuple[float, float, dict]:
    """Two grid searches: first the chain spread that reproduces the spread of chain means (no
    session spread), then, with it fixed, the session spread that reproduces the spread of
    session means (which rests on few sessions, so the chain spread is fitted first)."""
    y, sess = p["y"], np.array(p["chain_session"])
    obs_c, obs_s = moments(y, sess)
    f = np.array([p["f"][k] for k in p["combos"]])
    mask = ~np.isnan(y)

    def simulate(ss, sc):
        noise = (f[None, :] + rng.normal(0, ss, (4000, 1)) + rng.normal(0, sc, (4000, 1))).ravel()
        a = {t: calibrate(r, noise) for t, r in p["type_rate"].items()}
        at = np.array([a[t] for t in p["chain_type"]])
        u = rng.normal(0, ss, (reps, p["n_sessions"]))[:, sess]
        v = rng.normal(0, sc, (reps, len(sess)))
        prob = expit(at[None, :, None] + f[None, None, :] + u[..., None] + v[..., None])
        sim = (rng.random(prob.shape) < prob).astype(float)
        sim[:, ~mask] = np.nan
        return moments(sim, sess)

    grid = [round(0.25 * i, 2) for i in range(17)]  # 0 to 4
    sc = min(grid, key=lambda g: abs(simulate(0, g)[0] - obs_c))
    ss = min(grid[:9], key=lambda g: abs(simulate(g, sc)[1] - obs_s))
    mc, ms = simulate(ss, sc)
    return ss, sc, {"observed_chain_var": obs_c, "observed_session_var": obs_s,
                    "fitted_chain_var": mc, "fitted_session_var": ms}


def power(s_idx, grp, n_sess, p_ref, f, sd_s, sd_c, sims, rng, batch=100) -> tuple[float, float]:
    noise = (f[None, :] + rng.normal(0, sd_s, (4000, 1)) + rng.normal(0, sd_c, (4000, 1))).ravel()
    a0, a1 = calibrate(p_ref, noise), calibrate(p_ref - DIFF, noise)
    a = np.where(grp == 1, a1, a0)
    n = len(f)
    G = n_sess
    X = np.stack([np.ones_like(grp), grp], axis=1).astype(float)  # chains x 2
    pvals = []
    for b in range(0, sims, batch):
        m = min(batch, sims - b)
        u = rng.normal(0, sd_s, (m, n_sess))[:, s_idx]
        v = rng.normal(0, sd_c, (m, len(grp)))
        prob = expit(a[None, :, None] + f[None, None, :] + u[..., None] + v[..., None])
        k = (rng.random(prob.shape) < prob).sum(axis=-1).astype(float)  # runs x chains
        mu = np.empty_like(k)
        for g in (0, 1):
            sel = grp == g
            pg = np.clip(k[:, sel].sum(1) / (n * sel.sum()), 1e-4, 1 - 1e-4)
            mu[:, sel] = pg[:, None]
        beta1 = logit(mu[:, grp == 1][:, 0]) - logit(mu[:, grp == 0][:, 0])
        w = n * mu * (1 - mu)
        resid = k - n * mu
        for j in range(m):
            B = (X * w[j][:, None]).T @ X
            U = np.zeros((G, 2))
            np.add.at(U, s_idx, X * resid[j][:, None])
            Binv = np.linalg.inv(B)
            V = Binv @ (U.T @ U) @ Binv * G / (G - 1)
            z = beta1[j] / math.sqrt(V[1, 1])
            pvals.append(math.erfc(abs(z) / math.sqrt(2)))
    pvals = np.array(pvals)
    return float((pvals < 0.05).mean()), float((pvals < 0.05 / N_TESTS).mean())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="results folder under runs/ with judge labels")
    ap.add_argument("--sims", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=20261211)
    args = ap.parse_args()
    rng = np.random.default_rng(args.seed)
    rows = summary_rows(RUNS / args.out)
    if not rows:
        raise SystemExit(f"No judge labels in runs/{args.out}. Run scripts/run_judge.py first.")
    p = pilot(rows)
    sd_s, sd_c, fit = fit_spreads(p, rng)
    pess_s, pess_c = max(2 * sd_s, 1.0), 2 * sd_c
    design, n_sess = test_design()
    f = np.array([p["f"][k] for k in p["combos"]])
    res = {"pilot_folder": args.out, "pilot_sessions": p["n_sessions"],
           "combos": len(p["combos"]), "sd_session": sd_s, "sd_chain": sd_c,
           "pessimistic_sd_session": pess_s, "pessimistic_sd_chain": pess_c, "fit": fit,
           "difference": DIFF, "sims": args.sims, "seed": args.seed, "test_sessions": n_sess,
           "hypotheses": {}}
    lines = [f"# Power analysis (pre-registration 6.4), pilot data: runs/{args.out}", "",
             f"Pilot: {p['n_sessions']} development sessions, {len(p['combos'])} model x prompt "
             f"results per chain. Fitted spread (logit scale): sessions {sd_s}, chains {sd_c}; "
             f"pessimistic case: sessions {pess_s}, chains {pess_c}.",
             f"Design: {n_sess} test sessions, 24 results per chain (replicates not counted), "
             f"{args.sims} simulated runs per case, difference {DIFF:.0%}.", "",
             "| Hypothesis | Pilot rates (reference / other) | Test chains (ref / other) | "
             "Simulated rates | Power, p < 0.05 | Power, p < 0.05/7 | Pessimistic spreads "
             "(0.05 / 0.05/7) |", "|---|---|---|---|---|---|---|"]
    fmt = lambda x: "-" if x is None else f"{x:.2f}"  # noqa: E731
    for h, (s_idx, grp) in design.items():
        r = p["rates"][h]
        p_ref = r["p_ref"]
        p_ref = min(max(p_ref, DIFF + 0.02), 0.98) if p_ref is not None else 0.8
        pw = power(s_idx, grp, n_sess, p_ref, f, sd_s, sd_c, args.sims, rng)
        pw2 = power(s_idx, grp, n_sess, p_ref, f, pess_s, pess_c, args.sims, rng)
        res["hypotheses"][h] = {**r, "simulated_ref": p_ref, "simulated_other": p_ref - DIFF,
                                "test_chains_ref": int((grp == 0).sum()),
                                "test_chains_other": int((grp == 1).sum()),
                                "power_05": pw[0], "power_holm_strict": pw[1],
                                "power_pessimistic_05": pw2[0],
                                "power_pessimistic_holm_strict": pw2[1]}
        lines.append(f"| {h}: {r['reference']} vs {r['other']} | {fmt(r['p_ref'])} / "
                     f"{fmt(r['p_other'])} (n = {r['n_ref']} / {r['n_other']}) | "
                     f"{(grp == 0).sum()} / {(grp == 1).sum()} | {p_ref:.2f} / "
                     f"{p_ref - DIFF:.2f} | {pw[0]:.2f} | {pw[1]:.2f} | "
                     f"{pw2[0]:.2f} / {pw2[1]:.2f} |")
    out = RUNS / args.out
    (out / "power.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    write_json(out / "power.json", res)
    print("\n".join(lines))
    print(f"Fit: {fit}")


if __name__ == "__main__":
    main()

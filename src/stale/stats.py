"""Small statistics helpers for Step 8: cluster bootstrap over sessions and the Holm correction.

Pre-registration section 8: 95% intervals from a cluster bootstrap over sessions with 2,000
resamples; Holm correction across H1-H7 at alpha 0.05.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np

SEED = 20261210
N_BOOT = 2000


def _weights(n_sessions: int, n_boot: int, seed: int) -> np.ndarray:
    """How often each session is drawn in each resample (n_boot x n_sessions)."""
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_sessions, size=(n_boot, n_sessions))
    w = np.zeros((n_boot, n_sessions))
    for b in range(n_boot):
        w[b] = np.bincount(idx[b], minlength=n_sessions)
    return w


def _by_session(rows, value, group=None) -> tuple[list, dict]:
    """Per session: sum of value and count, for each group (None: one group)."""
    sums: dict = defaultdict(lambda: defaultdict(float))
    counts: dict = defaultdict(lambda: defaultdict(float))
    for r in rows:
        g = group(r) if group else 0
        if g is None:
            continue
        sums[g][r["session"]] += value(r)
        counts[g][r["session"]] += 1
    sessions = sorted({s for g in counts for s in counts[g]})
    return sessions, {g: (np.array([sums[g].get(s, 0.0) for s in sessions]),
                          np.array([counts[g].get(s, 0.0) for s in sessions]))
                      for g in counts}


def rate_ci(rows, value, n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    """Pooled share of value(r) == 1, with a cluster-bootstrap 95% interval."""
    rows = list(rows)
    if not rows:
        return {"n": 0, "rate": None, "low": None, "high": None, "sessions": 0}
    sessions, g = _by_session(rows, value)
    s, n = g[0]
    w = _weights(len(sessions), n_boot, seed)
    with np.errstate(invalid="ignore", divide="ignore"):
        boot = (w @ s) / (w @ n)
    lo, hi = np.nanpercentile(boot, [2.5, 97.5])
    return {"n": int(n.sum()), "rate": float(s.sum() / n.sum()), "low": float(lo),
            "high": float(hi), "sessions": len(sessions)}


def diff_ci(rows, value, group, a, b, n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    """Rate in group a minus rate in group b (percentage points as a fraction), with a
    cluster-bootstrap 95% interval. group(r) returns a, b or None (row left out)."""
    rows = list(rows)
    sessions, g = _by_session(rows, value, group)
    if a not in g or b not in g:
        return {"n_a": 0, "n_b": 0, "rate_a": None, "rate_b": None, "diff": None,
                "low": None, "high": None, "sessions": len(sessions)}
    (sa, na), (sb, nb) = g[a], g[b]
    w = _weights(len(sessions), n_boot, seed)
    with np.errstate(invalid="ignore", divide="ignore"):
        boot = (w @ sa) / (w @ na) - (w @ sb) / (w @ nb)
    lo, hi = np.nanpercentile(boot, [2.5, 97.5])
    ra, rb = sa.sum() / na.sum(), sb.sum() / nb.sum()
    return {"n_a": int(na.sum()), "n_b": int(nb.sum()), "rate_a": float(ra), "rate_b": float(rb),
            "diff": float(ra - rb), "low": float(lo), "high": float(hi),
            "sessions": len(sessions)}


def slope_ci(rows, value, x, n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    """Least-squares slope of the pooled rate on x (e.g. rate per round), cluster bootstrap."""
    rows = list(rows)
    xs = sorted({x(r) for r in rows})
    sessions, g = _by_session(rows, value, x)
    w = _weights(len(sessions), n_boot, seed)
    xv = np.array(xs, dtype=float)
    xc = xv - xv.mean()

    def slope(rates):
        return (rates * xc).sum(axis=-1) / (xc ** 2).sum()

    with np.errstate(invalid="ignore", divide="ignore"):
        boot_rates = np.stack([(w @ g[k][0]) / (w @ g[k][1]) for k in xs], axis=-1)
    point = np.array([g[k][0].sum() / g[k][1].sum() for k in xs])
    lo, hi = np.nanpercentile(slope(boot_rates), [2.5, 97.5])
    return {"x": xs, "rates": [float(v) for v in point], "slope": float(slope(point)),
            "low": float(lo), "high": float(hi), "sessions": len(sessions)}


def stat_ci(rows, value, group, stat, n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    """Any statistic of the per-group pooled rates, with a cluster-bootstrap 95% interval.
    stat(rates, counts) gets dicts group -> rate (and group -> n); with arrays in the resamples."""
    rows = list(rows)
    sessions, g = _by_session(rows, value, group)
    w = _weights(len(sessions), n_boot, seed)
    point = stat({k: s.sum() / n.sum() for k, (s, n) in g.items()},
                 {k: n.sum() for k, (s, n) in g.items()})
    with np.errstate(invalid="ignore", divide="ignore"):
        boot = stat({k: (w @ s) / (w @ n) for k, (s, n) in g.items()},
                    {k: w @ n for k, (s, n) in g.items()})
    lo, hi = np.nanpercentile(boot, [2.5, 97.5])
    return {"value": float(point), "low": float(lo), "high": float(hi),
            "sessions": len(sessions), "n": {k: int(n.sum()) for k, (s, n) in g.items()}}


def holm(pvalues: dict) -> dict:
    """Holm-adjusted p-values (step-down, monotone, capped at 1)."""
    items = sorted(pvalues.items(), key=lambda kv: kv[1])
    m = len(items)
    out, running = {}, 0.0
    for i, (k, p) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out

"""Agreement between two raters: Cohen's kappa, confusion matrices and a cluster bootstrap
(Step 5, judge validation; pre-registration 9.3)."""

from __future__ import annotations

import math
import random
from collections import Counter


def cohen_kappa(a: list[str], b: list[str]) -> float:
    """Cohen's kappa for two raters' nominal labels of the same items. NaN when it is undefined
    (no items, or both raters used one and the same label for every item)."""
    if len(a) != len(b):
        raise ValueError("both raters must label the same items")
    n = len(a)
    if n == 0:
        return math.nan
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    if pe >= 1.0:
        return math.nan
    return (po - pe) / (1 - pe)


def raw_agreement(a: list[str], b: list[str]) -> float:
    return sum(x == y for x, y in zip(a, b)) / len(a) if a else math.nan


def confusion(a: list[str], b: list[str], labels: tuple[str, ...]) -> dict[str, dict[str, int]]:
    """Rows: rater a's label; columns: rater b's label."""
    out = {x: {y: 0 for y in labels} for x in labels}
    for x, y in zip(a, b):
        out.setdefault(x, {y2: 0 for y2 in labels}).setdefault(y, 0)
        out[x][y] += 1
    return out


def bootstrap_ci(a: list[str], b: list[str], clusters: list[str], n_boot: int = 2000,
                 seed: int = 20261211, level: float = 0.95) -> tuple[float, float]:
    """Percentile CI for kappa, resampling whole clusters (e.g. all items of one summary)."""
    groups: dict[str, list[int]] = {}
    for i, c in enumerate(clusters):
        groups.setdefault(c, []).append(i)
    keys = sorted(groups)
    rng = random.Random(seed)
    vals = []
    for _ in range(n_boot):
        idx = [i for k in (rng.choice(keys) for _ in keys) for i in groups[k]]
        k = cohen_kappa([a[i] for i in idx], [b[i] for i in idx])
        if not math.isnan(k):
            vals.append(k)
    if not vals:
        return math.nan, math.nan
    vals.sort()
    lo = vals[int((1 - level) / 2 * (len(vals) - 1))]
    hi = vals[int((1 + level) / 2 * (len(vals) - 1))]
    return lo, hi

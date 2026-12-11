import math

from stale.agreement import bootstrap_ci, cohen_kappa, confusion, raw_agreement


def test_kappa_perfect_and_chance():
    a = ["C", "S", "C", "D"]
    assert cohen_kappa(a, a) == 1.0
    # textbook example: po = 0.7, pe = 0.5 -> kappa 0.4
    x = ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
    y = ["y"] * 20 + ["y"] * 5 + ["n"] * 10 + ["n"] * 15
    assert math.isclose(cohen_kappa(x, y), 0.4)


def test_kappa_undefined_when_one_label():
    assert math.isnan(cohen_kappa(["C", "C"], ["C", "C"]))
    assert math.isnan(cohen_kappa([], []))


def test_raw_agreement_and_confusion():
    a, b = ["C", "S", "C"], ["C", "C", "C"]
    assert math.isclose(raw_agreement(a, b), 2 / 3)
    m = confusion(a, b, ("C", "S"))
    assert m["C"]["C"] == 2 and m["S"]["C"] == 1 and m["C"]["S"] == 0


def test_bootstrap_ci_contains_estimate():
    a = ["C", "S", "C", "D", "C", "S", "B", "C"] * 5
    b = ["C", "S", "C", "D", "S", "S", "B", "C"] * 5
    clusters = [f"p{i // 4}" for i in range(len(a))]
    lo, hi = bootstrap_ci(a, b, clusters, n_boot=500)
    k = cohen_kappa(a, b)
    assert lo <= k <= hi

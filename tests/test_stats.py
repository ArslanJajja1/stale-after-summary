"""Step 8 statistics helpers: Holm correction and the cluster bootstrap."""
from stale.stats import diff_ci, holm, rate_ci, slope_ci, stat_ci


def test_holm_matches_hand_computation():
    adj = holm({"a": 0.01, "b": 0.04, "c": 0.03})
    # sorted: a 0.01*3, c 0.03*2, b 0.04*1 -> monotone: 0.03, 0.06, 0.06
    assert abs(adj["a"] - 0.03) < 1e-12
    assert abs(adj["c"] - 0.06) < 1e-12
    assert abs(adj["b"] - 0.06) < 1e-12
    assert holm({"x": 0.9, "y": 0.8}) == {"y": 1.0, "x": 1.0}


def _rows():
    rows = []
    for s in range(20):
        for i in range(10):
            rows.append({"session": f"s{s}", "g": "a", "y": 1.0 if i < 8 else 0.0})
            rows.append({"session": f"s{s}", "g": "b", "y": 1.0 if i < 5 else 0.0})
    return rows


def test_diff_ci_point_and_interval():
    out = diff_ci(_rows(), lambda r: r["y"], lambda r: r["g"], "a", "b", n_boot=200)
    assert abs(out["rate_a"] - 0.8) < 1e-12 and abs(out["rate_b"] - 0.5) < 1e-12
    assert abs(out["diff"] - 0.3) < 1e-12
    # every session has the same rates, so every resample gives the same difference
    assert abs(out["low"] - 0.3) < 1e-9 and abs(out["high"] - 0.3) < 1e-9
    assert out["sessions"] == 20


def test_rate_ci_varies_with_sessions():
    rows = [{"session": f"s{s}", "y": 1.0 if s < 10 else 0.0} for s in range(20) for _ in range(5)]
    out = rate_ci(rows, lambda r: r["y"], n_boot=500)
    assert abs(out["rate"] - 0.5) < 1e-12
    assert out["low"] < 0.5 < out["high"]


def test_slope_and_stat():
    rows = [{"session": f"s{s}", "k": k, "y": 1.0 if i < 10 - 2 * k else 0.0}
            for s in range(10) for k in (1, 2, 3) for i in range(10)]
    out = slope_ci(rows, lambda r: r["y"], lambda r: r["k"], n_boot=100)
    assert [round(x, 6) for x in out["rates"]] == [0.8, 0.6, 0.4]
    assert abs(out["slope"] + 0.2) < 1e-9
    did = stat_ci(rows, lambda r: r["y"], lambda r: r["k"],
                  lambda rt, n: rt[3] - rt[1], n_boot=100)
    assert abs(did["value"] + 0.4) < 1e-9

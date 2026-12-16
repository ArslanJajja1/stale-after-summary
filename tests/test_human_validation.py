import sys

from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))

from analyze_human_validation import finished_parts, reweight, wshare  # noqa: E402


def _item(i, stratum, model, prompt, pop, part=1, session="s000"):
    return {"id": i, "kind": "summary", "stratum": stratum, "model": model, "prompt": prompt,
            "cell_population": pop, "part": part, "session_id": session}


def test_reweight_adds_up_to_each_stratum_population():
    # stratum S has three cells (pop 10, 30, 60 = 100); cell c has no item in the sample
    items = [_item("a", "S", "m1", "p1", 10), _item("b", "S", "m1", "p1", 10),
             _item("c", "S", "m2", "p1", 30)]
    reweight(items, {"S": 100})
    w = {i["id"]: i["weight"] for i in items}
    assert abs(sum(w.values()) - 100) < 1e-9
    assert abs(w["a"] - w["b"]) < 1e-12  # same cell, same weight
    assert abs(w["c"] / w["a"] - 6) < 1e-9  # cell populations 30 vs 10/2


def test_finished_parts_and_weighted_share():
    key = {"a": {"part": 1}, "b": {"part": 1}, "c": {"part": 2}}
    assert finished_parts(key, {"a": {}, "b": {}}) == [1]
    assert finished_parts(key, {"a": {}, "c": {}}) == [2]
    items = [_item("a", "S", "m", "p", 1, session="s1") | {"weight": 3.0, "y": 1},
             _item("b", "S", "m", "p", 1, session="s2") | {"weight": 1.0, "y": 0}]
    r = wshare(items, lambda i: i["y"])
    assert abs(r["value"] - 0.75) < 1e-12 and r["n"] == 2
    assert abs(wshare(items, lambda i: i["y"], weighted=False)["value"] - 0.5) < 1e-12

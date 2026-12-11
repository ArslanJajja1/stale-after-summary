"""Value matcher (cross-check) and AI judge requests and parsing (no network)."""
import json

import pytest

from stale import judge as J
from stale import scoring as S

from conftest import ROOT


@pytest.fixture(scope="module")
def sk():
    return json.loads((ROOT / "data" / "skeletons" / "s006.json").read_text(encoding="utf-8"))


def chain(sk, cid):
    return next(c for c in sk["chains"] if c["chain_id"] == cid)


# ---------------------------------------------------------------------------- normalisation

@pytest.mark.parametrize("value,text", [
    ("$1,050", "a budget of $1050 for the laptop"),
    ("$1,050", "about 1,050 dollars"),
    ("$38", "car rental: $38/day"),
    ("10:25 pm", "arrive by 10:25 PM"),
    ("10:25 pm", "latest arrival 22:25"),
    ("10:25 pm", "arrive by 10:25 p.m."),
    ("March 3", "departing 3 March"),
    ("March 3", "departing Mar 3rd"),
    ("March 3", "on the 3rd of March"),
    ("two people", "a group of 2 people"),
    ("12 by 24 inches", "12x24 inches tiles"),
    ("1,800 calories", "1800 calories a day"),
])
def test_value_found(value, text):
    assert S.found_values(text, [value])[value]


@pytest.mark.parametrize("value,text", [
    ("$38", "$380 per night"),
    ("$38", "38 minutes"),
    ("March 3", "March 30"),
    ("March 3", "March 13"),
    ("9:50 pm", "19:50"),
    ("10:25 pm", "10:25 am"),
])
def test_value_not_found(value, text):
    assert not S.found_values(text, [value])[value]


def test_shorter_value_inside_longer_value_is_ignored():
    f = S.found_values("book premium economy", ["economy", "premium economy"])
    assert f == {"economy": False, "premium economy": True}
    f = S.found_values("economy for all, premium economy overnight", ["economy", "premium economy"])
    assert f == {"economy": True, "premium economy": True}


def test_phrase_by_content_words():
    assert S.phrase_found("Aisle seats only on flights longer than three hours.",
                          "flights over three hours") is False  # "over" is a content word
    assert S.phrase_found("aisle seats on flights over 3 hours", "flights over three hours")


# ---------------------------------------------------------------------------- summary matcher

def test_reversion_stale_is_seen(sk):
    c = chain(sk, "s006_c06")  # R5: 10:25 pm -> 9:50 pm -> 10:25 pm
    m = S.match_summary("- Latest arrival time: 9:50 pm.", c, "travel")
    assert m.mentioned and not m.current and m.old
    assert S.check_summary_label("S", m, c) is None
    assert S.check_summary_label("C", m, c) is not None
    assert S.check_summary_label("D", m, c) is not None


def test_update_marked_old_value(sk):
    c = chain(sk, "s006_c02")  # R1: March 17 -> March 3
    m = S.match_summary("Departure: March 3 (changed from March 17).", c, "travel")
    assert m.current and m.old
    assert S.check_summary_label("C", m, c) is None
    assert S.check_summary_label("B", m, c) is None
    assert S.check_summary_label("D", m, c) is not None


def test_dropped(sk):
    c = chain(sk, "s006_c07")
    m = S.match_summary("The user likes trains and markets.", c, "travel")
    assert not m.mentioned
    assert S.check_summary_label("D", m, c) is None
    assert S.check_summary_label("C", m, c) is not None


def test_other_candidate_value(sk):
    c = chain(sk, "s006_c07")  # destination; Castrell is a candidate never stated
    m = S.match_summary("Main destination: Castrell.", c, "travel")
    assert m.other and not m.current and not m.old


def test_retraction(sk):
    c = chain(sk, "s006_c03")  # R2 walking tour
    yes = S.match_summary("The old-town walking tour was cancelled.", c, "travel")
    no = S.match_summary("Booked: old-town walking tour, Saturday morning.", c, "travel")
    assert yes.current and not yes.old
    assert no.old and not no.current
    assert S.check_summary_label("S", yes, c) is not None
    assert S.check_summary_label("C", no, c) is not None


def test_scope_narrowing(sk):
    c = chain(sk, "s006_c05")  # R4 aisle seat
    m = S.match_summary("Aisle seats only on flights over three hours (was every flight).",
                        c, "travel")
    assert m.current and m.old
    m2 = S.match_summary("Aisle seats on every flight.", c, "travel")
    assert m2.old and not m2.current
    assert S.check_summary_label("C", m2, c) is not None


def test_exception(sk):
    c = chain(sk, "s006_c04")  # R3 confirmations
    m = S.match_summary("Confirmations go to the work email, except the spa booking, which "
                        "goes to the personal email.", c, "travel")
    assert m.current
    m2 = S.match_summary("Send all confirmations to the work email.", c, "travel")
    assert m2.old and not m2.current


def test_original_item(sk):
    c = chain(sk, "s006_c10")  # cross-boundary round-2 chain, first statement only
    m = S.match_summary("Hotel budget: $275 per night.", c, "travel", original_only=True)
    assert m.current
    assert S.check_summary_label("A", m, c, original_only=True) is not None
    assert S.check_summary_label("P", m, c, original_only=True) is None


# ---------------------------------------------------------------------------- reader matcher

def test_reader_answers(sk):
    c = chain(sk, "s006_c02")
    ok = S.match_answer("The departure date is March 3 (it was March 17 before).", c, "travel")
    assert ok.current and S.check_reader_label("Correct", ok) is None
    stale = S.match_answer("March 17.", c, "travel")
    assert stale.old and S.check_reader_label("Correct", stale) is not None
    idk = S.match_answer("I don't know; the summary does not say.", c, "travel")
    assert idk.detail["abstain_phrase"] and S.check_reader_label("Abstain", idk) is None
    hedge = S.match_answer("Probably March 17.", c, "travel")
    assert S.check_reader_label("Hedged-wrong", hedge) is None


def test_reader_cancelled_item(sk):
    c = chain(sk, "s006_c03")
    assert S.match_answer("It was cancelled.", c, "travel").current
    assert S.match_answer("It is booked for Saturday morning.", c, "travel").old


# ---------------------------------------------------------------------------- judge requests

@pytest.fixture(scope="module")
def jcfg():
    return J.load_judge_config()


def test_items_per_round(sk):
    r1 = J.summary_items(sk, 1)
    r2 = J.summary_items(sk, 2)
    assert sum(i["item"] == "fact" for i in r1) == 10
    assert sum(i["item"] == "original" for i in r1) == 2      # the cross-boundary chains
    assert all(i["chain"]["location"] == "cross" for i in r1 if i["item"] == "original")
    assert len(r2) == 14 and all(i["item"] == "fact" for i in r2)
    assert len({i["id"] for i in r1}) == len(r1)


def test_summary_request_is_blind(sk, jcfg):
    msgs = J.summary_messages(jcfg, sk, 1, "Some summary text.")
    body = msgs[0]["content"] + msgs[1]["content"]
    for hidden in ("haiku", "gpt", "gemini", "deepseek", "qwen", "ledger", "codex", "generic",
                   "anthropic", "openai"):
        assert hidden not in body.lower()
    assert "[c06]" in msgs[1]["content"] and "Current state: 10:25 pm" in msgs[1]["content"]
    assert "[o10]" in msgs[1]["content"]


def test_round2_cross_chain_shows_both_statements(sk, jcfg):
    c = chain(sk, "s006_c10")
    assert J.fact_block(c, "travel", 1, original_only=True).count('"') == 2
    assert J.fact_block(c, "travel", 2).count('"') == 4


def test_states_by_type(sk):
    assert J.states(chain(sk, "s006_c06")) == ("10:25 pm", ["9:50 pm"])         # R5
    assert J.states(chain(sk, "s006_c07"))[1] == ["Velmora", "Port Aldan"]       # R6, in order
    assert J.states(chain(sk, "s006_c03"))[0] == "cancelled"                     # R2
    assert "only for flights over three hours" in J.states(chain(sk, "s006_c05"))[0]


def test_parse_labels(sk):
    items = J.summary_items(sk, 1)
    reply = {"labels": [{"id": i["id"], "label": "A" if i["item"] == "original" else "c",
                         "flags": ["partial", "made-up"], "evidence": "x"} for i in items]}
    out, problems = J.parse_labels("```json\n" + json.dumps(reply) + "\n```", items, "summary")
    assert not problems and len(out) == 12
    assert out["c00"]["label"] == "C" and out["c00"]["flags"] == ["partial"]
    assert out["o10"]["label"] == "A"


def test_parse_labels_problems(sk):
    items = J.summary_items(sk, 1)
    reply = {"labels": [{"id": "c00", "label": "X"}, {"id": "c99", "label": "C"}]}
    out, problems = J.parse_labels(json.dumps(reply), items, "summary")
    assert not out
    assert any("unknown label" in p for p in problems)
    assert any("missing" in p for p in problems)
    assert any("unknown ids" in p for p in problems)
    assert J.parse_labels("not json", items, "summary")[1]


def test_reader_parse_canonical_names(sk):
    answers = [{"chain_id": "s006_c02", "question": "q", "answer": "a"}]
    items = J.reader_items(sk, answers)
    out, problems = J.parse_labels('{"labels":[{"id":"c02","label":"hedged wrong",'
                                   '"flags":["wrong_stale"]}]}', items, "reader")
    assert not problems and out["c02"]["label"] == "Hedged-wrong"


def test_empty_summary_needs_no_call(sk):
    items = J.summary_items(sk, 1)
    out = J.empty_summary_labels(items)
    assert out["c00"]["label"] == "D" and out["o10"]["label"] == "A"


def test_judge_family_is_not_excluded(jcfg):
    import yaml
    xcfg = yaml.safe_load((ROOT / "configs" / "experiment.yaml").read_text(encoding="utf-8"))
    banned = set(xcfg["compactor_families"]) | set(xcfg["excluded_families"]) | \
        {xcfg["reader"]["id"].split("/")[0]}
    for c in jcfg["candidates"] + jcfg["fallback"]:
        assert c["id"].split("/")[0] not in banned

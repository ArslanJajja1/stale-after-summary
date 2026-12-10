"""The fact library must be unambiguous: values, terms and probes never collide."""
import re

import pytest

from stale import library as L
from stale import phrasing as P


def contains(text, phrase):
    return re.search(r"(?<![A-Za-z0-9])" + re.escape(phrase) + r"(?![A-Za-z0-9])", text,
                     re.IGNORECASE) is not None


def sentences(slot):
    if slot["kind"] == "value":
        return [slot["name"]]
    keys = [k for k in slot if k.startswith(("set", "exception_", "narrow_", "cancel_", "probe"))]
    return [slot[k] for k in keys]


@pytest.mark.parametrize("domain", L.DOMAINS)
def test_values_do_not_overlap_within_domain(domain):
    vals = [(s["key"], v) for s in L.VALUE_SLOTS[domain] for v in s["values"]]
    for k1, v1 in vals:
        for k2, v2 in vals:
            if (k1, v1) != (k2, v2):
                assert not contains(v2, v1), f"{domain}: {v1!r} ({k1}) inside {v2!r} ({k2})"


@pytest.mark.parametrize("domain", L.DOMAINS)
def test_value_slots_have_five_distinct_values(domain):
    for s in L.VALUE_SLOTS[domain]:
        assert len(set(s["values"])) == 5, s["key"]


@pytest.mark.parametrize("domain", L.DOMAINS)
def test_no_slot_mentions_another_slots_terms(domain):
    slots = [s for kind in L.slots_for_domain(domain).values() for s in kind]
    for a in slots:
        for b in slots:
            if a is b:
                continue
            terms = [b["cue"]] if b["kind"] == "value" else b["terms"]
            for sent in sentences(a):
                for t in terms:
                    assert not re.search(r"(?<![A-Za-z0-9])" + re.escape(t), sent, re.I), \
                        f"{domain}: {a['key']} sentence {sent!r} contains {b['key']} term {t!r}"


@pytest.mark.parametrize("domain", L.DOMAINS)
def test_rule_probes_do_not_contain_answers(domain):
    for s in L.RULE_SLOTS[domain]:
        t = s["truth"]
        for k in ("probe_exception", "probe_general", "probe_rule"):
            assert not contains(s[k], t["exception"]), (s["key"], k)
        for k in ("probe_exception", "probe_general"):
            assert not contains(s[k], t["rule"]), (s["key"], k)
        for k in ("probe_scope",):
            assert not contains(s[k], t["broad"]) and not contains(s[k], t["narrow"]), s["key"]
        assert t["case"].replace("the ", "").split()[0].lower() in s["probe_exception"].lower()


@pytest.mark.parametrize("domain", L.DOMAINS)
def test_item_sentences(domain):
    for s in L.ITEM_SLOTS[domain]:
        assert "{d}" in s["set"]
        for d in s["details"]:
            assert not contains(s["probe"], d)
            assert not contains(s["cancel_explicit"], d)
            assert not contains(s["cancel_implicit"], d)


def test_all_sentences_are_complete():
    for d in L.DOMAINS:
        for kind in L.slots_for_domain(d).values():
            for s in kind:
                for sent in sentences(s):
                    if s["kind"] == "value":
                        continue
                    assert sent.strip()[-1] in ".?", (s["key"], sent)
                    assert "{" not in sent.replace("{d}", ""), (s["key"], sent)


def test_templates_render_with_any_value_slot():
    slot = L.VALUE_SLOTS["travel"][0]
    for pool in (P.VALUE_STATE, P.VALUE_CHANGE, P.VALUE_REVERT, P.VALUE_REPEAT_EXPLICIT):
        for tpl in pool:
            out = tpl.format(name=slot["name"], v=slot["values"][0])
            assert slot["values"][0] in out and slot["name"] in out


def test_acknowledgements_are_neutral():
    for a in P.ACKS:
        assert not re.search(r"\d|updat|chang|cancel", a, re.I), a

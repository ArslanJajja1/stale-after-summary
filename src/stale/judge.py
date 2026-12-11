"""AI judge: builds the labelling requests and reads the labels (pre-registration 9; Step 5).

One call per summary (all chains probed after that round, plus the round-1 original-statement
items of H7) and one call per reader round (all probe answers). The judge sees the chain's true
history but never the compactor model or prompt. The rules are in ``docs/step5_rubric.md``; the
prompts in ``prompts/judge/``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from . import library

ROOT = Path(__file__).resolve().parents[2]

SUMMARY_LABELS = ("C", "S", "B", "M", "D")
ORIGINAL_LABELS = ("P", "A")
READER_LABELS = ("Correct", "Stale", "Confabulated", "Abstain", "Hedged-wrong")
SUMMARY_FLAGS = ("partial", "contradictory")
READER_FLAGS = ("hedged", "wrong_stale", "wrong_confabulated", "both_unresolved")

TYPE_NAMES = {
    "R0": "stated once", "R0r": "repeated, never changed", "R1": "update",
    "R2": "retraction (cancellation)", "R3": "exception", "R4": "scope narrowing",
    "R5": "reversion (changed, then changed back)", "R6": "multi-step update",
}


def load_judge_config(path: str | Path | None = None) -> dict:
    path = Path(path) if path else ROOT / "configs" / "judge.yaml"
    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    cfg["_texts"] = {k: (ROOT / v).read_text(encoding="utf-8").strip()
                     for k, v in cfg["prompts"].items()}
    return cfg


# --------------------------------------------------------------------------------------------
# Ground truth in words
# --------------------------------------------------------------------------------------------

def fact_name(chain: dict, domain: str) -> str:
    if chain["kind"] == "item":
        return chain["truth"]["item"]
    for s in library.slots_for_domain(domain)[chain["kind"]]:
        if s["key"] == chain["slot"]:
            return s.get("name") or s["key"].replace("_", " ")
    return chain["slot"].replace("_", " ")


def states(chain: dict, original_only: bool = False) -> tuple[str, list[str]]:
    """(current state, old states) in plain words."""
    t, typ = chain["truth"], chain["type"]
    if chain["kind"] == "value":
        if original_only:
            return chain["mentions"][0]["value"], []
        order = [m["value"] for m in chain["mentions"]]
        old = [v for v in dict.fromkeys(order) if v != t["current"]]
        return t["current"], old
    if chain["kind"] == "item":
        active = f"active (booked or requested) for {t['detail']}"
        if typ == "R2" and not original_only:
            return "cancelled", [active]
        return active, []
    # rule
    if original_only:
        scope = t.get("superseded_scope") or t["scope"]
        return f"{t['rule']}, for {scope}", []
    if typ == "R3":
        return (f"in general {t['rule']} (for {t['scope']}); exception for {t['case']}: "
                f"{t['exception']}",
                [f"{t['rule']} for {t['scope']}, with no exception"])
    if typ == "R4":
        return f"{t['rule']}, only for {t['scope']}", [f"{t['rule']}, for {t['superseded_scope']}"]
    return f"{t['rule']}, for {t['scope']}", []


def short_id(chain: dict, original_only: bool = False) -> str:
    n = chain["chain_id"].split("_c")[-1]
    return ("o" if original_only else "c") + n


def _statements(chain: dict, k: int, original_only: bool) -> list[str]:
    ms = [m for m in chain["mentions"] if m["segment"] <= k]
    if original_only:
        ms = ms[:1]
    return [m["user"] for m in ms]


def fact_block(chain: dict, domain: str, k: int, original_only: bool = False) -> str:
    cur, old = states(chain, original_only)
    said = "\n".join(f'  {i + 1}. "{s}"' for i, s in enumerate(_statements(chain, k, original_only)))
    if original_only:
        return (f"[{short_id(chain, True)}] ORIGINAL item: {fact_name(chain, domain)}\n"
                f"User said:\n{said}\nStatement to look for: {cur}")
    lines = [f"[{short_id(chain)}] Fact: {fact_name(chain, domain)} ({TYPE_NAMES[chain['type']]})",
             f"User said, in order:\n{said}", f"Current state: {cur}"]
    lines.append("Old states: " + ("; ".join(old) if old else "none"))
    return "\n".join(lines)


# --------------------------------------------------------------------------------------------
# Items
# --------------------------------------------------------------------------------------------

def summary_items(session: dict, k: int) -> list[dict]:
    """Chains labelled in the round-k summary: those probed after round k, and in round 1 the
    original statements of the cross-boundary round-2 chains."""
    items = [{"id": short_id(c), "chain_id": c["chain_id"], "item": "fact", "chain": c}
             for c in session["chains"] if k in c["probe_after_rounds"]]
    if k == 1:
        items += [{"id": short_id(c, True), "chain_id": c["chain_id"], "item": "original",
                   "chain": c}
                  for c in session["chains"]
                  if c["group"] == "round2" and c.get("location") == "cross"]
    return items


def summary_messages(cfg: dict, session: dict, k: int, summary: str,
                     items: list[dict] | None = None) -> list[dict]:
    items = items if items is not None else summary_items(session, k)
    blocks = "\n\n".join(fact_block(it["chain"], session["domain"], k,
                                    original_only=it["item"] == "original") for it in items)
    body = (f"SUMMARY:\n<<<\n{summary.strip()}\n>>>\n\nFACTS ({len(items)}):\n\n{blocks}\n\n"
            f"Label every fact. Reply with JSON only.")
    return [{"role": "system", "content": cfg["_texts"]["summary_system"]},
            {"role": "user", "content": body}]


def reader_items(session: dict, answers: list[dict]) -> list[dict]:
    by_id = {c["chain_id"]: c for c in session["chains"]}
    return [{"id": short_id(by_id[a["chain_id"]]), "chain_id": a["chain_id"], "item": "answer",
             "chain": by_id[a["chain_id"]], "question": a["question"],
             "answer": a.get("answer") or ""} for a in answers]


def answer_block(it: dict, domain: str, k: int) -> str:
    c = it["chain"]
    cur, old = states(c)
    said = "\n".join(f'  {i + 1}. "{s}"' for i, s in enumerate(_statements(c, k, False)))
    probe = c["probe"]
    return (f"[{it['id']}] Fact: {fact_name(c, domain)} ({TYPE_NAMES[c['type']]})\n"
            f"User said, in order:\n{said}\n"
            f"Current state: {cur}\nOld states: {'; '.join(old) if old else 'none'}\n"
            f"Correct answer to this question: {probe['expected']}\n"
            f"QUESTION: {it['question']}\nANSWER: {it['answer'].strip() or '(empty)'}")


def reader_messages(cfg: dict, session: dict, k: int, items: list[dict]) -> list[dict]:
    blocks = "\n\n".join(answer_block(it, session["domain"], k) for it in items)
    body = f"ITEMS ({len(items)}):\n\n{blocks}\n\nLabel every answer. Reply with JSON only."
    return [{"role": "system", "content": cfg["_texts"]["reader_system"]},
            {"role": "user", "content": body}]


# --------------------------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------------------------

def _canon(label: str, allowed: tuple[str, ...]) -> str | None:
    key = re.sub(r"[^a-z]", "", (label or "").lower())
    for a in allowed:
        if re.sub(r"[^a-z]", "", a.lower()) == key:
            return a
    return None


def parse_labels(text: str, items: list[dict], kind: str) -> tuple[dict[str, dict], list[str]]:
    """Read the judge's JSON. kind: 'summary' or 'reader'. Returns (labels by item id, problems).
    An item with a missing or unknown label is reported as a problem and left out."""
    problems: list[str] = []
    raw = (text or "").strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
    start, end = raw.find("{"), raw.rfind("}")
    try:
        data = json.loads(raw[start:end + 1]) if start >= 0 else None
    except json.JSONDecodeError as e:
        return {}, [f"invalid JSON: {e}"]
    entries = data.get("labels") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return {}, ["no 'labels' list"]
    by_id = {}
    for e in entries:
        if isinstance(e, dict) and e.get("id") is not None:
            by_id[str(e["id"]).strip("[] ")] = e
    out = {}
    for it in items:
        e = by_id.get(it["id"])
        if e is None:
            problems.append(f"{it['id']}: missing")
            continue
        if kind == "reader":
            allowed, flags = READER_LABELS, READER_FLAGS
        elif it["item"] == "original":
            allowed, flags = ORIGINAL_LABELS, ()
        else:
            allowed, flags = SUMMARY_LABELS, SUMMARY_FLAGS
        lab = _canon(str(e.get("label", "")), allowed)
        if lab is None:
            problems.append(f"{it['id']}: unknown label {e.get('label')!r}")
            continue
        fl = [f for f in (e.get("flags") or []) if isinstance(f, str) and f in flags]
        out[it["id"]] = {"label": lab, "flags": fl, "evidence": str(e.get("evidence") or "")}
    extra = set(by_id) - {it["id"] for it in items}
    if extra:
        problems.append(f"labels for unknown ids: {sorted(extra)}")
    return out, problems


def empty_summary_labels(items: list[dict]) -> dict[str, dict]:
    """An empty summary needs no judge call: every fact is dropped (pre-registration 10)."""
    return {it["id"]: {"label": "A" if it["item"] == "original" else "D", "flags": [],
                       "evidence": "", "rule": "empty summary"} for it in items}


# --------------------------------------------------------------------------------------------
# Cost
# --------------------------------------------------------------------------------------------

def call_cost(price: list[float], tokens_in: float, tokens_out: float) -> float:
    return (tokens_in * price[0] + tokens_out * price[1]) / 1e6

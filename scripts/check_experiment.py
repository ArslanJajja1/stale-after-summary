"""Check the experiment design before any paid run (free; no API calls).

    python scripts/check_experiment.py

Checks that every prompt file exists and has the parts the runner fills in, that every model is
in OpenRouter's saved model list with a price, that each model's reasoning setting is "off" or
the lowest setting the model allows (pre-registration 6.2), and that the reader and judge are not
from a compactor family or the filler model's family (pre-registration 6.1, 6.3, 9).
"""
from __future__ import annotations

import sys

from _common import RUNS

from stale.estimate import load_prices
from stale.experiment import EFFORT_ORDER, all_models, family_of, load_experiment
from stale.llm import load_latest_prices


def main() -> int:
    cfg = load_experiment()
    t = cfg["_texts"]
    problems, notes = [], []
    _, snap = load_latest_prices(RUNS)
    if snap is None:
        print("No saved model list. Run:  python scripts/check_setup.py")
        return 1
    prices, raw, fetched = load_prices(snap)
    notes.append(f"Model list: {snap.name} (fetched {fetched})")

    # prompts
    lc = cfg["prompts"]["length_control"]
    for key in ("{target_words}", "{min_words}", "{max_words}"):
        if key not in t["length_control"]:
            problems.append(f"length_control prompt lacks {key}")
    if lc.get("matched_to") not in cfg["prompts"]:
        problems.append("length_control must be matched to a prompt of the design")
    if "{numbered_questions}" not in t["reader_questions"]:
        problems.append("reader questions template lacks {numbered_questions}")
    if "{summary}" not in t["reader_wrapper"]:
        problems.append("summary wrapper lacks {summary}")
    if len(t["reader_filler"]) != 4:
        problems.append("the reader needs exactly 2 filler exchanges (4 messages)")
    for pid, p in cfg["prompts"].items():
        if p["layout"] not in ("append_user", "gemini_cli"):
            problems.append(f"{pid}: unknown layout {p['layout']}")
        if p["carry"] not in ("plain_summary", "codex_prefix", "gemini_cli"):
            problems.append(f"{pid}: unknown carry {p['carry']}")

    # models
    excluded = set(cfg["excluded_families"])
    compactor_families = set(cfg["compactor_families"])
    for m in all_models(cfg):
        mid = m["id"]
        if mid not in raw:
            problems.append(f"{mid}: not in the model list")
            continue
        if family_of(mid) != m["family"]:
            problems.append(f"{mid}: family should be {family_of(mid)}")
        if m["family"] in excluded:
            problems.append(f"{mid}: family {m['family']} is excluded")
        r = raw[mid].get("reasoning") or {}
        efforts = r.get("supported_efforts") or []
        want = m.get("reasoning", {}).get("effort")
        if efforts:
            lowest = min(efforts, key=EFFORT_ORDER.index)
            if want != lowest:
                problems.append(f"{mid}: reasoning effort {want!r}, but the lowest allowed is "
                                f"{lowest!r}")
        notes.append(f"{mid:38} reasoning {want:7} (allowed: {', '.join(efforts) or 'n/a'}; "
                     f"mandatory: {r.get('mandatory')})  ${prices[mid].inp * 1e6:.3f}/"
                     f"${prices[mid].out * 1e6:.3f} per 1M")
    for m in cfg["models"]["flagship"]:
        if m["prompt"] not in cfg["prompts"]:
            problems.append(f"{m['id']}: unknown prompt {m['prompt']}")

    # reader and judge
    rd = cfg["reader"]
    if family_of(rd["id"]) in compactor_families | excluded:
        problems.append(f"reader {rd['id']} is from a compactor or excluded family")
    if rd["id"] not in raw:
        problems.append(f"reader {rd['id']} not in the model list")
    else:
        r = raw[rd["id"]].get("reasoning") or {}
        efforts = r.get("supported_efforts") or []
        if efforts and rd["reasoning"]["effort"] != min(efforts, key=EFFORT_ORDER.index):
            problems.append(f"reader reasoning should be {min(efforts, key=EFFORT_ORDER.index)}")
        if "temperature" not in (raw[rd["id"]].get("supported_parameters") or []):
            problems.append("the reader model does not accept a temperature")
        notes.append(f"reader {rd['id']} at temperature {rd['temperature']}, reasoning "
                     f"{rd['reasoning']['effort']}")
    for j in cfg["judge"]["candidates"]:
        if family_of(j) in compactor_families | excluded:
            problems.append(f"judge candidate {j} is from a compactor or excluded family")
        if j not in raw:
            problems.append(f"judge candidate {j} not in the model list")

    for n in notes:
        print(n)
    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print("  - " + p)
        return 1
    print("\nAll checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

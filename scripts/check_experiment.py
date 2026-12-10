"""Check the experiment design before any paid run (free; no API calls).

    python scripts/check_experiment.py
    python scripts/check_experiment.py --endpoints   # also checks providers and Flex tiers online

Checks that every prompt file exists and has the parts the runner fills in, that every model is
in OpenRouter's saved model list with a price, that each model's reasoning setting is "off" or
the lowest setting the model allows (pre-registration 6.2), and that the reader and judge are not
from a compactor family or the filler model's family (pre-registration 6.1, 6.3, 9).
"""
from __future__ import annotations

import sys

from _common import RUNS

from stale.estimate import load_prices
from stale.experiment import (EFFORT_ORDER, all_models, family_of, load_experiment,
                              version_problems)
from stale.llm import load_latest_prices


def _endpoint_rows(data: dict) -> list[dict]:
    d = data.get("data", data)
    return d.get("endpoints", []) if isinstance(d, dict) else []


def _tier(e: dict) -> str | None:
    t = e.get("service_tier")
    if t:
        return t
    text = f"{e.get('tag', '')} {e.get('name', '')}".lower()
    for word in ("flex", "priority", "fast", "ultrafast"):
        if f"/{word}" in text or f" {word}" in text:
            return word
    return None


def _per_m(x) -> str:
    try:
        return f"{float(x) * 1e6:.4g}"
    except (TypeError, ValueError):
        return "-"


def check_endpoints(cfg: dict) -> int:
    """Download each model's endpoint list (free) and check the configured provider and tier."""
    import datetime
    import json

    import httpx

    problems = 0
    saved = {}
    ids = [m["id"] for m in all_models(cfg)] + [cfg["reader"]["id"], cfg["reader"]["id"] + ":batch"]
    ids += [j + ":batch" for j in cfg["judge"]["candidates"]]
    for mid in ids:
        try:
            r = httpx.get(f"https://openrouter.ai/api/v1/models/{mid}/endpoints", timeout=30)
            data = r.json() if r.status_code == 200 else {}
        except Exception as exc:  # noqa: BLE001
            print(f"{mid}: could not download ({exc})")
            continue
        saved[mid] = data
        rows = _endpoint_rows(data)
        entry = next((m for m in all_models(cfg) if m["id"] == mid), None)
        rd = cfg["reader"]
        if entry:
            want_p, want_t = entry.get("provider"), entry.get("service_tier")
        elif mid == rd["id"]:
            want_p, want_t = rd.get("provider"), rd.get("service_tier")
        elif mid == rd["id"] + ":batch" and rd.get("mode") == "batch":
            want_p, want_t = rd.get("batch_provider"), None
        else:
            want_p, want_t = None, None
        match = []
        for e in rows:
            tag = (e.get("tag") or "").lower()
            name = (e.get("provider_name") or e.get("name") or "").lower()
            if want_p and not (tag.split("/")[0] == want_p or name.replace(" ", "-") == want_p):
                continue
            if (want_t or None) != (_tier(e) or None):
                continue
            match.append(e)
        if want_p and not match:
            problems += 1
            print(f"PROBLEM {mid}: no endpoint for provider {want_p!r} tier {want_t or 'standard'}."
                  " Available endpoints:")
        else:
            print(f"OK {mid}: {want_p or 'any provider'} ({want_t or 'standard'})")
        show = rows if (want_p and not match) or not want_p else match
        for e in show:
            pr = e.get("pricing") or {}
            print(f"    tag={e.get('tag')!s:32} provider={e.get('provider_name')!s:22} "
                  f"tier={_tier(e)!s:9} in={_per_m(pr.get('prompt'))} out="
                  f"{_per_m(pr.get('completion'))} cache={_per_m(pr.get('input_cache_read'))}"
                  f" ctx={e.get('context_length')}")
        if entry and entry.get("price") and match:
            pr = match[0].get("pricing") or {}
            got = [float(pr.get(k) or 0) * 1e6 for k in ("prompt", "completion", "input_cache_read")]
            if any(abs(a - b) > 1e-9 + 0.02 * b for a, b in zip(got[:2], entry["price"][:2])):
                print(f"    note: config price {entry['price']} differs from today's {got}")
    stamp = datetime.date.today().strftime("%Y%m%d")
    out = RUNS / f"endpoints_{stamp}.json"
    out.write_text(json.dumps(saved, indent=1), encoding="utf-8")
    print(f"Saved the endpoint lists to {out}")
    return problems


def main() -> int:
    if "--endpoints" in sys.argv:
        problems = check_endpoints(load_experiment())
        print(f"\n{problems} problem(s)." if problems else "\nAll providers and tiers found.")
        return 1 if problems else 0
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
    for c in version_problems(cfg, raw, [m["id"] for m in all_models(cfg)] + [cfg["reader"]["id"]]):
        problems.append("version changed: " + c)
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

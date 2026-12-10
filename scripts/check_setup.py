"""Free setup check for the researcher's machine. Spends nothing.

    python scripts/check_setup.py

It checks Python and the packages, that .env holds an OpenRouter key (the key itself is never
printed), the token counter, your OpenRouter credit, and downloads OpenRouter's model and price
list. The price list is saved in runs/ (models_snapshot_YYYYMMDD.json and models_YYYYMMDD.csv),
so every later run can record the exact prices it used.
"""
from __future__ import annotations

import csv
import sys
import time

from _common import ROOT, RUNS

OK, BAD, WARN = "[ok]  ", "[FAIL]", "[warn]"

# Model families we may use as filler, compactor, reader or judge. The script lists the newest
# models of each family with prices, so the choice is made from real, current data.
FAMILIES = {
    "GLM (z-ai)": ("z-ai/", "thudm/"),
    "Hunyuan (tencent)": ("tencent/",),
    "DeepSeek": ("deepseek/",),
    "Qwen": ("qwen/",),
    "Llama (meta)": ("meta-llama/",),
    "Mistral": ("mistralai/",),
    "Gemma / Gemini (google)": ("google/",),
    "GPT (openai)": ("openai/",),
    "Claude (anthropic)": ("anthropic/",),
    "Grok (x-ai)": ("x-ai/",),
    "Kimi (moonshotai)": ("moonshotai/",),
    "MiniMax": ("minimax/",),
}
PER_FAMILY = 8


def main() -> int:
    failures = 0
    print("Stale After Summary - free setup check (no money is spent)\n")

    v = sys.version_info
    if v >= (3, 10):
        print(f"{OK} Python {v.major}.{v.minor}.{v.micro}")
    else:
        print(f"{BAD} Python {v.major}.{v.minor} found; please use Python 3.10 or newer")
        failures += 1

    for mod, pip_name in [("openai", "openai"), ("httpx", "httpx"), ("dotenv", "python-dotenv"),
                          ("yaml", "pyyaml"), ("tiktoken", "tiktoken")]:
        try:
            m = __import__(mod)
            print(f"{OK} package {pip_name} {getattr(m, '__version__', '')}")
        except ImportError:
            print(f"{BAD} package {pip_name} missing: run  pip install -r requirements.txt")
            failures += 1

    from stale import tokens

    meth = tokens.method()
    if meth.startswith("tiktoken"):
        print(f"{OK} token counter {meth}")
    else:
        print(f"{WARN} token counter fell back to {meth}; tiktoken could not load its "
              "encoding (needs internet once). Lengths would be approximate.")

    env = ROOT / ".env"
    key = None
    if not env.exists():
        print(f"{BAD} .env not found. Copy .env.example to .env and put your OpenRouter key in it.")
        failures += 1
    else:
        try:
            from stale.llm import load_api_key

            key = load_api_key(env)
            shape = "looks like an OpenRouter key" if key.startswith("sk-or-") else \
                "does not start with sk-or- (please double-check it)"
            print(f"{OK} .env has OPENROUTER_API_KEY ({shape}; the key is not shown)")
        except RuntimeError as exc:
            print(f"{BAD} {exc}")
            failures += 1

    import httpx

    from stale.llm import BASE_URL, fetch_models, save_models_snapshot

    if key:
        try:
            r = httpx.get(f"{BASE_URL}/key", headers={"Authorization": f"Bearer {key}"},
                          timeout=30)
            if r.status_code == 200:
                d = r.json().get("data", {})
                lim, rem = d.get("limit"), d.get("limit_remaining")
                print(f"{OK} key accepted by OpenRouter. Usage so far: ${d.get('usage', 0):.4f}; "
                      f"key limit: {'none' if lim is None else f'${lim:.2f}'}"
                      f"{'' if not d.get('limit_reset') else ' per ' + str(d['limit_reset'])}; "
                      f"free tier: {d.get('is_free_tier')}")
                if lim is not None:
                    left = rem if rem is not None else lim - (d.get("usage") or 0)
                    tag = OK if left > 1 else WARN
                    print(f"{tag} this key can still spend about ${max(left, 0):.2f} before its "
                          "limit; paid runs stop when it is reached")
            else:
                print(f"{BAD} OpenRouter rejected the key (HTTP {r.status_code}).")
                failures += 1
            r = httpx.get(f"{BASE_URL}/credits", headers={"Authorization": f"Bearer {key}"},
                          timeout=30)
            if r.status_code == 200:
                d = r.json().get("data", {})
                total, used = d.get("total_credits", 0) or 0, d.get("total_usage", 0) or 0
                print(f"{OK} account credit: ${total:.2f} bought, ${used:.4f} used, "
                      f"${total - used:.2f} left")
        except httpx.HTTPError as exc:
            print(f"{BAD} could not reach OpenRouter: {type(exc).__name__}")
            failures += 1

    try:
        models = fetch_models()
        snap = save_models_snapshot(models, RUNS)
        print(f"{OK} downloaded {len(models)} models with prices -> runs/{snap.name}")
    except Exception as exc:  # noqa: BLE001
        print(f"{BAD} could not download the model list: {type(exc).__name__}")
        return failures + 1

    def price(m, k):
        try:
            return float((m.get("pricing") or {}).get(k, 0)) * 1e6
        except (TypeError, ValueError):
            return float("nan")

    csv_path = RUNS / f"models_{time.strftime('%Y%m%d')}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "name", "created_utc", "context_length", "usd_per_M_input",
                    "usd_per_M_output", "supported_parameters"])
        for m in sorted(models, key=lambda m: m["id"]):
            w.writerow([m["id"], m.get("name", ""), time.strftime(
                "%Y-%m-%d", time.gmtime(m.get("created", 0))), m.get("context_length"),
                        f"{price(m, 'prompt'):.4f}", f"{price(m, 'completion'):.4f}",
                        " ".join(m.get("supported_parameters") or [])])
    print(f"{OK} full list saved -> runs/{csv_path.name}\n")

    print("Newest models per family (USD per 1M tokens, input / output, context):")
    for fam, prefixes in FAMILIES.items():
        ms = [m for m in models if m["id"].startswith(prefixes) and not m["id"].endswith(":free")]
        ms.sort(key=lambda m: m.get("created", 0), reverse=True)
        if not ms:
            continue
        print(f"  {fam}")
        for m in ms[:PER_FAMILY]:
            json_ok = "json" if "response_format" in (m.get("supported_parameters") or []) else "    "
            print(f"    {m['id']:<48} {price(m, 'prompt'):>7.3f} / {price(m, 'completion'):>7.3f}"
                  f"   {m.get('context_length') or 0:>8}  {json_ok}")

    print()
    if failures:
        print(f"{failures} problem(s) found. Fix them and run this check again.")
    else:
        print("All checks passed. No money was spent.")
    return failures


if __name__ == "__main__":
    raise SystemExit(main())

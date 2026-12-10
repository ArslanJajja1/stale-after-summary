"""Small test of OpenRouter's Batch API: which request fields does a batch host accept?

PAID, but tiny (well under one cent). Sends one-question batches that differ in one field each,
waits for them (usually a few minutes), and prints what came back:

    python scripts/check_batch.py --max-usd 0.05
    python scripts/check_batch.py --provider sail-research --max-usd 0.05

Variants: minimal; + temperature 0; + JSON answers; + reasoning "low"; and the full reader
settings (all of these, max_tokens 8000). Each variant is sent once; running the script again
re-reads the saved results instead of sending again.
"""
from __future__ import annotations

import argparse
import json

from _common import RUNS, ROOT, confirm_spend

from stale.batch import BatchError, BatchRunner, job_tag
from stale.estimate import load_prices
from stale.experiment import load_experiment
from stale.llm import build_request, load_latest_prices, request_hash


def variants(model: str) -> list[tuple[str, dict]]:
    plain = [{"role": "user", "content": "Reply with the single word: ok"}]
    js = [{"role": "user", "content": 'Reply in JSON only, exactly: {"answer": "ok"}'}]
    return [
        ("minimal", build_request(model, plain, 400)),
        ("temperature_0", build_request(model, plain, 400, temperature=0)),
        ("json_answers", build_request(model, js, 400, json_mode=True)),
        ("reasoning_low", build_request(model, plain, 400,
                                        extra_body={"reasoning": {"effort": "low"}})),
        ("reader_settings", build_request(model, js, 8000, temperature=0, json_mode=True,
                                          extra_body={"reasoning": {"effort": "low"}})),
    ]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", help="default: the reader model")
    ap.add_argument("--provider", help="batch host (default: the reader's batch provider)")
    ap.add_argument("--max-usd", type=float)
    args = ap.parse_args()
    cfg = load_experiment()
    model = args.model or cfg["reader"]["id"]
    provider = args.provider or cfg["reader"].get("batch_provider")
    _, snap = load_latest_prices(RUNS)
    prices, _, _ = load_prices(snap)
    price = prices.get(model + ":batch")
    if price is None:
        raise SystemExit(f"{model} has no batch version on OpenRouter.")
    items = []
    for name, req in variants(model):
        salt = f"batchcheck|{name}|{provider}"
        items.append((name, {"hash": request_hash(req, salt), "salt": salt,
                             "purpose": f"batchcheck_{name}", "request": req}))
    print(f"Batch test: {model} on {provider or 'any host'}; {len(items)} one-question batches; "
          "cost well under $0.01.")
    if not confirm_spend(args.max_usd, 0.005):
        return
    br = BatchRunner(RUNS, env_path=ROOT / ".env", poll_seconds=30)
    sent = []
    for name, it in items:
        cache = RUNS / "cache" / it["hash"][:2] / f"{it['hash']}.json"
        if cache.exists():
            sent.append((name, it, None, None))
            continue
        tag = job_tag(it["purpose"], model, [it["hash"]])
        try:
            sent.append((name, it, tag, br.submit(tag, model, [it], provider)))
        except BatchError as exc:
            print(f"  {name:16} REFUSED when sent: {exc}")
    print("Waiting for the batches (checked every 30 seconds)...")
    for name, it, tag, bid in sent:
        if bid is not None:
            try:
                final = br.wait(bid, max_hours=24)
                rec = br.store(tag, final, br.results(bid, final), [it], price)
            except BatchError as exc:
                print(f"  {name:16} ERROR: {exc}")
                continue
            if rec.get("saved") != 1:
                print(f"  {name:16} {rec.get('status')}: {rec.get('batch_error') or rec.get('row_errors')}")
                continue
        cache = RUNS / "cache" / it["hash"][:2] / f"{it['hash']}.json"
        r = json.loads(cache.read_text(encoding="utf-8"))
        body = r["response"]
        text = ((body.get("choices") or [{}])[0].get("message") or {}).get("content")
        u = body.get("usage") or {}
        print(f"  {name:16} OK  provider={body.get('provider')} model={body.get('model')} "
              f"tokens in/out/reasoning={u.get('prompt_tokens')}/{u.get('completion_tokens')}/"
              f"{(u.get('completion_tokens_details') or {}).get('reasoning_tokens')} "
              f"cost=${r['cost_usd']:.6f} answer={str(text)[:60]!r}")


if __name__ == "__main__":
    main()

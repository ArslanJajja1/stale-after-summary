"""OpenRouter Batch API, used for the reader and the judge (one-shot jobs, about half price).

How a batch job runs, and why it can never pay twice:

1. **Collect.** The normal reader code runs with a `Collector` in place of the API client. Every
   call that is already in runs/cache is answered from there; every other call is only noted.
2. **Submit once.** The noted calls are sent as batches (one model per batch). Before sending,
   a ledger file runs/batches/<tag>.json records what is about to be sent; right after
   OpenRouter accepts it, the batch id is added. The tag comes from the calls themselves, so
   running the same job again finds the same ledger and waits for that batch instead of sending
   it again. A send that failed in an unclear way (for example a network timeout) is not sent
   again automatically.
3. **Wait and save.** The script checks the batch every minute. When it is finished, every
   answer is saved to runs/cache in the same format as a normal call, with its cost worked out
   from its tokens and the batch price (OpenRouter reports the cost per batch, not per answer).
   The raw replies are kept under runs/batches/<batch id>/.
4. **Write.** The reader code runs again with a `CacheOnly` client: every call now comes from
   runs/cache, so nothing more is sent.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from .llm import BASE_URL, build_request, content_text, load_api_key, request_hash, utc_now

FINAL = {"completed", "failed", "expired", "cancelled"}
MAX_REQUESTS_PER_BATCH = 500


class BatchError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# Pass 1 and pass 3 clients
# ---------------------------------------------------------------------------

def _cache_path(runs: Path, h: str) -> Path:
    return runs / "cache" / h[:2] / f"{h}.json"


class Collector:
    """Looks like the API client; answers from runs/cache or notes the call for a batch."""

    def __init__(self, runs_dir: str | Path):
        self.runs = Path(runs_dir)
        self.pending: dict[str, dict] = {}
        self.cached = 0

    async def chat(self, model: str, messages: list[dict], purpose: str, *, max_tokens: int,
                   temperature: float | None = None, json_mode: bool = False,
                   extra_body: dict | None = None, salt: str = "") -> dict:
        request = build_request(model, messages, max_tokens, temperature, json_mode, extra_body)
        h = request_hash(request, salt)
        path = _cache_path(self.runs, h)
        if path.exists():
            self.cached += 1
            return json.loads(path.read_text(encoding="utf-8"))
        self.pending.setdefault(h, {"hash": h, "salt": salt, "purpose": purpose,
                                    "request": request})
        return {"request": request, "request_hash": h, "placeholder": True, "cost_usd": 0.0,
                "response": {"choices": [{"message": {"content": ""}}]}}


class CacheOnly:
    """Looks like the API client, but only answers from runs/cache (never sends anything)."""

    def __init__(self, runs_dir: str | Path):
        self.runs = Path(runs_dir)
        self.spend = None

    async def chat(self, model: str, messages: list[dict], purpose: str, *, max_tokens: int,
                   temperature: float | None = None, json_mode: bool = False,
                   extra_body: dict | None = None, salt: str = "") -> dict:
        request = build_request(model, messages, max_tokens, temperature, json_mode, extra_body)
        h = request_hash(request, salt)
        path = _cache_path(self.runs, h)
        if not path.exists():
            raise BatchError(f"no saved answer for this call ({h[:12]}): its batch row failed "
                             "or has not finished")
        return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Sending, waiting, saving
# ---------------------------------------------------------------------------

def batch_body(request: dict) -> dict:
    """One request line of a batch: the normal request without model and routing fields."""
    body = {k: v for k, v in request.items() if k not in ("model", "extra_body")}
    for k, v in (request.get("extra_body") or {}).items():
        # routing is set once for the whole batch; usage is always in batch results
        if k not in ("provider", "service_tier", "usage"):
            body[k] = v
    return body


def job_tag(purpose: str, model: str, hashes: list[str]) -> str:
    digest = hashlib.sha256("\n".join(sorted(hashes)).encode()).hexdigest()[:16]
    return f"{purpose}__{model.replace('/', '_').replace(':', '_')}__{digest}"


def chunks(items: list, n: int = MAX_REQUESTS_PER_BATCH) -> list[list]:
    return [items[i:i + n] for i in range(0, len(items), n)]


def worst_case_usd(items: list[dict], price) -> float:
    """Upper bound for a batch: every prompt at 3 characters per token, every answer at its
    max_tokens (OpenRouter holds an estimate of this kind against the balance at submit)."""
    total = 0.0
    for it in items:
        req = it["request"]
        chars = sum(len(content_text(m["content"])) for m in req["messages"])
        total += (chars / 3) * price.inp + req["max_tokens"] * price.out
    return total


def row_cost(body: dict, price) -> tuple[float, str]:
    usage = (body or {}).get("usage") or {}
    if usage.get("cost") is not None:
        return float(usage["cost"]), "reported"
    prompt = usage.get("prompt_tokens") or 0
    cached = ((usage.get("prompt_tokens_details") or {}).get("cached_tokens")) or 0
    out = usage.get("completion_tokens") or 0
    read = price.cache_read if price.cache_read is not None else price.inp
    return (prompt - cached) * price.inp + cached * read + out * price.out, "tokens_x_batch_price"


class BatchRunner:
    def __init__(self, runs_dir: str | Path, http=None, env_path: str | Path = ".env",
                 poll_seconds: float = 60.0, sleep=time.sleep, log=print):
        self.runs = Path(runs_dir)
        self.dir = self.runs / "batches"
        self.dir.mkdir(parents=True, exist_ok=True)
        if http is None:
            import httpx

            http = httpx.Client(base_url=BASE_URL, timeout=600.0, headers={
                "Authorization": f"Bearer {load_api_key(env_path)}"})
        self.http = http
        self.poll_seconds = poll_seconds
        self.sleep = sleep
        self.log = log
        self.spent = 0.0

    # -- ledger --------------------------------------------------------------------------
    def _ledger_path(self, tag: str) -> Path:
        return self.dir / f"{tag}.json"

    def _read_ledger(self, tag: str) -> dict | None:
        p = self._ledger_path(tag)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def _write_ledger(self, rec: dict) -> None:
        p = self._ledger_path(rec["tag"])
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(p)

    def _save_raw(self, batch_id: str, name: str, text: str) -> None:
        d = self.dir / batch_id
        d.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(text, encoding="utf-8")

    # -- submit --------------------------------------------------------------------------
    def submit(self, tag: str, model: str, items: list[dict], provider: str | None) -> str:
        """Send one batch, at most once. Returns the batch id."""
        rec = self._read_ledger(tag)
        if rec and rec.get("batch_id"):
            ended = rec.get("stored") and rec.get("status") in FINAL and \
                (rec.get("saved") or 0) < rec.get("n_requests", 0)
            if not ended:
                return rec["batch_id"]
            path = self._ledger_path(tag)  # an earlier batch ended without answers: send again
            path.rename(path.with_suffix(f".ended_{rec.get('status')}_{int(time.time())}.json"))
            rec = None
        if rec and rec.get("state") == "sending":
            raise BatchError(
                f"An earlier attempt to send batch {tag} ended without a clear answer. It may "
                "exist on OpenRouter. Check https://openrouter.ai/activity (or wait and run "
                "again: the script looks for it), and only then delete "
                f"{self._ledger_path(tag)} to send it again.")
        payload = {"endpoint": "/v1/chat/completions", "model": model}  # these keys go first
        if provider:
            payload["provider"] = {"only": [provider], "allow_fallbacks": False}
        payload["requests"] = [{"custom_id": it["hash"], "body": batch_body(it["request"])}
                               for it in items]
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        rec = {"tag": tag, "model": model, "provider_requested": provider,
               "n_requests": len(items), "custom_ids": [it["hash"] for it in items],
               "intent_time": utc_now(), "intent_unix": time.time(),
               "payload_sha256": hashlib.sha256(data).hexdigest(), "state": "sending",
               "batch_id": None, "stored": False}
        self._write_ledger(rec)  # intent first
        try:
            r = self.http.post("/batches", content=data,
                               headers={"Content-Type": "application/json"})
        except Exception as exc:  # noqa: BLE001 - unknown outcome: never resend automatically
            raise BatchError(f"Sending batch {tag} failed in an unclear way ({exc}). It is NOT "
                             "sent again automatically; run the command again later.") from exc
        self._save_raw(f"submit_{tag}", "response.json", r.text)
        if r.status_code != 202 and r.status_code != 200:
            rec["state"] = "rejected"
            rec["error"] = f"{r.status_code}: {r.text[:500]}"
            self._write_ledger(rec)
            self._ledger_path(tag).rename(self._ledger_path(tag).with_suffix(
                f".rejected_{int(time.time())}.json"))  # OpenRouter did not create it
            raise BatchError(f"OpenRouter refused batch {tag} ({r.status_code}): {r.text[:300]}")
        b = r.json()
        rec.update(state="submitted", batch_id=b["id"], provider=b.get("provider"),
                   created_at=b.get("created_at"), expires_at=b.get("expires_at"))
        self._write_ledger(rec)
        self.log(f"  sent batch {b['id']} ({len(items)} requests, {model})")
        return b["id"]

    # -- wait ----------------------------------------------------------------------------
    def wait(self, batch_id: str, max_hours: float = 120.0) -> dict:
        start, early_404 = time.time(), 0
        while True:
            r = self.http.get(f"/batches/{batch_id}")
            if r.status_code == 200:
                b = r.json()
                if b.get("status") in FINAL:
                    self._save_raw(batch_id, "final.json", r.text)
                    return b
                counts = b.get("request_counts") or {}
                self.log(f"  batch {batch_id}: {b.get('status')} "
                         f"({counts.get('completed', 0)}/{counts.get('total', '?')} done)")
                self.sleep(self.poll_seconds)
            elif r.status_code == 404 and early_404 < 10:  # can 404 for a few seconds after send
                early_404 += 1
                self.sleep(self.poll_seconds)
            elif r.status_code == 429 or r.status_code >= 500:
                self.sleep(max(120.0, self.poll_seconds))
            else:
                raise BatchError(f"Checking batch {batch_id} failed ({r.status_code}): "
                                 f"{r.text[:300]}")
            if time.time() - start > max_hours * 3600:
                raise BatchError(f"Batch {batch_id} is still running after {max_hours} hours; "
                                 "run the command again later to keep waiting.")

    def results(self, batch_id: str, final: dict) -> list[dict]:
        rows = final.get("results")
        total = (final.get("request_counts") or {}).get("total")
        if isinstance(rows, list) and (total is None or len(rows) >= total):
            return rows
        completed = final.get("status") == "completed"
        out, cursor, page, waits = [], None, 0, 0
        while True:
            params = {"limit": 500}
            if cursor:
                params["cursor"] = cursor
            r = self.http.get(f"/batches/{batch_id}/results", params=params)
            if r.status_code == 409 and completed and waits < 30:  # results not ready yet
                waits += 1
                self.sleep(self.poll_seconds)
                continue
            if r.status_code != 200:
                if out or isinstance(rows, list) or not completed:
                    return out or rows or []  # a failed or expired batch may have no results
                raise BatchError(f"Reading results of {batch_id} failed ({r.status_code}): "
                                 f"{r.text[:300]}")
            self._save_raw(batch_id, f"results_{page:04d}.json", r.text)
            d = r.json()
            out += d.get("data") or d.get("results") or []
            cursor = d.get("next_cursor")
            page += 1
            if not cursor:
                return out

    # -- save ----------------------------------------------------------------------------
    def store(self, tag: str, final: dict, rows: list[dict], items: list[dict], price) -> dict:
        by_hash = {it["hash"]: it for it in items}
        ok = failed = 0
        cost_sum = 0.0
        errors = []
        rec = self._read_ledger(tag) or {}
        for row in rows:
            h = row.get("custom_id")
            it = by_hash.get(h)
            resp = row.get("response") or {}
            body = resp.get("body") if isinstance(resp, dict) else None
            if it is None:
                continue
            if row.get("error") or not body or (resp.get("status_code") or 200) >= 400:
                failed += 1
                errors.append({"custom_id": h, "error": row.get("error"),
                               "status_code": resp.get("status_code") if resp else None})
                continue
            body.setdefault("provider", final.get("provider"))
            cost, source = row_cost(body, price)
            record = {"request": it["request"], "request_hash": h, "salt": it["salt"],
                      "purpose": it["purpose"], "started_at": rec.get("intent_time"),
                      "finished_at": utc_now(), "response": body, "cost_usd": cost,
                      "cost_source": source, "mode": "batch", "batch_id": final.get("id")}
            path = _cache_path(self.runs, h)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(path)
            usage = body.get("usage") or {}
            with (self.runs / "spend.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps({
                    "time_utc": record["finished_at"], "purpose": it["purpose"],
                    "request_hash": h, "model_requested": it["request"]["model"],
                    "model_resolved": body.get("model"), "provider": body.get("provider"),
                    "generation_id": body.get("id"), "prompt_tokens": usage.get("prompt_tokens"),
                    "completion_tokens": usage.get("completion_tokens"), "cost_usd": cost,
                    "mode": "batch", "service_tier": body.get("service_tier"),
                    "batch_id": final.get("id")}) + "\n")
            ok += 1
            cost_sum += cost
        reported = (final.get("usage") or {}).get("cost")
        rec.update(state="stored", stored=True, status=final.get("status"), saved=ok,
                   failed_rows=failed, missing_rows=len(items) - ok - failed,
                   cost_from_rows=round(cost_sum, 6), cost_reported_for_batch=reported,
                   provider=final.get("provider", rec.get("provider")), row_errors=errors[:50],
                   batch_error=final.get("error"), finished_at=utc_now())
        self._write_ledger(rec)
        if final.get("status") in FINAL and ok < len(items):
            # The batch is over (nothing more can arrive), so the calls without an answer may be
            # sent again later. Keep this ledger under another name.
            path = self._ledger_path(rec["tag"])
            path.rename(path.with_suffix(f".ended_{final.get('status')}_{int(time.time())}.json"))
        self.spent += reported if reported is not None else cost_sum
        return rec

    # -- all together ----------------------------------------------------------------------
    def open_ledgers(self, model: str) -> list[dict]:
        out = []
        for p in sorted(self.dir.glob("*.json")):
            rec = json.loads(p.read_text(encoding="utf-8"))
            if rec.get("model") == model and not rec.get("stored") and \
                    rec.get("state") in ("sending", "submitted"):
                out.append(rec)
        return out

    def _finish(self, tag: str, batch_id: str, part: list[dict], price) -> dict:
        final = self.wait(batch_id)
        rows = self.results(batch_id, final)
        return self.store(tag, final, rows, part, price)

    def run(self, purpose: str, model: str, items: list[dict], provider: str | None,
            price, max_usd: float, max_in_flight: int = 8) -> list[dict]:
        """Send (once), wait for and save every chunk of a job. Returns the ledger records."""
        pending = {it["hash"]: it for it in items}
        out = []
        # 1. Batches sent earlier that are not saved yet: finish those first, never resend.
        for rec in self.open_ledgers(model):
            mine = [pending[h] for h in rec.get("custom_ids", []) if h in pending]
            if not mine:
                continue
            if rec.get("state") == "sending":
                raise BatchError(
                    f"An earlier attempt to send batch {rec['tag']} ended without a clear "
                    "answer, so it may exist on OpenRouter. Check https://openrouter.ai/activity "
                    "and tell Claude what you see before running this again.")
            out.append(self._finish(rec["tag"], rec["batch_id"], mine, price))
            for it in mine:
                pending.pop(it["hash"], None)
        # 2. The rest: new batches, a few at a time.
        in_flight: list[tuple[str, str, list[dict], float]] = []

        def drain(n_left: int) -> None:
            while len(in_flight) > n_left:
                tag, bid, part, hold = in_flight.pop(0)
                out.append(self._finish(tag, bid, part, price))
                self.spent -= hold

        for part in chunks(sorted(pending.values(), key=lambda it: it["hash"])):
            tag = job_tag(purpose, model, [it["hash"] for it in part])
            worst = worst_case_usd(part, price)
            while in_flight and self.spent + worst > max_usd:
                drain(len(in_flight) - 1)  # wait for running batches to settle the real cost
            if self.spent + worst > max_usd:
                raise BatchError(f"Spending cap ${max_usd:.2f}: the next batch could cost up "
                                 f"to ${worst:.2f} (already ${self.spent:.4f}). Raise --max-usd "
                                 "and run again; finished batches are kept.")
            self.spent += worst  # held until the batch is saved
            in_flight.append((tag, self.submit(tag, model, part, provider), part, worst))
            drain(max_in_flight - 1)
        drain(0)
        return out

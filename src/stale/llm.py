"""OpenRouter client built on the OpenAI Python library.

Safety features, required by the project rules (CLAUDE.md):

* The API key is read from ``.env`` by python-dotenv and is never printed or logged.
* Every raw response is saved under ``runs/cache/`` with the exact request. A request that was
  already answered is served from disk, so no call is ever paid for twice.
* Every paid call is appended to ``runs/spend.jsonl`` with the resolved model ID, provider,
  token usage, cost in USD and UTC timestamps.
* A spending cap (``max_usd``) is checked BEFORE each call, using the worst-case cost of that
  call (prompt tokens plus ``max_tokens`` at the model's listed prices). The run stops cleanly
  when the next call could pass the cap.
* Failed calls are retried up to 3 times with exponential backoff (pre-registration, Sec. 10).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

BASE_URL = "https://openrouter.ai/api/v1"
APP_TITLE = "Stale After Summary (research)"


class BudgetExceeded(RuntimeError):
    """Raised when the next call could take the run past its spending cap."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_api_key(env_path: str | Path = ".env") -> str:
    """Load OPENROUTER_API_KEY from .env (or the environment). Never print the result."""
    try:
        from dotenv import load_dotenv

        load_dotenv(env_path)
    except ImportError:
        pass
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key or key == "sk-or-your-key-here":
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set. Copy .env.example to .env and put your key there.")
    return key


def build_request(model: str, messages: list[dict], max_tokens: int,
                  temperature: float | None = None, json_mode: bool = False,
                  extra_body: dict | None = None) -> dict:
    """The request as it is sent and cached (same for normal and batch calls)."""
    request = {"model": model, "messages": messages, "max_tokens": max_tokens}
    if temperature is not None:
        request["temperature"] = temperature
    if json_mode:
        request["response_format"] = {"type": "json_object"}
    body = {"usage": {"include": True}}
    body.update(extra_body or {})
    request["extra_body"] = body
    return request


def request_hash(request: dict, salt: str = "") -> str:
    blob = json.dumps(request, sort_keys=True, ensure_ascii=False) + "|" + salt
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


@dataclass
class Prices:
    """USD per token, as listed by OpenRouter's /models endpoint."""
    prompt: float
    completion: float

    @classmethod
    def per_million(cls, p_in: float, p_out: float) -> "Prices":
        return cls(p_in / 1e6, p_out / 1e6)


@dataclass
class Spend:
    max_usd: float
    spent: float = 0.0
    reserved: float = 0.0
    calls: int = 0
    cached: int = 0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class OpenRouterClient:
    def __init__(self, runs_dir: str | Path = "runs", max_usd: float = 1.0,
                 prices: dict[str, Prices] | None = None, timeout: float = 180.0,
                 env_path: str | Path = ".env", client=None):
        self.runs = Path(runs_dir)
        (self.runs / "cache").mkdir(parents=True, exist_ok=True)
        self.ledger = self.runs / "spend.jsonl"
        self.prices = prices or {}
        self.spend = Spend(max_usd=max_usd)
        if client is None:  # real client; tests pass a fake one
            from openai import AsyncOpenAI

            client = AsyncOpenAI(base_url=BASE_URL, api_key=load_api_key(env_path),
                                 max_retries=0, timeout=timeout,
                                 default_headers={"X-Title": APP_TITLE})
        self.client = client

    # -- cache -------------------------------------------------------------------------
    def _cache_path(self, h: str) -> Path:
        return self.runs / "cache" / h[:2] / f"{h}.json"

    def cached(self, request: dict, salt: str = "") -> dict | None:
        path = self._cache_path(request_hash(request, salt))
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        return None

    def _save(self, h: str, record: dict) -> None:
        path = self._cache_path(h)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)

    def _log(self, record: dict) -> None:
        usage = (record["response"] or {}).get("usage") or {}
        line = {
            "time_utc": record["finished_at"], "purpose": record["purpose"],
            "request_hash": record["request_hash"], "model_requested": record["request"]["model"],
            "model_resolved": record["response"].get("model"),
            "provider": record["response"].get("provider"),
            "generation_id": record["response"].get("id"),
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "cost_usd": record["cost_usd"],
            "mode": record.get("mode", "sync"),
            "service_tier": record["response"].get("service_tier"),
            "batch_id": record.get("batch_id"),
        }
        append_line(self.ledger, json.dumps(line))

    # -- cost guard --------------------------------------------------------------------
    def worst_case(self, model: str, messages: list[dict], max_tokens: int) -> float:
        p = self.prices.get(model)
        if p is None:
            raise RuntimeError(f"No price known for {model}; refusing to call it. "
                               "Run scripts/check_setup.py to download the price list.")
        chars = sum(len(content_text(m["content"])) for m in messages)
        return (chars / 3) * p.prompt + max_tokens * p.completion  # generous: 3 chars/token

    # -- the call ----------------------------------------------------------------------
    async def chat(self, model: str, messages: list[dict], purpose: str, *, max_tokens: int,
                   temperature: float | None = None, json_mode: bool = False,
                   extra_body: dict | None = None, salt: str = "") -> dict:
        request = build_request(model, messages, max_tokens, temperature, json_mode, extra_body)
        h = request_hash(request, salt)
        hit = self.cached(request, salt)
        if hit is not None:
            self.spend.cached += 1
            return hit

        worst = self.worst_case(model, messages, max_tokens)
        while True:  # reserve the worst case; wait while other calls still hold reservations
            async with self.spend.lock:
                if self.spend.spent + self.spend.reserved + worst <= self.spend.max_usd:
                    self.spend.reserved += worst
                    break
                if self.spend.reserved <= 0 or self.spend.spent + worst > self.spend.max_usd:
                    raise BudgetExceeded(
                        f"Spending cap ${self.spend.max_usd:.2f} reached "
                        f"(spent ${self.spend.spent:.4f}, next call up to ${worst:.4f}).")
            await asyncio.sleep(0.2)

        started = utc_now()
        try:
            resp = await self._call_with_retries(request)
        finally:
            async with self.spend.lock:
                self.spend.reserved -= worst
        raw = resp.model_dump() if hasattr(resp, "model_dump") else dict(resp)
        usage = raw.get("usage") or {}
        cost = usage.get("cost")
        if cost is None:  # fall back to listed prices if the provider omits the cost
            p = self.prices[model]
            cost = (usage.get("prompt_tokens") or 0) * p.prompt + \
                   (usage.get("completion_tokens") or 0) * p.completion
        record = {"request": request, "request_hash": h, "salt": salt, "purpose": purpose,
                  "started_at": started, "finished_at": utc_now(), "response": raw,
                  "cost_usd": cost, "mode": "sync"}
        self._save(h, record)
        self._log(record)
        async with self.spend.lock:
            self.spend.spent += cost
            self.spend.calls += 1
        return record

    async def _call_with_retries(self, request: dict, retries: int = 3):
        import openai

        kwargs = {k: v for k, v in request.items() if k != "extra_body"}
        # waits before retries 1, 2, 3 (a client can set longer ones, e.g. for a busy host)
        delays = list(getattr(self, "retry_delays", None) or (2.0, 5.0, 12.5))
        delay = delays[0]
        for attempt in range(retries + 1):
            try:
                return await self.client.chat.completions.create(
                    extra_body=request["extra_body"], **kwargs)
            except (openai.RateLimitError, openai.APIConnectionError, openai.APITimeoutError,
                    openai.InternalServerError) as exc:
                if attempt == retries:
                    raise
                await asyncio.sleep(delay)
                delay = delays[attempt + 1] if attempt + 1 < len(delays) else delay * 2.5
            except openai.APIStatusError as exc:  # 402 no credit, 400 bad request, ...
                raise RuntimeError(f"OpenRouter refused the request ({exc.status_code}): "
                                   f"{getattr(exc, 'message', exc)}") from None


def append_line(path: Path, text: str) -> None:
    """Append one line to a log shared by several runs at once (e.g. runs/spend.jsonl). A lock
    file keeps two processes from writing into each other's line (seen once on Windows)."""
    lock_path = Path(str(path) + ".lock")
    with open(lock_path, "a+b") as lk:
        if os.name == "nt":
            import msvcrt
            for _ in range(200):  # up to about 20 s
                try:
                    lk.seek(0)
                    msvcrt.locking(lk.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.1)
        else:
            import fcntl
            fcntl.flock(lk.fileno(), fcntl.LOCK_EX)
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(text + "\n")
        finally:
            if os.name == "nt":
                try:
                    lk.seek(0)
                    msvcrt.locking(lk.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass


def content_text(content) -> str:
    """Text of a message's content: a string, or a list of parts (e.g. with a cache point)."""
    if isinstance(content, str):
        return content
    return "".join(part.get("text", "") for part in content or [] if isinstance(part, dict))


def message_text(record: dict) -> str:
    """The assistant text of a saved response ('' if missing)."""
    try:
        return record["response"]["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        return ""


def fetch_models(timeout: float = 30.0) -> list[dict]:
    """GET /models (free, no key needed). Returns OpenRouter's model list."""
    import httpx

    r = httpx.get(f"{BASE_URL}/models", timeout=timeout)
    r.raise_for_status()
    return r.json()["data"]


def prices_from_models(models: list[dict]) -> dict[str, Prices]:
    out = {}
    for m in models:
        pr = m.get("pricing") or {}
        try:
            out[m["id"]] = Prices(float(pr.get("prompt", 0)), float(pr.get("completion", 0)))
        except (TypeError, ValueError):
            continue
    return out


def save_models_snapshot(models: list[dict], runs_dir: str | Path = "runs") -> Path:
    """Keep a dated copy of the price list, so every run records the prices it used."""
    path = Path(runs_dir) / f"models_snapshot_{time.strftime('%Y%m%d')}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"fetched_at": utc_now(), "data": models}, indent=1),
                    encoding="utf-8")
    return path


def load_latest_prices(runs_dir: str | Path = "runs") -> tuple[dict[str, Prices], Path | None]:
    snaps = sorted(Path(runs_dir).glob("models_snapshot_*.json"))
    if not snaps:
        return {}, None
    data = json.loads(snaps[-1].read_text(encoding="utf-8"))["data"]
    return prices_from_models(data), snaps[-1]

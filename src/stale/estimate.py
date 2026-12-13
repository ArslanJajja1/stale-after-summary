"""Cost estimate for the compaction and reader runs (free; no API calls).

Input sizes come from the real sessions and prompt files. Sizes we cannot know before the pilot
(summary length, reasoning tokens, how often the length control needs its retry) come from the
`estimate` section of configs/experiment.yaml and are replaced by pilot measurements in Step 6.

Two numbers are given for compaction: without caching (the worst case) and with caching, where
repeated round-1 prefixes are billed at the provider's cache-read price for an assumed share of
calls (`hit_rate`). The caching test in the pilot measures the real share.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .experiment import (cells, family_of, history_until, model_entry, prompt_replicates,
                         probes_for,
                         retained_messages, segment_messages)

OVERHEAD = 4  # tokens per chat message


@dataclass
class Price:
    inp: float
    out: float
    cache_read: float | None = None
    cache_write: float | None = None
    # (min_prompt_tokens, Price): a higher price for long prompts (e.g. Claude Haiku 5.5 charges
    # 5x for prompts of 100,000 tokens or more)
    tiers: tuple = ()


def _price(p: dict) -> Price:
    return Price(float(p["prompt"]), float(p["completion"]),
                 float(p["input_cache_read"]) if p.get("input_cache_read") else None,
                 float(p["input_cache_write"]) if p.get("input_cache_write") else None)


def load_prices(snapshot_path: str | Path) -> tuple[dict[str, Price], dict, str]:
    data = json.loads(Path(snapshot_path).read_text(encoding="utf-8"))
    out, raw = {}, {}
    for m in data["data"]:
        p = m.get("pricing") or {}
        try:
            price = _price(p)
            tiers = []
            for o in p.get("overrides") or []:
                if "min_prompt_tokens" not in o:
                    continue  # other kinds of override (e.g. time-of-day prices) are not tiers
                merged = {**p, **o}
                tiers.append((int(o["min_prompt_tokens"]), _price(merged)))
            price.tiers = tuple(sorted(tiers, key=lambda t: t[0]))
        except (KeyError, TypeError, ValueError):
            continue
        out[m["id"]] = price
        raw[m["id"]] = m
    return out, raw, data.get("fetched_at", "")


def effective_prices(cfg: dict, prices: dict[str, Price]) -> dict[str, Price]:
    """Model prices for the endpoints the design uses (fixed provider and tier, from the config),
    keeping the model list's long-prompt tiers and cache-write prices."""
    from .experiment import all_models

    out = dict(prices)
    for m in all_models(cfg):
        if m.get("price") and m["id"] in prices:
            base = prices[m["id"]]
            i, o, c = m["price"]
            out[m["id"]] = Price(i / 1e6, o / 1e6, c / 1e6, base.cache_write, base.tiers)
    reader = cfg["reader"]["id"]
    if cfg["reader"].get("mode") == "batch" and reader + ":batch" in prices:
        out[reader] = prices[reader + ":batch"]
    elif cfg["reader"].get("price") and reader in prices:
        i, o, c = cfg["reader"]["price"]
        out[reader] = Price(i / 1e6, o / 1e6, c / 1e6)
    return out


class Counter:
    """Approximate token counts, calibrated on the sessions' recorded (tiktoken) counts."""

    def __init__(self, sessions: list[dict]):
        chars = toks = 0
        for s in sessions:
            for seg in s["segments"]:
                chars += sum(len(m["content"]) for m in seg["messages"])
                toks += seg["tokens"]
        self.chars_per_token = chars / toks if toks else 4.0

    def text(self, t: str) -> int:
        return round(len(t or "") / self.chars_per_token)

    def messages(self, msgs: list[dict]) -> int:
        return sum(self.text(m["content"]) + OVERHEAD for m in msgs)


@dataclass
class Tally:
    inp: float = 0.0          # input tokens billed at full price
    cached: float = 0.0       # input tokens billed at the cache-read price
    written: float = 0.0      # input tokens written to cache (Anthropic charges extra)
    out: float = 0.0
    calls: float = 0
    hi: "Tally | None" = None  # calls whose prompt reaches the model's long-prompt price tier

    def add(self, other: "Tally") -> None:
        for k in ("inp", "cached", "written", "out", "calls"):
            setattr(self, k, getattr(self, k) + getattr(other, k))

    def high(self) -> "Tally":
        if self.hi is None:
            self.hi = Tally()
        return self.hi

    def tokens_in(self) -> float:
        return self.inp + self.cached + (self.hi.tokens_in() if self.hi else 0.0)

    def tokens_out(self) -> float:
        return self.out + (self.hi.tokens_out() if self.hi else 0.0)

    def n_calls(self) -> float:
        return self.calls + (self.hi.n_calls() if self.hi else 0.0)

    def cost(self, price: Price, use_cache: bool = True) -> float:
        if not use_cache:
            c = (self.inp + self.cached) * price.inp + self.out * price.out
        else:
            read = price.cache_read if price.cache_read is not None else price.inp
            c = self.inp * price.inp + self.cached * read + self.out * price.out
            if price.cache_write is not None and price.cache_write > price.inp:
                c += self.written * (price.cache_write - price.inp)
        if self.hi is not None:
            c += self.hi.cost(price.tiers[0][1] if price.tiers else price, use_cache)
        return c


@dataclass
class Estimate:
    rows: list[dict] = field(default_factory=list)
    extras: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _effort(cfg: dict, model: str) -> str:
    return (model_entry(cfg, model).get("reasoning") or {}).get("effort", "none")


def reasoning_tokens(cfg: dict, model: str) -> int:
    """Reasoning tokens per call: measured per model where known, else by effort level."""
    est = cfg["estimate"]
    by_model = est.get("reasoning_tokens_by_model") or {}
    if model in by_model:
        return by_model[model]
    return est["reasoning_tokens"][_effort(cfg, model)]


def _get(value, model: str, default: float) -> float:
    return value.get(model, value.get("default", default)) if isinstance(value, dict) else value


def compaction_tally(cfg: dict, sessions: list[dict], cnt: Counter, model: str, prompt: str,
                     shared_round1: int, replicates: int, rounds: int, hit_rate: float,
                     tier_at: int | None = None, factor: float = 1.0) -> Tally:
    """Tokens for one (model, prompt) cell over the given sessions.

    shared_round1: how many round-1 calls (for this session and model) share the same prefix,
    counting all prompts with the shared layout and all replicates.
    tier_at: prompt size (in the model's own tokens) where a higher price starts; factor: the
    model's tokens per tiktoken token (tokenizers differ).
    """
    est = cfg["estimate"]
    p = cfg["prompts"][prompt]
    t = cfg["_texts"]
    summ = est["summary_tokens"].get(prompt, est["summary_tokens"]["default"])
    out_per_call = summ + reasoning_tokens(cfg, model)
    gem = p["layout"] == "gemini_cli"
    # input sizes in the model's own tokens (factor: its tokens per tiktoken token)
    system = (cnt.text(t[prompt + ":system"] if gem else cfg["compaction_system"]) + OVERHEAD) \
        * factor
    final = (cnt.text(t["gemini_first"] if gem else t[prompt]) + OVERHEAD) * factor
    retry = est["length_retry_rate"] if p.get("matched_to") else 0.0
    root = Tally()
    for s in sessions:
        for k in range(1, rounds + 1):
            seg = cnt.messages(segment_messages(s, k)) * factor
            carry = 0 if k == 1 else summ + 30 + (12 if gem else 0)
            prefix = system + carry + seg
            extra = summ if (gem or retry) else 0  # second pass / retry also send a summary
            long = tier_at is not None and (prefix + final + extra) >= tier_at
            tal = root.high() if long else root
            for _ in range(replicates):
                # first pass
                if k == 1:
                    hit = hit_rate * (1 - 1 / max(shared_round1, 1))
                    tal.cached += prefix * hit
                    tal.inp += prefix * (1 - hit) + final
                    tal.written += prefix * (1 / max(shared_round1, 1))
                else:
                    tal.inp += prefix + final
                    if gem:
                        tal.written += prefix
                tal.out += out_per_call
                tal.calls += 1
                extra_calls = (1.0 if gem else 0.0) + retry
                if extra_calls:
                    # second pass / retry: same prefix (cache hit), plus the first summary
                    tal.cached += prefix * hit_rate * extra_calls
                    tal.inp += (prefix * (1 - hit_rate) + final + summ + 60) * extra_calls
                    tal.out += out_per_call * extra_calls
                    tal.calls += extra_calls
    return root


def reader_tally(cfg: dict, sessions: list[dict], cnt: Counter, prompt: str, replicates: int,
                 rounds: int | list[int], output_tokens: int, condition: str = "summary") -> Tally:
    """Reader calls for one prompt; rounds is a count (1..n) or a list of round numbers."""
    est = cfg["estimate"]
    t = cfg["_texts"]
    summ = est["summary_tokens"].get(prompt, est["summary_tokens"]["default"])
    fixed = (cnt.text(t["reader_system"]) + cnt.text(t["reader_wrapper"]) +
             cnt.messages(t["reader_filler"]) + cnt.text(t["reader_questions"]) +
             cnt.text(cfg["reader"]["summary_ack"]) + 4 * OVERHEAD)
    tal = Tally()
    round_list = rounds if isinstance(rounds, list) else range(1, rounds + 1)
    for s in sessions:
        for k in round_list:
            probes = probes_for(cfg, s, k)
            q = sum(cnt.text(p["question"]) + 2 for p in probes)
            kept = 0
            if condition == "retention":
                msgs, _ = retained_messages(cfg, s, k, prompt)
                kept = cnt.messages(msgs)
            tal.inp += (fixed + summ + q + kept) * replicates
            tal.out += output_tokens * replicates
            tal.calls += replicates
    return tal


def baseline_tally(cfg: dict, sessions: list[dict], cnt: Counter, rounds: int,
                   output_tokens: int) -> Tally:
    t = cfg["_texts"]
    fixed = cnt.text(t["reader_system_full"]) + cnt.messages(t["reader_filler"]) + \
        cnt.text(t["reader_questions"]) + OVERHEAD
    tal = Tally()
    for s in sessions:
        for k in range(1, rounds + 1):
            q = sum(cnt.text(p["question"]) + 2 for p in probes_for(cfg, s, k))
            tal.inp += fixed + q + cnt.messages(history_until(s, k))
            tal.out += output_tokens
            tal.calls += 1
    return tal


def estimate(cfg: dict, sessions: list[dict], prices: dict[str, Price], plan: str = "full",
             include_exploratory: bool = True, replicates: int | None = None,
             rounds: int | None = None, hit_rate: float | dict | None = None,
             model_swap: dict[str, str] | None = None,
             the_cells: list[tuple[str, str]] | None = None,
             extras: bool = True) -> Estimate:
    replicates = replicates or cfg["replicates"]
    rounds = rounds or cfg["rounds"]
    model_swap = model_swap or {}
    est = cfg["estimate"]
    cnt = Counter(sessions)
    if the_cells is None:
        the_cells = cells(cfg, include_exploratory=include_exploratory, plan=plan)
    the_cells = [(model_swap.get(m, m), p) for m, p in the_cells]
    if hit_rate is None:
        hit_rate = est.get("cache_hit_rate", 0.8)
    shared = {}  # round-1 calls per (session, model) that send the same prefix
    for m, p in the_cells:
        if cfg["prompts"][p]["layout"] != "gemini_cli":
            shared[m] = shared.get(m, 0) + prompt_replicates(cfg, p, replicates)
    reader = cfg["reader"]["id"]
    r_out = est["reader_output_tokens"] + (est.get("reasoning_tokens_by_model") or {}).get(
        reader, est["reasoning_tokens"][cfg["reader"]["reasoning"]["effort"]])
    judge = est["judge_price_model"]
    out = Estimate()
    for m, p in the_cells:
        gem = cfg["prompts"][p]["layout"] == "gemini_cli"
        reps_p = prompt_replicates(cfg, p, replicates)
        n_shared = reps_p if gem else shared[m]
        tiers = prices[m].tiers
        factor = est.get("tokenizer_factor", {}).get(family_of(m), 1.0)
        comp = compaction_tally(cfg, sessions, cnt, m, p, n_shared, reps_p, rounds,
                                _get(hit_rate, m, 0.8),
                                tier_at=tiers[0][0] if tiers else None, factor=factor)
        rd = reader_tally(cfg, sessions, cnt, p, reps_p, rounds, r_out)
        summ = est["summary_tokens"].get(p, est["summary_tokens"]["default"])
        share = cfg.get("judge", {}).get("share_of_items", 1.0)
        jt = Tally(inp=rd.calls * share * (summ + est["judge_input_overhead_tokens"]),
                   out=rd.calls * share * est["judge_output_tokens"], calls=rd.calls * share)
        row = {"model": m, "prompt": p,
               "exploratory": bool(cfg["prompts"][p].get("exploratory")),
               "flagship": any(f["id"] == m for f in cfg["models"]["flagship"]),
               "calls": comp.n_calls(), "long_prompt_calls": comp.hi.n_calls() if comp.hi else 0,
               "input_mtok": comp.tokens_in() / 1e6, "output_mtok": comp.tokens_out() / 1e6,
               "compaction_usd_no_cache": comp.cost(prices[m], use_cache=False),
               "compaction_usd": comp.cost(prices[m]),
               "reader_usd": rd.cost(prices[reader], use_cache=False),
               "judge_usd": jt.cost(prices[judge], use_cache=False)}
        row["total_usd"] = row["compaction_usd"] + row["reader_usd"] + row["judge_usd"]
        row["total_usd_no_cache"] = (row["compaction_usd_no_cache"] + row["reader_usd"] +
                                     row["judge_usd"])
        out.rows.append(row)
    if not extras:
        return out
    # Reader-only extras (one run each, deterministic reader at temperature 0)
    base = baseline_tally(cfg, sessions, cnt, rounds, r_out)
    out.extras.append({"item": "Full-history baseline (fixed reader)",
                       "usd": base.cost(prices[reader], use_cache=False)})
    nohist = reader_tally(cfg, sessions, cnt, "generic", 1, rounds, r_out)
    nohist.inp -= est["summary_tokens"]["default"] * nohist.calls
    out.extras.append({"item": "No-history baseline (fixed reader)",
                       "usd": nohist.cost(prices[reader], use_cache=False)})
    if include_exploratory:
        from .experiment import exploratory_sessions
        x_sessions = exploratory_sessions(cfg, sessions)  # item 24: extension sessions only
        ret = 0.0
        for m, p in the_cells:
            if p in cfg["exploratory_retention"] and x_sessions:
                ret += reader_tally(cfg, x_sessions, cnt, p, replicates, rounds, r_out,
                                    condition="retention").cost(prices[reader], use_cache=False)
        out.extras.append({"item": "Tool-faithful retention reader (exploratory)", "usd": ret})
        fd = cfg.get("exploratory_first_draft")
        if fd:
            # Reader and judge on Gemini CLI's first drafts (before its check call).
            usd = 0.0
            share = cfg.get("judge", {}).get("share_of_items", 1.0)
            for m, p in the_cells:
                if cfg["prompts"][p]["layout"] != fd["layout"] or not x_sessions:
                    continue
                reps_p = prompt_replicates(cfg, p, replicates)
                rd = reader_tally(cfg, x_sessions, cnt, p, reps_p, list(fd["rounds"]), r_out)
                summ = est["summary_tokens"].get(p, est["summary_tokens"]["default"])
                jt = Tally(inp=rd.calls * share * (summ + est["judge_input_overhead_tokens"]),
                           out=rd.calls * share * est["judge_output_tokens"],
                           calls=rd.calls * share)
                usd += rd.cost(prices[reader], use_cache=False) + \
                    jt.cost(prices[judge], use_cache=False)
            rounds_txt = ", ".join(str(k) for k in fd["rounds"])
            out.extras.append({"item": f"Gemini CLI first drafts, round {rounds_txt}: reader and "
                                       "judge (exploratory)", "usd": usd})
    # Self-reading (H5 secondary): after scoring, only probes whose slot the summary dropped.
    drop_share = 0.25
    self_usd = 0.0
    for m, p in the_cells:
        rd = reader_tally(cfg, sessions, cnt, p, replicates, rounds,
                          est["reader_output_tokens"] + reasoning_tokens(cfg, m))
        self_usd += rd.cost(prices[m], use_cache=False) * drop_share
    out.extras.append({"item": f"Self-reading for H5 (after scoring; assumes {drop_share:.0%} of "
                               "summaries have a dropped slot)", "usd": self_usd})
    out.notes.append(f"Token counts approximated at {cnt.chars_per_token:.2f} characters per "
                     "token (calibrated on the sessions' tiktoken counts).")
    hr = (", ".join(f"{k}: {v:.0%}" for k, v in hit_rate.items())
          if isinstance(hit_rate, dict) else f"{hit_rate:.0%}")
    out.notes.append(f"Caching figures assume this share of repeatable prefixes is served from "
                     f"cache: {hr}.")
    return out


def summarize(e: Estimate) -> dict:
    main = [r for r in e.rows if not r["exploratory"]]
    expl = [r for r in e.rows if r["exploratory"]]
    s = {
        "main_cells": len(main), "exploratory_cells": len(expl),
        "main_usd": sum(r["total_usd"] for r in main),
        "main_usd_no_cache": sum(r["total_usd_no_cache"] for r in main),
        "exploratory_usd": sum(r["total_usd"] for r in expl),
        "flagship_usd": sum(r["total_usd"] for r in e.rows if r["flagship"]),
        "extras_usd": sum(x["usd"] for x in e.extras),
    }
    s["total_usd"] = s["main_usd"] + s["exploratory_usd"] + s["extras_usd"]
    s["total_usd_no_cache"] = (s["main_usd_no_cache"] +
                               sum(r["total_usd_no_cache"] for r in expl) + s["extras_usd"])
    return s

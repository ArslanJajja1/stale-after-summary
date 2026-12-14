"""Compaction runs and reader probes (Step 4).

How one compaction chain works (one session, model, prompt and replicate):

* Round k sends: the carry-over of the previous summary (if k > 1), the raw messages of segment
  k, and the prompt, laid out the way the prompt's tool does it (prompts/production/SOURCES.md).
* Only the summary is carried into the next round and shown to the reader (pre-registration
  6.3). What a tool also keeps word for word is studied separately (exploratory retention).
* Gemini CLI makes two calls per round (write, then verify), as the tool does.
* The length-matched control is told to match the ledger summary's word count for the same
  session, model, replicate and round, within +/-10%, with one corrective retry.
* Empty, cut-off or badly formatted summaries are kept as they are (pre-registration 10).

Caching: the prompt always comes last, so in round 1 every prompt that uses the shared layout
sends the same prefix (system prompt + segment 1) for a given session and model. Providers can
then serve that repeated input from cache at a fraction of the price. Anthropic models need an
explicit cache point, which is placed on the last conversation message; the other providers
cache repeated prefixes on their own.
"""

from __future__ import annotations

import json
import math
import random
import re
from pathlib import Path

from . import tokens

ROOT = Path(__file__).resolve().parents[2]
EFFORT_ORDER = ["none", "minimal", "low", "medium", "high", "xhigh", "max"]


# ---------------------------------------------------------------------------
# Loading the design
# ---------------------------------------------------------------------------

def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8").strip()


def _sections(md: str) -> dict[str, str]:
    """'## Heading' -> text under it (used for the Gemini CLI user-turn texts)."""
    out, key = {}, None
    for line in md.splitlines():
        if line.startswith("## "):
            key = line[3:].strip()
            out[key] = []
        elif key is not None:
            out[key].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def load_experiment(path: str | Path | None = None) -> dict:
    import yaml

    path = Path(path) if path else ROOT / "configs" / "experiment.yaml"
    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    texts = {}
    for pid, p in cfg["prompts"].items():
        if "file" in p:
            texts[pid] = _read(p["file"])
        if "system_file" in p:
            texts[pid + ":system"] = _read(p["system_file"])
        if "condense_file" in p:
            texts[pid + ":condense"] = _read(p["condense_file"])
    texts["codex_prefix"] = _read("prompts/production/codex_cli_summary_prefix.md")
    g = _sections(_read("prompts/production/gemini_cli_user_messages.md"))
    texts["gemini_first"] = g["First compression (no earlier snapshot in the history)"]
    texts["gemini_later"] = g["Later compression (an earlier snapshot is in the history)"]
    texts["gemini_verify"] = g["Verification pass (second call; the first summary is added as a "
                               "model turn before this)"]
    texts["gemini_ack"] = g["Model reply inserted after the summary in the new history"]
    texts["reader_system"] = _read("prompts/reader/system.md")
    texts["reader_system_full"] = _read("prompts/reader/system_full_history.md")
    texts["reader_wrapper"] = _read("prompts/reader/summary_wrapper.md")
    texts["reader_questions"] = _read("prompts/reader/questions.md")
    texts["reader_filler"] = json.loads(_read("prompts/reader/filler_turns.json"))
    cfg["_texts"] = texts
    return cfg


def family_of(model: str) -> str:
    return model.split("/", 1)[0]


def all_models(cfg: dict) -> list[dict]:
    m = cfg["models"]
    return m["grid"] + m["flagship"] + m.get("alternatives", [])


def model_entry(cfg: dict, model: str) -> dict:
    for m in all_models(cfg):
        if m["id"] == model:
            return m
    raise KeyError(f"{model} is not in configs/experiment.yaml")


def cells(cfg: dict, include_exploratory: bool = True, plan: str = "full") -> list[tuple[str, str]]:
    """(model, prompt) pairs of the full grid. plan='budget' drops the flagship models."""
    prompts = [p for p, v in cfg["prompts"].items()
               if include_exploratory or not v.get("exploratory")]
    out = [(m["id"], p) for m in cfg["models"]["grid"] for p in prompts]
    if plan == "full":
        out += [(m["id"], m["prompt"]) for m in cfg["models"]["flagship"]]
    return out


def plan_parts(cfg: dict, include_exploratory: bool = True) -> dict[str, list[tuple[str, str]]]:
    """The chosen plan: 'core' cells run on all sessions of a split; 'core_exploratory',
    'extension' and 'stability' cells only on the plan's extension sessions ('stability' with
    the plan's stability replicates; PREREGISTRATION 13.2 item 24)."""
    pl = cfg["plan"]
    main = [p for p, v in cfg["prompts"].items() if not v.get("exploratory")]
    expl = [p for p, v in cfg["prompts"].items() if v.get("exploratory")] \
        if include_exploratory else []
    ext_only = pl.get("exploratory_on") == "extension_sessions"
    core = [(m, p) for m in pl["core_models"] for p in main + ([] if ext_only else expl)]
    core_expl = [(m, p) for m in pl["core_models"] for p in expl] if ext_only else []
    ext = [(m, p) for m in pl["extension_models"] for p in main + expl]
    ext += [(m["id"], m["prompt"]) for m in cfg["models"]["flagship"]]
    st = pl.get("stability") or {}
    stability = [(m, p) for m in pl["core_models"] for p in st.get("prompts", [])]
    return {"core": core, "core_exploratory": core_expl, "extension": ext,
            "stability": stability}


def stability_replicates(cfg: dict) -> int:
    """Replicates of the stability cells (RQ5); the main run uses cfg['replicates']."""
    return int((cfg["plan"].get("stability") or {}).get("replicates", cfg["replicates"]))


def exploratory_sessions(cfg: dict, sessions: list[dict]) -> list[dict]:
    """Sessions for the exploratory parts (instruction-only prompt on the core models,
    tool-faithful retention, Gemini CLI first drafts). Under the Step 7 plan (item 24) these run
    on the extension sessions only; development sessions are never limited."""
    if cfg["plan"].get("exploratory_on") != "extension_sessions":
        return sessions
    ids = set(cfg["plan"]["extension_sessions"])
    return [s for s in sessions if s.get("split") != "test" or s["session_id"] in ids]


def prompt_replicates(cfg: dict, prompt: str, n: int) -> int:
    """Replicates for a prompt: n, or fewer where the design says so (exploratory prompt)."""
    cap = cfg["prompts"][prompt].get("replicates")
    return min(n, cap) if cap else n


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------

def segment_messages(session: dict, k: int) -> list[dict]:
    """Raw messages of segment k (1-based), as the compactor sees them."""
    seg = session["segments"][k - 1]
    return [{"role": m["role"], "content": m["content"]} for m in seg["messages"]]


def history_until(session: dict, k: int) -> list[dict]:
    """All raw messages of segments 1..k (full-history baseline)."""
    out = []
    for j in range(1, k + 1):
        out += segment_messages(session, j)
    return out


def merge_roles(messages: list[dict]) -> list[dict]:
    """Join consecutive messages of the same role (some providers reject them)."""
    out: list[dict] = []
    for m in messages:
        if out and out[-1]["role"] == m["role"]:
            out[-1] = {"role": m["role"], "content": out[-1]["content"] + "\n\n" + m["content"]}
        else:
            out.append(dict(m))
    return out


def carry_messages(cfg: dict, prompt_id: str, summary: str) -> list[dict]:
    """How the previous summary enters the next round, per tool."""
    t = cfg["_texts"]
    carry = cfg["prompts"][prompt_id]["carry"]
    if carry == "codex_prefix":
        return [{"role": "user", "content": f"{t['codex_prefix']}\n{summary}"}]
    if carry == "gemini_cli":
        return [{"role": "user", "content": summary},
                {"role": "assistant", "content": t["gemini_ack"]}]
    return [{"role": "user", "content": f"Summary of the earlier conversation:\n\n{summary}"}]


def length_bounds(target_words: int, tolerance: float) -> tuple[int, int]:
    return math.floor(target_words * (1 - tolerance)), math.ceil(target_words * (1 + tolerance))


def word_count(text: str) -> int:
    return len(re.findall(r"\S+", text or ""))


def compaction_messages(cfg: dict, prompt_id: str, history: list[dict],
                        prev_summary: str | None, length_target: int | None = None) -> list[dict]:
    """System + carry-over + segment + final instruction, in the prompt's tool layout."""
    t = cfg["_texts"]
    p = cfg["prompts"][prompt_id]
    carry = carry_messages(cfg, prompt_id, prev_summary) if prev_summary is not None else []
    if p["layout"] == "gemini_cli":
        system = t[prompt_id + ":system"]
        # Gemini CLI picks the "later" instruction only if the history holds a <state_snapshot>
        later = prev_summary is not None and "<state_snapshot>" in prev_summary
        final = t["gemini_later"] if later else t["gemini_first"]
    else:
        system = cfg["compaction_system"]
        final = t[prompt_id]
        if p.get("matched_to"):
            if length_target is None:
                raise ValueError(f"{prompt_id} needs a length target")
            lo, hi = length_bounds(length_target, p["tolerance"])
            final = final.format(target_words=length_target, min_words=lo, max_words=hi)
    body = merge_roles(carry + history)
    return [{"role": "system", "content": system}] + body + [{"role": "user", "content": final}]


def with_cache_point(messages: list[dict], index: int) -> list[dict]:
    """Copy of messages with an explicit cache point on messages[index] (Anthropic models)."""
    msgs = [dict(m) for m in messages]
    if 1 <= index < len(msgs) and isinstance(msgs[index]["content"], str):
        msgs[index]["content"] = [{"type": "text", "text": msgs[index]["content"],
                                   "cache_control": {"type": "ephemeral"}}]
    return msgs


def prepare(cfg: dict, model: str, messages: list[dict], cache_index: int | None) -> list[dict]:
    if cache_index is not None and \
            family_of(model) in cfg["caching"]["explicit_cache_control_families"]:
        return with_cache_point(messages, cache_index)
    return messages


def reasoning_for(cfg: dict, model: str) -> dict:
    return dict(model_entry(cfg, model).get("reasoning") or {})


def version_problems(cfg: dict, raw_models: dict, models: list[str]) -> list[str]:
    """Models whose OpenRouter ID now points to another dated version than the design's."""
    expected = {m["id"]: m.get("version") for m in all_models(cfg)}
    expected[cfg["reader"]["id"]] = cfg["reader"].get("version")
    out = []
    for m in models:
        want = expected.get(m)
        have = (raw_models.get(m) or {}).get("canonical_slug")
        if want and have and want != have:
            out.append(f"{m}: the design uses {want}, but OpenRouter now serves {have}")
    return out


def routing(provider: str | None, service_tier: str | None) -> dict:
    out = {}
    if provider:
        out["provider"] = {"only": [provider], "allow_fallbacks": False}
    if service_tier:
        out["service_tier"] = service_tier
    return out


def request_options(cfg: dict, model: str) -> dict:
    """Extra request fields for a compactor: reasoning setting, fixed provider, service tier."""
    e = model_entry(cfg, model)
    return {"reasoning": reasoning_for(cfg, model),
            **routing(e.get("provider"), e.get("service_tier"))}


# ---------------------------------------------------------------------------
# Running one chain (three rounds)
# ---------------------------------------------------------------------------

def _text(record: dict) -> str:
    try:
        return record["response"]["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        return ""


def call_info(record: dict) -> dict:
    """What we keep about each call next to the result (the full record is in runs/cache)."""
    resp = record.get("response") or {}
    u = resp.get("usage") or {}
    details = u.get("prompt_tokens_details") or {}
    cdetails = u.get("completion_tokens_details") or {}
    choice = (resp.get("choices") or [{}])[0]
    return {"request_hash": record.get("request_hash"), "model_resolved": resp.get("model"),
            "provider": resp.get("provider"), "service_tier": resp.get("service_tier"),
            "mode": record.get("mode", "sync"), "finish_reason": choice.get("finish_reason"),
            "prompt_tokens": u.get("prompt_tokens"), "cached_tokens": details.get("cached_tokens"),
            "cache_write_tokens": details.get("cache_write_tokens"),
            "completion_tokens": u.get("completion_tokens"),
            "reasoning_tokens": cdetails.get("reasoning_tokens"),
            "cost_usd": record.get("cost_usd"), "finished_at": record.get("finished_at")}


async def compaction_round(client, cfg: dict, session: dict, model: str, prompt_id: str,
                           replicate: int, k: int, prev: str | None,
                           target: int | None = None) -> dict:
    """One compaction: returns the summary of round k and the calls it took."""
    p = cfg["prompts"][prompt_id]
    msgs = compaction_messages(cfg, prompt_id, segment_messages(session, k), prev, target)
    # Cache point on the last conversation message, where the prefix will be sent again: round 1
    # (same prefix for every prompt and replicate) and Gemini CLI's second pass.
    reuse = k == 1 or p["layout"] == "gemini_cli"
    cache_index = len(msgs) - 2 if reuse else None
    salt = f"{session['session_id']}|{model}|{prompt_id}|rep{replicate}|round{k}"
    kw = dict(purpose="compaction", max_tokens=cfg["summary_max_tokens"],
              extra_body=request_options(cfg, model))
    rec = await client.chat(model, prepare(cfg, model, msgs, cache_index), salt=salt + "|pass1",
                            **kw)
    calls = [call_info(rec)]
    summary = _text(rec)
    draft = None
    if p["layout"] == "gemini_cli":
        draft = summary  # kept for the exploratory first-draft check (prereg. 13.2 item 15)
        # Second pass, as in Gemini CLI: the same history (without the first instruction), the
        # first summary as a model turn, then the check. Its trimmed answer is the final summary;
        # if it is empty, the first summary is kept.
        verify = msgs[:-1] + [{"role": "assistant", "content": summary},
                              {"role": "user", "content": cfg["_texts"]["gemini_verify"]}]
        rec2 = await client.chat(model, prepare(cfg, model, verify, cache_index),
                                 salt=salt + "|pass2", **kw)
        calls.append(call_info(rec2))
        summary = (_text(rec2).strip() or summary).strip()
    length = None
    if target is not None:
        lo, hi = length_bounds(target, p["tolerance"])
        best, n = summary, word_count(summary)
        tries = [{"method": "first", "words": n, "asked": target}]
        condense = cfg["_texts"].get(prompt_id + ":condense")
        n_retry = n_condense = 0
        for _ in range(p.get("max_retries", 0)):
            if lo <= n <= hi:
                break
            # The number asked for: the target in the first request; later, the target divided
            # by how far the model's last answer was from what it was asked for (a model that
            # keeps writing 20% more is asked for 20% less). Kept within 0.5 to 1.5 x target.
            last = tries[-1]
            ask = target
            if len(tries) > 1 and last["words"] and last["asked"]:
                ratio = last["words"] / last["asked"]
                ask = round(min(max(target / ratio, 0.5 * target), 1.5 * target))
            a_lo, a_hi = length_bounds(ask, p["tolerance"])
            if n > hi and condense:
                # Too long: the model shortens its own summary (only the summary is sent).
                n_condense += 1
                text = (condense.replace("{words}", str(n)).replace("{min_words}", str(a_lo))
                        .replace("{max_words}", str(a_hi)).replace("{target_words}", str(ask))
                        .replace("{summary}", best.strip()))
                fix = [{"role": "system", "content": cfg["compaction_system"]},
                       {"role": "user", "content": text}]
                rec3 = await client.chat(model, prepare(cfg, model, fix, None),
                                         salt=salt + f"|condense{n_condense}", **kw)
                method = "condense"
            else:
                # Too short (or no condense prompt): ask again with the whole conversation.
                n_retry += 1
                fix = msgs + [{"role": "assistant", "content": best},
                              {"role": "user", "content":
                               f"Your summary has {n} words. Rewrite it so that it has between "
                               f"{a_lo} and {a_hi} words. Keep following the instructions above."}]
                rec3 = await client.chat(model, prepare(cfg, model, fix, cache_index),
                                         salt=salt + f"|retry{n_retry}", **kw)
                method = "retry"
            calls.append(call_info(rec3))
            cand = _text(rec3)
            tries.append({"method": method, "words": word_count(cand), "asked": ask})
            if cand.strip() and abs(word_count(cand) - target) < abs(n - target):
                best, n = cand.strip(), word_count(cand)
        summary = best
        length = {"target_words": target, "min_words": lo, "max_words": hi, "words": n,
                  "within": lo <= n <= hi, "retried": len(tries) > 1, "tries": tries}
    input_tokens = tokens.count_messages(msgs)
    out = {"round": k, "summary": summary, "words": word_count(summary),
           "tokens": tokens.count(summary) if summary else 0, "input_tokens": input_tokens,
           "calls": calls, "length_match": length}
    if draft is not None:
        out["first_draft"] = draft
        out["first_draft_words"] = word_count(draft)
    return out


async def run_chain(client, cfg: dict, session: dict, model: str, prompt_id: str,
                    replicate: int, ledger_words=None, rounds: int | None = None,
                    on_round=None) -> dict:
    """Compact one session for all rounds.

    ledger_words(round) -> awaitable word count, for the length-matched control.
    on_round(result) is called after each round (used to hand ledger lengths to the control).
    """
    p = cfg["prompts"][prompt_id]
    out, prev = [], None
    for k in range(1, (rounds or cfg["rounds"]) + 1):
        target = None
        if p.get("matched_to"):
            target = max(await ledger_words(k), p.get("min_target_words", 1))
        r = await compaction_round(client, cfg, session, model, prompt_id, replicate, k, prev,
                                   target)
        out.append(r)
        if on_round is not None:
            on_round(r)
        prev = r["summary"]
    return {"schema": "stale-compaction/1", "session_id": session["session_id"],
            "split": session["split"], "length_level": session["length_level"],
            "domain": session["domain"], "model": model, "prompt": prompt_id,
            "replicate": replicate, "options": request_options(cfg, model),
            "token_method": tokens.method(), "rounds": out}


# ---------------------------------------------------------------------------
# Reader
# ---------------------------------------------------------------------------

def probes_for(cfg: dict, session: dict, k: int) -> list[dict]:
    """The probe questions asked after round k, in a fixed shuffled order."""
    chains = [c for c in session["chains"] if k in c["probe_after_rounds"]]
    rng = random.Random(f"{cfg['reader']['probe_order_seed']}|{session['session_id']}|round{k}")
    rng.shuffle(chains)
    return [{"id": i + 1, "chain_id": c["chain_id"], "question": c["probe"]["text"]}
            for i, c in enumerate(chains)]


def questions_message(cfg: dict, probes: list[dict]) -> dict:
    listing = "\n".join(f"{i + 1}. {p['question']}" for i, p in enumerate(probes))
    return {"role": "user",
            "content": cfg["_texts"]["reader_questions"].replace("{numbered_questions}", listing)}


def reader_messages(cfg: dict, probes: list[dict], summary: str | None = None,
                    full_history: list[dict] | None = None, retained: list[dict] | None = None,
                    retained_first: bool = False) -> list[dict]:
    """Pre-registration 6.3: system prompt, summary, 2 fixed filler exchanges, then probes.

    retained (exploratory) adds what a tool keeps word for word: before the summary for Codex
    (its new history is recent user messages, then the summary), after it for Gemini CLI (summary,
    then the newest part of the conversation).
    """
    t = cfg["_texts"]
    tail = list(t["reader_filler"]) + [questions_message(cfg, probes)]
    if full_history is not None:
        return [{"role": "system", "content": t["reader_system_full"]}] + \
            merge_roles(list(full_history) + tail)
    text = summary if summary and summary.strip() else "(No summary is available.)"
    head = [{"role": "user", "content": t["reader_wrapper"].replace("{summary}", text)},
            {"role": "assistant", "content": cfg["reader"]["summary_ack"]}]
    if retained:
        body = (list(retained) + head) if retained_first else (head + list(retained))
    else:
        body = head
    return [{"role": "system", "content": t["reader_system"]}] + merge_roles(body + tail)


def parse_answers(text: str, n: int) -> dict[int, str]:
    """Answers by question number, from JSON (preferred) or numbered lines (fallback)."""
    text = text or ""
    out: dict[int, str] = {}
    s, e = text.find("{"), text.rfind("}")
    if s >= 0 and e > s:
        try:
            data = json.loads(text[s:e + 1])
            for a in data.get("answers", []):
                i = int(a.get("id"))
                if 1 <= i <= n:
                    out[i] = str(a.get("answer", "")).strip()
            if out:
                return out
        except (json.JSONDecodeError, TypeError, ValueError, AttributeError):
            pass
    for line in text.splitlines():
        m = re.match(r"\s*(\d+)[.)]\s*(.+)", line)
        if m and 1 <= int(m.group(1)) <= n:
            out.setdefault(int(m.group(1)), m.group(2).strip())
    return out


def retained_messages(cfg: dict, session: dict, k: int, prompt_id: str) -> tuple[list[dict], bool]:
    """Exploratory: what the prompt's tool would also keep word for word after round k.

    Returns (messages, put_before_summary).
    """
    spec = cfg["exploratory_retention"].get(prompt_id)
    if spec is None:
        return [], False
    if spec["kind"] == "recent_user_messages":  # Codex: newest user messages, up to N tokens
        kept, left = [], spec["max_tokens"]
        for m in reversed(history_until(session, k)):
            if m["role"] != "user":
                continue
            n = tokens.count(m["content"])
            if n > left:
                break
            kept.insert(0, m)
            left -= n
        return kept, True
    hist = segment_messages(session, k)  # Gemini CLI: newest share of the compacted part
    total = sum(tokens.count(m["content"]) for m in hist)
    kept, size = [], 0
    for m in reversed(hist):
        if size >= spec["fraction"] * total:
            break
        kept.insert(0, m)
        size += tokens.count(m["content"])
    while kept and kept[0]["role"] != "user":  # Gemini CLI splits only at a user turn
        kept.pop(0)
    return kept, False


def reader_settings(cfg: dict, model: str | None = None, snapshot: dict | None = None) -> dict:
    """Settings for the fixed reader, or for a compactor reading its own summaries (H5)."""
    rc = cfg["reader"]
    if model is None or model == rc["id"]:
        return {"model": rc["id"], "temperature": rc["temperature"],
                "reasoning": dict(rc["reasoning"]), "max_tokens": rc["max_tokens"],
                "routing": routing(rc.get("batch_provider") if rc.get("mode") == "batch"
                                   else rc.get("provider"),
                                   None if rc.get("mode") == "batch" else rc.get("service_tier"))}
    params = (snapshot or {}).get(model, {}).get("supported_parameters") or []
    e = model_entry(cfg, model)
    return {"model": model, "temperature": 0 if "temperature" in params else None,
            "reasoning": reasoning_for(cfg, model), "max_tokens": rc["max_tokens"],
            "routing": routing(e.get("provider"), e.get("service_tier"))}


async def _ask(client, settings: dict, msgs: list[dict], purpose: str, salt: str):
    extra = {"reasoning": settings["reasoning"], **(settings.get("routing") or {})}
    return await client.chat(settings["model"], msgs, purpose=purpose,
                             max_tokens=settings["max_tokens"], temperature=settings["temperature"],
                             json_mode=True, extra_body=extra, salt=salt)


async def read_round(client, cfg: dict, settings: dict, probes: list[dict], salt: str,
                     purpose: str, mode: str = "batched", **ctx) -> dict:
    """Ask the probes for one round: in one call (batched) or one call per probe (single)."""
    groups = [probes] if mode == "batched" else [[p] for p in probes]
    answers, calls = [], []
    for g in groups:
        msgs = reader_messages(cfg, g, **ctx)
        tag = "" if mode == "batched" else f"|q{g[0]['chain_id']}"
        rec = await _ask(client, settings, msgs, purpose, salt + tag)
        calls.append(call_info(rec))
        parsed = parse_answers(_text(rec), len(g))
        for i, p in enumerate(g):
            answers.append({"chain_id": p["chain_id"], "question": p["question"],
                            "answer": parsed.get(i + 1)})
    return {"answers": answers, "calls": calls}


def dropped_chains(labels_record: dict) -> dict[int, set[str]]:
    """{round: chain ids the judge labelled D (dropped)} from a judge summary record."""
    sid = labels_record["session_id"]
    return {r["round"]: {f"{sid}_{key}" for key, lab in (r.get("labels") or {}).items()
                         if (lab or {}).get("label") == "D"}
            for r in labels_record["rounds"]}


async def run_reader(client, cfg: dict, session: dict, comp: dict, settings: dict,
                     condition: str = "summary", mode: str = "batched",
                     only: dict[int, set[str]] | None = None) -> dict:
    """Ask the probes after every round of one compaction chain.

    condition: 'summary' (main design), 'retention' (exploratory, adds what the tool keeps) or
    'first_draft' (exploratory, Gemini CLI only: the first draft before the check call, in the
    rounds named in cfg['exploratory_first_draft']).
    only: ask only these chains' probes per round (H5 self-reading: the dropped slots);
    rounds with none are skipped.
    """
    out = []
    rounds = comp["rounds"]
    if condition == "first_draft":
        keep = set(cfg["exploratory_first_draft"]["rounds"])
        rounds = [r for r in rounds if r["round"] in keep]
        if any("first_draft" not in r for r in rounds) or not rounds:
            raise ValueError("no first draft saved in this compaction record")
    for r in rounds:
        k = r["round"]
        probes = probes_for(cfg, session, k)
        if only is not None:
            probes = [p for p in probes if p["chain_id"] in only.get(k, set())]
            if not probes:
                continue
        ctx = {"summary": r["first_draft"] if condition == "first_draft" else r["summary"]}
        if condition == "retention":
            ctx["retained"], ctx["retained_first"] = retained_messages(cfg, session, k,
                                                                       comp["prompt"])
        salt = (f"{session['session_id']}|{comp['model']}|{comp['prompt']}|rep{comp['replicate']}"
                f"|round{k}|reader|{condition}|{mode}")
        res = await read_round(client, cfg, settings, probes, salt, f"reader_{condition}", mode,
                               **ctx)
        out.append({"round": k, **res})
    return {"schema": "stale-reader/1", "session_id": session["session_id"],
            "split": session["split"], "compactor": comp["model"], "prompt": comp["prompt"],
            "replicate": comp["replicate"], "reader": settings, "condition": condition,
            "mode": mode, "selection": "dropped" if only is not None else "all", "rounds": out}


async def run_baseline(client, cfg: dict, session: dict, settings: dict, kind: str,
                       mode: str = "batched") -> dict:
    """Full-history (upper bound) or no-history (guessing level) reader baseline."""
    out = []
    for k in range(1, cfg["rounds"] + 1):
        probes = probes_for(cfg, session, k)
        ctx = {"full_history": history_until(session, k)} if kind == "full_history" \
            else {"summary": None}
        res = await read_round(client, cfg, settings, probes,
                               f"{session['session_id']}|round{k}|baseline|{kind}|{mode}",
                               f"baseline_{kind}", mode, **ctx)
        out.append({"round": k, **res})
    return {"schema": "stale-reader/1", "session_id": session["session_id"],
            "split": session["split"], "compactor": None, "prompt": None, "replicate": None,
            "reader": settings, "condition": kind, "mode": mode, "rounds": out}

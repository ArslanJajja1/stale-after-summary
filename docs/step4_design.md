# Step 4: The experiment design and the runner

This note explains, in simple English, how the compaction experiment will run, and lists every
design decision. The paper version is Section 4 (`paper/sections/setup.tex`); the
pre-registration log is `PREREGISTRATION.md`, Section 13. The exact settings are in
`configs/experiment.yaml`.

## 1. The idea in one paragraph

For every conversation (session), we ask a **compactor** (a model + a compaction prompt) to
summarize the conversation, as a coding tool does when its context fills up. We do this three
times in a row (rounds 1, 2, 3): each round summarizes the previous summary plus the new part of
the conversation. After each round, a fixed **reader** model sees **only the summary** and
answers short questions about the facts ("What is the latest arrival time?"). Because we built
the conversations ourselves (Step 3), we know the right answer to every question. Step 5 then
scores the summaries and the answers.

## 2. One compaction chain, step by step

A chain is one session × one model × one prompt × one replicate.

| Round | What the compactor sees | What comes out |
| --- | --- | --- |
| 1 | segment 1 (20K, 50K or 80K tokens) + the compaction prompt | summary 1 |
| 2 | summary 1 + segment 2 (15K tokens) + the prompt | summary 2 |
| 3 | summary 2 + segment 3 (15K tokens, filler only) + the prompt | summary 3 |

- The prompt always comes **last**, after the conversation. This is how the tools do it, and it
  also makes caching possible (Section 8).
- **Only the summary** goes into the next round and to the reader (pre-registration 6.3).
- Each chain is run **3 times** (3 replicates), because the same model can write a different
  summary each time.
- An empty, cut-off or strangely formatted summary is **kept and scored as it is**; it is never
  regenerated (pre-registration 10). This is why the output limit is generous (16,000 tokens).

## 3. The seven prompts

| Name | Where it comes from | Role |
| --- | --- | --- |
| `anthropic_api` | Anthropic API's documented default compaction prompt | production prompt 1 |
| `codex_cli` | OpenAI Codex CLI (open source) | production prompt 2 |
| `gemini_cli` | Google Gemini CLI (open source) | production prompt 3 |
| `generic` | ours: a plain "write a summary that will replace the history" | neutral baseline |
| `ledger` | ours: current state + change log + other context (draft v0; final version designed on development sessions in Step 6) | our method |
| `length_control` | `generic` + "be about N words long", N = the ledger summary's length | control |
| `instruction_only` | `generic` + "pay attention to changes" (no ledger structure) | exploratory |

Exact texts: `prompts/production/` (with `SOURCES.md` for versions and licenses) and
`prompts/ours/`.

**Why the Anthropic API prompt and not Claude Code's?** Claude Code is a closed program ("All
rights reserved"). Anthropic does not publish its compaction prompt; the copies online come from
leaked or decompiled builds. Using those would not be honest research practice, and the paper
could not publish the text. The Anthropic API prompt is Anthropic's own, published default for
the same job, so it represents Anthropic's approach openly.

## 4. Copying each tool's procedure

We copy each tool's **prompt and call procedure**, not only its prompt text:

- **Codex CLI:** the prompt is added as the last user message. In the next round, the summary
  starts with Codex's fixed "summary prefix" text, as in the real tool.
- **Gemini CLI:** the compression prompt is the *system* instruction. The model first writes a
  snapshot (with a "scratchpad", which is not removed), then a **second call** asks it to check
  and improve the snapshot; that second answer is the final summary (if it is empty, the first
  one is kept, as in the tool). In the next round the summary is a user turn followed by the
  fixed model reply "Got it. Thanks for the additional context!". The "later round" instruction
  is used only if the earlier summary contains a `<state_snapshot>` tag, exactly as the tool
  decides. So Gemini CLI cells cost about twice as much.
- **Anthropic API:** the prompt is added as the last user message; the summary replaces
  everything before it. (In the real API the summary sits in a special "compaction block";
  through OpenRouter we pass it as a normal message with a short label.)

**What we do not copy in the main design.** Codex also keeps the user's most recent messages
word for word (up to 20,000 tokens), and Gemini CLI keeps the newest 30% of the conversation.
The pre-registration fixes that the reader sees only the summary, so the main design measures
the *summary*. What the tools keep extra is studied in an exploratory condition (Section 7).

**Codex with GPT models.** With OpenAI's own models, the real Codex uses OpenAI's server-side
compaction, which returns an *encrypted* summary that nobody can read or score. We therefore use
Codex's open prompt with every model, including GPT. This is a limitation noted in the paper.

## 5. The models

**Grid (every prompt on every model):** each company's current fast model.

| Model | Price per 1M tokens (in / out) | Reasoning |
| --- | --- | --- |
| `anthropic/claude-haiku-5.5` | $0.10 / $0.50 | off |
| `openai/gpt-6-luna` | $0.10 / $0.50 | off |
| `google/gemini-3.8-flash` | $0.825 / $4.125 | low (cannot be turned off) |
| `deepseek/deepseek-v4.1-flash-1017` | $0.045 / $0.25 | off |
| `qwen/qwen4-35b-a3b` | $0.024 / $0.144 | off |

**Flagships (each with its own company's tool prompt):**

| Model | Prompt | Price (in / out) | Reasoning |
| --- | --- | --- | --- |
| `anthropic/claude-sonnet-5.5` | `anthropic_api` | $2 / $10 | low (cannot be turned off) |
| `openai/gpt-6.2-sol` (Codex's first-listed model) | `codex_cli` | $2 / $10 | low (cannot be turned off) |
| `google/gemini-3.1-pro-preview` (Gemini CLI's Pro model) | `gemini_cli` | $2 / $12 | low (cannot be turned off) |

Prices are from OpenRouter's model list of 2026-12-10 (`runs/models_snapshot_20261210.json`).

**Settings (pre-registration 6.2):** each model's default temperature (we send none), and
reasoning off, or at the lowest level where the model cannot turn it off.
`scripts/check_experiment.py` checks these settings against OpenRouter's list. Every request is
saved in full, so all settings are on record.

**Native pairings** (a tool's prompt on its own company's model) are inside the grid: Haiku +
Anthropic prompt, GPT-6 Luna + Codex prompt, Gemini 3.8 Flash + Gemini CLI prompt. The flagship
cells add the companies' top models on their own prompts.

## 6. The length-matched control

The ledger summary may simply be *longer*, and longer summaries may keep more facts. The control
checks this: the generic prompt is told to be about as long as the ledger summary of the **same
session, model, replicate and round** (within ±10% of its word count; at least 10 words, in
case a ledger summary failed). If the first answer misses
the range, we ask once to rewrite it to the right length, and keep whichever is closer. The
runner waits for each ledger summary before starting the matching control.

## 7. The reader

- **Model:** `z-ai/glm-5.3-flash` (GLM), at temperature 0. It is not from any compactor company
  and not from the filler model's company. Its reasoning cannot be turned off, so it runs at its
  lowest level.
- **What it sees** (pre-registration 6.3): its system prompt (which allows "I don't know"), the
  summary, a fixed reply ("Thanks, I have read the summary."), two fixed small-talk exchanges
  with no facts, then the questions. No conversation turn is shown, so the facts can only come
  from the summary.
- **Questions:** all questions of a round are asked in one call, in a fixed shuffled order, with
  answers in JSON. The pilot also asks them one per call on development sessions, to check that
  batching does not change the answers (pre-registration 6.3).
- **Baselines:** the reader with the **full conversation** (the best possible case; a fact the
  reader gets wrong even here is excluded in all conditions, pre-registration 10), and with
  **no summary** (guessing level).
- **Self-reading (H5, secondary):** after scoring, each compactor reads its own summaries, only
  for the questions whose fact the summary dropped (H5 is about exactly these).
- **Exploratory "tool-faithful retention":** for the Codex and Gemini CLI prompts, the reader
  also gets what the tool keeps word for word (Codex: recent user messages before the summary;
  Gemini CLI: the newest 30% after it). This shows how much the extra kept text rescues. For
  Gemini CLI it is an upper bound: the real tool summarizes only the older 70%, while our
  summary covers everything.

## 8. Caching: paying less for repeated input

In round 1, all prompts with the same layout send the same long beginning (system prompt +
segment 1) for a session and model; only the last message (the prompt) differs. Providers can
serve this repeated part from their cache at about 10% of the price. To make this work:

- the runner works through one session and one model at a time, sends **one** round-1 call
  first, and only then the others (so the cache is filled before it is needed);
- Anthropic models need an explicit cache mark, which we put on the last conversation message
  (only where the beginning will be sent again); the other providers cache automatically.

The small paid check (Section 11) measures how much is really served from cache.

## 9. Safety and records

- Every paid script first shows an estimate (`--dry-run`), needs a spending cap (`--max-usd`)
  and a typed `yes`.
- Every response is saved under `runs/cache/` before it is used, so nothing is paid twice and an
  interrupted run continues where it stopped.
- `runs/spend.jsonl` logs every call (model, provider, tokens, cost). Each run writes a manifest
  (`runs/experiment/manifests/`) with the date, git commit, prices, settings and totals.
- Failed calls are retried up to 3 times; a chain that still fails is logged in
  `runs/experiment/failures.jsonl` and reported (pre-registration 10). The run stops at once on
  key or credit problems, and after 10 failures.

## 10. Cost

Free estimate from the real sessions and today's prices (`scripts/estimate_experiment.py`),
for the **main run on the 96 test sessions**, including the reader, the judge (Step 5) and the
extras, assuming 80% of repeated input is served from cache:

| Plan | Total | If nothing is cached |
| --- | --- | --- |
| A. Full plan (5 grid models × 7 prompts + 3 flagships) | about $650 | about $830 |
| B. Full plan, Gemini 3.5 Flash-Lite in the grid | about $530 | about $660 |
| C. Budget plan (no flagship models) | about $350 | about $450 |
| D. Budget plan, Gemini 3.5 Flash-Lite in the grid | about $230 | about $280 |

The pilot on development sessions comes on top.

**This is much higher than my earlier rough figure** (about $350–400 for the full plan). The
reasons: (1) Gemini CLI's second check call doubles the cost of every Gemini CLI cell, and its
scratchpad makes its summaries longer; (2) the Gemini models, Sonnet and GPT-6.2 Sol cannot turn
reasoning off, and reasoning is billed as output; (3) the estimate now includes the reader, the
judge, the baselines and the exploratory items. The biggest costs are Gemini 3.8 Flash in the
grid (about $200) and the Gemini 3.1 Pro flagship (about $150).

Some assumptions are deliberately cautious (1,000 reasoning tokens per call at "low"; a judge
call for every reader answer). The small check and the pilot measure the real values, and the
plan is chosen after the pilot, as decided. Ways to bring the cost down, in the
pre-registered order (6.6): fewer flagships first; then the 80K length; then round 3. Two more
options that keep the design: a cheaper Gemini in the grid (plan B/D), and OpenRouter's **Batch
API**, which charges about half price but returns results later (usually minutes, up to a day);
using it would need extra code, so it is only worth it if a large plan is chosen.

## 11. How to run (on your laptop)

```
python scripts/check_experiment.py                         # free: checks the design
python scripts/estimate_experiment.py                      # free: cost of each plan
python scripts/run_compaction.py --preset smoke --dry-run  # free: estimate of the small check
python scripts/run_compaction.py --preset smoke --max-usd 1.50     # PAID (about $0.80)
python scripts/run_reader.py --sessions s006 --dry-run             # free
python scripts/run_reader.py --sessions s006 --max-usd 0.10        # PAID (about $0.02)
python scripts/run_reader.py --condition full_history --sessions s006 --max-usd 0.10  # PAID
```

The small check uses one short development session (s006), round 1 only, 2 replicates: every
grid model with the generic, ledger and Gemini CLI prompts, plus the three flagship pairings.
It checks that every model accepts our settings, that caching works, and gives the first real
numbers for summary length and reasoning tokens.

## 12. Limitations to report in the paper

- The Anthropic API prompt stands in for Claude Code, whose prompt is not public.
- Codex with GPT models really uses an encrypted server-side summary; we use Codex's open prompt.
- The main design scores the summary alone; what tools keep word for word is exploratory.
- The Anthropic API's summary is passed as a labelled message, not a native compaction block.
- Models change over time; exact model IDs, dates and prices are recorded for every run.

## 13. Files

| File | What it does |
| --- | --- |
| `configs/experiment.yaml` | all design settings |
| `src/stale/experiment.py` | builds each tool's messages, runs a chain, the reader, the baselines |
| `src/stale/runner.py` | schedules the runs (caching order, ledger → control), saves results |
| `src/stale/estimate.py` | the free cost estimate |
| `scripts/run_compaction.py` | paid: compaction runs |
| `scripts/run_reader.py` | paid: reader runs and baselines |
| `scripts/check_experiment.py` | free: checks the design against OpenRouter's model list |
| `scripts/estimate_experiment.py` | free: cost of each plan |
| `prompts/` | all prompt texts |
| `tests/test_experiment.py` | 17 offline tests with a fake provider |

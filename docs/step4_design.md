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

## 5. The models and the plan (version 1, chosen 2026-12-10)

**Core (every prompt, all 96 test sessions):** each company's current fast model.

| Model | Served by (fixed) | Tier | Price per 1M tokens (in / out) | Reasoning |
| --- | --- | --- | --- | --- |
| `anthropic/claude-haiku-5.5` | Anthropic | standard | $0.10 / $0.50 | off |
| `openai/gpt-6-luna` | OpenAI | Flex | $0.05 / $0.25 | off |
| `deepseek/deepseek-v4.1-flash-1017` | DeepInfra | Flex | $0.078 / $0.235 | off |
| `qwen/qwen4-35b-a3b` | Prime Intellect | Flex | $0.03 / $0.18 | off |

**Extension (16 test sessions):** Gemini 3.8 Flash on every prompt, and each company's top model
on its own tool's prompt.

| Model | Prompt | Served by (fixed) | Tier | Price (in / out) | Reasoning |
| --- | --- | --- | --- | --- | --- |
| `google/gemini-3.8-flash` | all 7 | Google AI Studio | Flex | $0.375 / $1.875 | low (cannot be off) |
| `anthropic/claude-sonnet-5.5` | Anthropic API | Anthropic | standard | $2 / $10 | low (cannot be off) |
| `openai/gpt-6.2-sol` (Codex's first-listed model) | Codex CLI | OpenAI | standard | $2 / $10 | low (cannot be off) |
| `google/gemini-3.1-pro-preview` (Gemini CLI's Pro model) | Gemini CLI | Google AI Studio | Flex | $1 / $6 | low (cannot be off) |

The 16 extension sessions were drawn at random (seed 20261210), one from each topic x length
cell plus one extra: s003, s012, s021, s031, s033, s043, s052, s059, s064, s078, s085, s090,
s091, s099, s107, s114. All 8 models use the same 16, so comparisons between them are fair.

**Why two groups:** the 4 core models are cheap, so they cover every test session and give the
main evidence. The extension models cost much more per call; on 16 sessions they still let us
compare companies and model sizes, with wider error bars.

**Fixed provider and "Flex" tier.** Each model is always sent to the same provider, so every
call is served the same way and caching works. Where a provider sells a "Flex" tier (the same
model in a lower-priority queue, about half price, slower answers), we use it. Each call records
the provider and tier that served it. `python scripts/check_experiment.py --endpoints` (free)
checks that every provider and tier exists.

**Settings (pre-registration 6.2):** each model's default temperature (we send none), and
reasoning off, or at the lowest level where the model cannot turn it off. Every request is saved
in full, so all settings are on record. The exploratory instruction-only prompt runs one
replicate; all other prompts run three.

**Native pairings** (a tool's prompt on its own company's model): Haiku + Anthropic prompt and
GPT-6 Luna + Codex prompt (core); Gemini 3.8 Flash + Gemini CLI prompt and the three flagship
pairings (extension).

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
- **Host:** all reader calls are normal calls on one fixed host, Together, so every answer comes
  from the same setup. Together and Z.ai (the model's maker) were compared on the full
  conversations of 5 development sessions (190 answers each): Together gave an old value once,
  Z.ai three times, at the same price. (OpenRouter's Batch API was tested and is not used: its
  cheap host refused every test batch.)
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
- **Exploratory "Gemini CLI first draft"** (your decision of 2026-12-11; pre-registration 13.2
  item 15): Gemini CLI writes a first draft, then a check call rewrites it. For every model run
  with the Gemini CLI prompt, the round-1 first draft is also judged and read, like the final
  summary. Comparing the two shows whether the check call fixes or damages revised facts (in
  the small check, Claude Haiku refused the check call). The drafts are written anyway, so only
  the reader and the judge cost extra: about $4 with Mistral Large as judge, about $2 with a
  cheaper judge.

### The AI judge (Step 5)

An AI model labels every summary (for every fact: current, stale, both, mixed up or dropped) and
every reader answer (right, old value, made up, "I don't know", hedged). It sees the true facts
of the session, not which model or prompt wrote the summary. Its family is not a compactor
family. It uses normal calls on one fixed host. The simple value matching of pre-registration 9.1 is
still computed, but only to flag disagreements for your hand check; it never sets a label. You
hand-label at least 200 items to confirm the judge is reliable (κ ≥ 0.70).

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

Free estimate (`python scripts/estimate_experiment.py`) for version 1, using the numbers measured
in the small checks (cache rates, Claude's token counts, Haiku's 5x long-prompt price, reasoning
tokens) and the prices of the fixed hosts and tiers. No Batch API.

| Part | Estimate |
| --- | --- |
| Summarizing, core (Haiku $31, GPT-6 Luna $11, DeepSeek $10, Qwen $5) | about $56 |
| Summarizing, extension (Gemini 3.8 Flash $13, Sonnet $11, GPT-6.2 Sol $8, Gemini 3.1 Pro $10) | about $42 |
| Reader on Together | about $14 |
| Baselines, retention reader (exploratory), self-reading for H5 | about $15 |
| Gemini CLI first drafts, round 1 (exploratory; reader and judge) | about $4 with Mistral Large; about $2 with a cheaper judge |
| AI judge on every item (normal calls) | about $69 with Mistral Large; less with a cheaper judge that passes Step 5 |
| Pilot (Step 6) | about $5 |
| Already spent (Steps 3–4) | about $2.93 |
| **Whole study** | **about $208 with Mistral Large as judge; about $155–180 with a cheaper judge** |

The judge's model is chosen in Step 5: it must agree with your blind hand labels (κ ≥ 0.70).
Several capable models outside the compactor families cost a fraction of Mistral Large.

## 11. How to run (on your laptop)

One command at a time; each paid command asks you to type `yes`.

```
python scripts\check_experiment.py --endpoints                      # free: providers and tiers
python scripts\estimate_experiment.py                               # free: cost of the plan
python scripts\run_compaction.py --preset tiers --max-usd 0.50      # PAID, about $0.33
python scripts\run_reader.py --out checks\reader_together --reader-provider together --condition full_history --sessions s006,s103,s036,s081,s070 --max-usd 0.25
```

The `tiers` check makes one call per model on its fixed provider and tier (session s006, round
1), plus one Claude Haiku call on the 80K development session s022 to see whether the long-prompt
price applies (it does). The reader command checks the reader host with the full
conversations of 5 development sessions.

The main run later (Step 7) is `python scripts\run_compaction.py --split test` followed by the
reader and the judge.

## 12. Limitations to report in the paper

- The Anthropic API prompt stands in for Claude Code, whose prompt is not public.
- Codex with GPT models really uses an encrypted server-side summary; we use Codex's open prompt.
- The main design scores the summary alone; what tools keep word for word is exploratory.
- The Anthropic API's summary is passed as a labelled message, not a native compaction block.
- Models change over time; exact model IDs, dates and prices are recorded for every run.
- The extension models run on 16 of the 96 test sessions, so their estimates are less precise.
- Some models are served in a cheaper Flex tier (same model, lower priority); the tier of every
  call is recorded.

## 13. Files

| File | What it does |
| --- | --- |
| `configs/experiment.yaml` | all design settings |
| `src/stale/experiment.py` | builds each tool's messages, runs a chain, the reader, the baselines |
| `src/stale/runner.py` | schedules the runs (caching order, ledger → control), saves results |
| `src/stale/estimate.py` | the free cost estimate |
| `scripts/run_compaction.py` | paid: compaction runs |
| `scripts/run_reader.py` | paid: reader runs and baselines |
| `src/stale/batch.py`, `scripts/check_batch.py` | Batch API code and test (tested, not used) |
| `scripts/check_experiment.py` | free: checks the design against OpenRouter's model list |
| `scripts/estimate_experiment.py` | free: cost of each plan |
| `prompts/` | all prompt texts |
| `tests/test_experiment.py` | 23 offline tests with a fake provider |

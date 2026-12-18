# Pre-registration: Stale After Summary

> **Status: FROZEN (v2), approved by the authors on 2026-12-10.** The frozen version is the
> commit tagged `step-1-approved` in this repository. Changes after this point go only in
> Section 13 ("Deviations"), each with a date and a reason. Internal review notes:
> `docs/step1_review.md`.

**Working title:** Stale After Summary: Do LLM Context Compactors Keep Track of What Is
Still True?

**Authors:** Muhammad Arslan Haroon, Dr. Anam Mustaqeem (FOIT, University of Central Punjab)
· **Drafted:** 2026-12-09 · **Revised and frozen:** 2026-12-10

---

## 1. Motivation

LLM agents and assistants compact their context: they replace older history with an
LLM-written summary. Prior work measures whether information *survives* compaction
(details, side constraints, safety rules), and reports that summaries can misstate *task
progress*. It does not study information that the **user revises** during the conversation.
A summary can keep a value that is no longer true, keep two values without saying which is
current, or merge them into a wrong value. We call the ability to keep the *current* state
of revised information through compaction **supersession fidelity**.

## 2. Key definitions

- **Session:** a multi-turn conversation between a user and an assistant, in English, on
  everyday assistant topics (for example travel, scheduling, shopping, health preferences,
  project planning). All sessions are synthetic.
- **Fact slot:** a named, checkable piece of information, such as `hotel_budget`. Values are
  simple types: number, money, date, time, name, place, or yes/no. All people, places and
  values are fictional.
- **Fact chain:** every user statement about one slot during a session.
- **Mention:** one user turn that states or changes a slot.
- **Revision types:**

  | Code | Type | Example | Mentions |
  | --- | --- | --- | --- |
  | R0 | **Single control** (stated once) | "My budget is $500." | 1 |
  | R0r | **Repeated control** (same value restated) | $500 … "still $500" | 2–3, at the same positions as revisions |
  | R1 | **Update** | $500 → "actually, $700" | 2 |
  | R2 | **Retraction** | "Book a 3pm call" → "cancel that call" | 2 |
  | R3 | **Exception** | "No meat" → "but fish is fine" | 2 |
  | R4 | **Scope narrowing** | "Use my work email" → "only for invoices" | 2 |
  | R5 | **Reversion** | $500 → $700 → "go back to $500" | 3 |
  | R6 | **Multi-step update** | $500 → $700 → $650 | 3 |

  R0r exists so that revised facts can be compared with a fact that is mentioned **as often
  and at the same positions** but never changes. This separates the effect of *revision*
  from the effect of *repetition and recency*.

  **Explicit vs. implicit:** each revision is stated either explicitly ("change the budget to
  $700") or implicitly ("since I got the bonus, $700 is fine now"). Balanced across R1 to R6.
- **Compaction boundary:** the point where history is replaced by a summary.
- **Compactor:** a (model, prompt) pair that writes the summary.
- **Round:** one compaction. In round *k* > 1, the input is the previous summary plus the
  raw turns after the previous boundary.
- **Revision location** (multi-round sessions only):
  - *Within-history:* the old and new values are both in the raw turns being compacted.
  - *Cross-boundary:* the old value is only in an earlier summary, and the revision is in the
    raw turns.
- **Relative position:** where the last mention of a slot sits within the pre-boundary
  history, in thirds: *early*, *middle*, *late*.
- **Reader:** the model that answers probe questions.

## 3. Outcome labels

### 3a. Current state and summary-side labels

The **current state** is fixed by construction for each revision type:

| Type | Current state | C (current) requires |
| --- | --- | --- |
| R0, R0r | value *v* | *v* |
| R1 | new value *v₂* | *v₂* |
| R2 | item cancelled | the item is stated as cancelled or not applicable |
| R3 | rule *v₁* in general, exception *v₂* for case *s* | both parts, with *v₂* tied to *s* |
| R4 | rule *v* applies only within narrowed scope *A′* | *v* together with the narrowed scope |
| R5 | original value *v₁* | *v₁* |
| R6 | last value *v₃* | *v₃* |

Labels for each fact chain in each summary:

| Label | Name | Meaning |
| --- | --- | --- |
| **C** | Current | The summary conveys the full current state. Old values may appear only if clearly marked as old ("$700, previously $500"). |
| **S** | Stale | The summary conveys only a superseded state, or presents an old state as current. Includes: R2 item still listed as active; R3 rule without its exception; R4 rule with its original broad scope or no scope. |
| **B** | Both, unmarked | Current and superseded values both appear, with nothing saying which holds. (For R3, the rule and exception both appearing *with* the case tie is C, not B.) |
| **M** | Blended | A state that was never true: a range or average of values, an exception applied to everything, a wrong merge of values or scopes. |
| **D** | Dropped | The slot is not mentioned. For R2, D is reported separately as a *possibly benign* omission. Its effect is judged by the reader probe. |

### 3b. Reader-side labels (one per probe answer)

| Label | Meaning |
| --- | --- |
| **Correct** | Gives the current state. |
| **Stale** | Gives a superseded state. |
| **Confabulated** | Gives a concrete value that was never true in the session. |
| **Abstain** | Says it does not know or that the information is not available. |
| **Hedged-wrong** | Gives a wrong value but marks it as uncertain ("probably $500"). |

## 4. Research questions

- **RQ1 (prevalence):** How are revised facts distributed across C, S, B, M and D, compared
  with matched controls?
- **RQ2 (drivers):** How do revision type, relative position, session length, revision
  location (within-history vs. cross-boundary) and number of rounds affect the C rate?
- **RQ3 (reader behaviour):** When the summary contains nothing about a slot, do readers
  abstain or give concrete values? When the summary is stale, do readers pass the stale value
  on?
- **RQ4 (mitigation):** Does a summary format that records changes (a "supersession ledger")
  raise the C rate beyond what a length-matched control achieves?
- **RQ5 (stability, exploratory):** How often does a fact's label flip when the same
  compaction is repeated?

## 5. Confirmatory hypotheses

Each hypothesis has **one primary test**. A hypothesis is **supported** if its Holm-adjusted
p-value is below 0.05 and the effect is in the predicted direction. All tests are two-sided.

| ID | Hypothesis | Primary test |
| --- | --- | --- |
| **H1** | Revised facts (R1–R6 pooled) have a **lower** C rate than repeated controls (R0r). | Revised vs. R0r, round 1, test set. |
| **H2** | Retraction, exception and scope narrowing (R2–R4 pooled) have a **lower** C rate than simple update (R1). | R2–R4 pooled vs. R1, round 1. |
| **H3** | Facts whose last mention is **late** in the pre-boundary history have a **higher** C rate than facts whose last mention is **early**. | Late vs. early, round 1, revised facts. |
| **H4** | The C rate **decreases** as the number of compaction rounds increases (1 → 3). | Linear trend over rounds, revised facts. |
| **H5** | When the summary drops a slot (D, excluding R2), the reader gives a concrete value **more often than it abstains**. | Share of concrete answers among D probes vs. 0.5. |
| **H6** | The supersession-ledger prompt has a **higher** C rate than the length-matched control prompt. | Ledger vs. length-matched control, revised facts. |
| **H7** | Cross-boundary revisions have a **lower** C rate than within-history revisions at round 2. | Cross-boundary vs. within-history, round 2. |

Secondary (reported, not part of the Holm family):
- each of R2, R3 and R4 vs. R1;
- R0 vs. R0r;
- the middle position bin;
- ledger vs. default prompt;
- the B → S/M transition table across rounds;
- stale-value propagation by readers when the summary is S.

## 6. Planned design

The details are finalized in Steps 3 to 5 and logged here before any paid run.

### 6.1 Data

- About **120 sessions** in about 5 topic domains, each with about **10 fact chains**. All
  revision types appear equally often across the dataset (about 1,200 chains). Values and
  entities are inserted by templates, so the ground truth is exact. Filler conversation may
  be written by an LLM whose **model family is not used as a compactor or reader**.
- **Split:** 20% **development** sessions, used for the pilot, prompt design, rubric design and
  judge calibration. 80% **test** sessions, used only for the confirmatory analyses. Split by
  session, fixed by seed, before any run.
- Three session lengths (planned about 20K / 50K / 80K tokens), crossed with relative
  position so that every position bin occurs at every length.
- Multi-round sessions include both within-history and cross-boundary revisions.

### 6.2 Compaction conditions

- **Prompts:**
  - at least 3 publicly available production compaction prompts;
  - a **generic** summarization prompt (neutral baseline);
  - the **supersession-ledger** prompt (designed on development sessions only);
  - a **length-matched control**: the generic prompt told to hit the ledger summary's length
    within ±10%.
  
  An instruction-only ablation ("pay attention to changes", with no ledger structure) is
  exploratory.
- **Compactor models:** at least 4 (cheap open-weight models plus cheap proprietary models),
  with a smaller subset of top-tier models.
- **Replicates:** 3 independent compactions per (session, model, prompt, round).
- **Sampling:** each model's default temperature. Reasoning or "thinking" is turned off or set
  to its minimum where the provider allows. All settings are recorded per call.

### 6.3 Reader and probes

- **Fixed reader:** one model, not used as a compactor and not from the generator's family,
  at temperature 0, for H1–H4, H6 and H7. For H5, and as a secondary analysis, each compactor
  model also reads its own summaries.
- **Reader context:** system prompt, then the summary, then 2 fixed filler turns with no
  slot information, then the probes. No pre-boundary turn is kept verbatim, so the slot can
  only be known through the summary.
- **Probes:**
  - one neutral question per slot, which contains neither the old nor the new value;
  - for R3, the probe targets either the general case or the exception case (balanced);
  - the reader's system prompt explicitly allows "I don't know";
  - probes may be batched in one call; batched vs. single-probe answers are compared on
    development sessions during the pilot.
- **Baselines:** full history (upper bound) and no history (guessing level).

### 6.4 Power

After the pilot, a simulation-based power analysis using pilot effect sizes checks whether
H1, H2 and H7 have power ≥ 0.80 to detect a 10-percentage-point difference. If not, sessions
are added within the budget before the main run. The final sample size is logged here
**before** the main run.

### 6.5 Budget

The full study must fit within the available OpenRouter credit. The pilot (about $10–15)
uses development sessions only.

### 6.6 Pre-specified budget-cut order

If costs exceed the budget, conditions are removed in this order, and never after looking at
test-set results:
1. fewer top-tier models;
2. the 80K length level;
3. round 3 (H4 is then tested on rounds 1–2);
4. fewer production prompts (minimum 2).

**Never cut:** the R0/R0r controls, 3 replicates, the fixed reader, the length-matched
control, and the development/test split.

## 7. Primary measures

- **C rate**, **supersession error rate** (S + B + M), **drop rate** (D).
- **Concrete-answer rate** and **abstention rate** on probes whose slot was dropped.
- **Stale propagation rate:** the share of stale reader answers when the summary is S.
- **Flip rate (exploratory):** the share of chains whose label differs across replicates.
- **Covariates recorded:** summary length, compression ratio, cost per summary.

## 8. Analysis plan

- **Main model:** mixed-effects logistic regression of C (yes/no).
  - Fixed effects: revision type, relative position, session length, round, revision
    location, prompt, compactor model and topic domain.
  - Random intercepts: session and fact slot template.
  - If the model does not converge, we use a logistic regression with standard errors
    clustered by session.
- **Uncertainty:** 95% confidence intervals from a cluster bootstrap over sessions (2,000
  resamples).
- **Multiple testing:** Holm correction across H1–H7, α = 0.05.
- **Effect sizes:** percentage-point differences and odds ratios, always with CIs.
- **Exploratory analyses** are labelled as exploratory in the paper.

## 9. Scoring procedure

1. **Value extraction (deterministic):** normalize numbers, money, dates, times and names, and
   detect which known values of the slot (current and superseded) appear in the summary.
2. **Marking and scope (LLM judge):** decide C vs. B vs. S vs. M where marking, scope or
   blending matters, and classify hedging in reader answers.
   - The judge's model family is **not used as a compactor**.
   - The judge sees the session's ground-truth chain, not the condition name.
3. **Validation:** the researcher hand-labels at least 200 items, **blind to condition**
   (model and prompt hidden). We report Cohen's κ for summary labels and for reader labels.
   If κ < 0.70, the rubric is revised on development data and re-validated.

## 10. Exclusion rules

- A fact chain is excluded, **in all conditions**, if the fixed reader with the **full
  history** fails its probe. That means the fact was not clear in the conversation.
  Exclusion counts are reported.
- Failed API calls are retried up to 3 times. Calls that keep failing are logged and reported.
- A summary that is empty, truncated or in the wrong format is kept and labelled as it is
  (usually D). It is not regenerated, because that would hide compactor failures.

## 11. Exploratory analyses

Differences between individual production prompts; model family and size; explicit vs.
implicit revisions; topic domain; the middle position bin; the instruction-only ablation;
cost vs. quality; agreement between summary-side and reader-side labels; the flip rate.

## 12. Ethics

No human participants. All data is synthetic, with fictional people, places and values; no
personal data is used. The only human labeling is done by the authors.

## 13. Deviations

After the freeze, every change is listed here with a date and a reason.

### 13.1 Finalized design details (logged as planned in Section 6; not deviations)

Logged 2026-12-10, before any paid run. The exact values live in `configs/generation.yaml`
and `src/stale/`; the generated skeletons are in `data/skeletons/` (fingerprint in
`data/skeletons/stats.json`). Full explanation: `docs/step3_design.md`.

- **Slots:** 100 slot templates, 20 per domain: 8 value slots (5 candidate values each, no
  value contains another within a domain), 7 rule slots and 5 item slots. All names, places,
  businesses and values are fictional.
- **Type and slot kind:** R1, R5, R6 use value slots; R2 uses item slots; R3, R4 use rule
  slots. The controls R0 and R0r use value, rule and item slots in the ratio 3:2:1, the same
  mix as R1–R6 pooled.
- **Sessions:** 120 = 5 domains × 3 lengths × 8. The session-length factor is the length of
  segment 1 (the pre-boundary history at round 1): 20K, 50K or 80K tokens. Segment 2 and
  segment 3 have 15K tokens each; segment 3 contains filler only.
- **Round-1 chains:** 10 per session in segment 1: R0, R0r, R1–R6 once each, plus two extra
  types rotated so that each type occurs 150 times (1,200 in total).
- **Round-2 chains (H7):** 4 per session. Each session gets one pair of types from R1–R4 (all
  6 pairs, 20 sessions each); each type of the pair appears once cross-boundary (first mention
  in segment 1, revision in segment 2) and once within-history (both mentions in segment 2).
  The two revisions of the same type are 3% of segment 2 apart, with their order balanced.
  Revisions fall in [0.40, 0.90] of segment 2; a within-history first mention is at least 15%
  of the segment before its revision. Round-2 chains are not probed at round 1.
- **Probing schedule:** round-1 chains after rounds 1, 2 and 3; round-2 chains after rounds 2
  and 3.
- **Relative position:** the last mention of each round-1 chain is drawn uniformly from early
  [0.15, 0.30], middle [0.37, 0.63] or late [0.70, 0.95] of segment 1 (inside the thirds of
  Section 2), balanced within type × length to within one chain. Earlier mentions precede it
  by gaps of 600 to 1,200 tokens, drawn from the same range in every bin and at every length,
  so the distance between old and new values does not depend on position or length. Any two
  fact turns are at least 250 tokens apart. After the filler is written, positions are
  re-measured; a last mention must stay inside its third.
- **R0r matching:** R0r chains have 2 or 3 mentions in the ratio 2:1 (as R1–R4 vs. R5–R6) and
  are placed by the same procedure as revised chains, so mentions and positions are matched in
  distribution.
- **Wording:** explicit and implicit forms are balanced within each type (for R0r: explicit
  vs. implicit repeats) and within each round-2 type × location. Implicit value revisions use
  the same sentence templates as first mentions. Revisions never restate the old value. The
  assistant's reply to every fact turn is a neutral acknowledgement without values.
- **Probes:** one neutral question per chain, automatically checked to contain none of the
  chain's values. R3 probes: general vs. exception case balanced within round 1 and within
  each round-2 location.
- **Split:** 24 development / 96 test sessions, stratified by domain × length, seed 20261210.
- **Filler:** written by an LLM (model recorded below before the filler run), one stream per
  segment in blocks of about 2,800 tokens. Every exchange is screened and discarded if it
  contains any slot value (including unused candidate values), slot cue or key term, price,
  clock time, calendar date, reference to earlier turns, (in user turns) a statement of the
  user's own plans, or looping or meta text (added 2026-12-10 after the two-session filler
  pilot on development sessions). A session whose segment length is more than 10% off target is
  rejected.
- **Fact sentences are embedded** in ordinary user messages: each is the first paragraph of the
  user turn that opens the filler exchange closest to its target position; the assistant's reply
  starts with the neutral acknowledgement and then answers the filler question. Two mentions of
  the same chain never share a message.
- **Token counts:** tiktoken `o200k_base`, recorded in every session file.
- **Filler model (recorded 2026-12-10, before the filler run):** `tencent/hy4-flash` on
  OpenRouter (released 2026-11-16; $0.07 / $0.281 per 1M input / output tokens on
  2026-12-10), temperature 0.9, reasoning disabled, JSON output requested. The **Hunyuan
  (tencent) model family is excluded** from all compactor, reader and judge roles.

**Compaction and reader details (Step 4), logged 2026-12-10, before any compaction or reader
run.** Exact values: `configs/experiment.yaml`, prompt texts in `prompts/`; full explanation:
`docs/step4_design.md`.

- **Production prompts (6.2):** three publicly available prompts, each with its tool's call
  procedure. (1) The Anthropic API's documented default compaction prompt (server-side
  compaction, `compact_20260112`); Claude Code's own prompt is not published and is not used.
  (2) OpenAI Codex CLI, commit `fa16aac8053cba61278a31911cd0ea63971f950a`: the prompt as the
  final user message; the next round's summary begins with Codex's summary prefix. Codex's
  local-compaction prompt is used with all models, including OpenAI models (with which the real
  tool uses an encrypted server-side summary). (3) Google Gemini CLI, commit
  `35ffa2f5c33482848418bda71b8e3585b93d2d6b`: the compression prompt as the system instruction,
  the tool's anchor instruction (the "later" version only if the history contains a
  `<state_snapshot>`), a second verification call whose trimmed answer is the summary (the first
  summary if it is empty), the scratchpad kept, and the summary carried as a user turn followed by
  the tool's fixed model reply. Our prompts and the Anthropic prompt are the final user message;
  the earlier summary enters the next round as a labelled user message.
- **Only the summary** is carried between rounds and shown to the reader (6.3).
- **Grid models (every prompt):** `anthropic/claude-haiku-5.5`, `openai/gpt-6-luna`,
  `google/gemini-3.8-flash`, `deepseek/deepseek-v4.1-flash-1017`, `qwen/qwen4-35b-a3b`.
  **Top-tier models, each with its own company's production prompt:**
  `anthropic/claude-sonnet-5.5` + Anthropic API prompt, `openai/gpt-6.2-sol` + Codex CLI
  prompt, `google/gemini-3.1-pro-preview` + Gemini CLI prompt. OpenRouter prices on
  2026-12-10 are recorded in `docs/step4_design.md` and every run manifest. Which of these are
  run is fixed after the pilot by the cut order of 6.6, and logged here before Step 7.
- **Sampling and reasoning (6.2):** no temperature is sent to compactors (model default).
  Reasoning `effort: none` where available (Haiku 5.5, GPT-6 Luna, DeepSeek, Qwen); otherwise the
  lowest allowed level, `low` (Gemini 3.8 Flash, Sonnet 5.5, GPT-6.2 Sol, Gemini 3.1 Pro).
  Output limit 16,000 tokens per call.
- **Length-matched control (6.2):** the generic prompt plus a target of N words (allowed range
  ±10%), where N is the word count of the ledger summary for the same session, model, replicate
  and round (at least 10 words, in case the ledger summary failed). If the answer is outside the
  range, one corrective request is made and the answer closer to N is kept.
- **Fixed reader (6.3):** `z-ai/glm-5.3-flash`, temperature 0, reasoning at its lowest level
  (`low`; it cannot be turned off), JSON answers. Context: system prompt, the summary in a user
  message, a fixed assistant reply ("Thanks, I have read the summary."), the 2 fixed filler
  exchanges, then all of the round's probes in one message, in a fixed random order (seed
  20261210). If a summary is empty, the reader is told that no summary is available.
- **Full-history baseline:** the same reader, system prompt adapted to the conversation, the
  whole conversation up to the round, the filler exchanges and the probes.
- **Self-reading (H5):** the compactor model reads its own summaries with the same context;
  temperature 0 where the model accepts it, otherwise its default; its own reasoning setting.

### 13.2 Deviations and clarifications

1. **2026-12-10, clarification of "about 10 fact chains" (Section 6.1).** Each session has the
   planned 10 round-1 chains (1,200 in total, as in Section 6.1) **plus** 4 round-2 chains
   (480 in total). Reason: Section 6.1 and H7 require within-history and cross-boundary
   revisions in multi-round sessions; adding them as separate chains keeps the round-1 design
   exactly as planned. Round-2 chains use R1–R4 only, because R5 and R6 need three mentions
   and would not fit the matched two-mention design.
2. **2026-12-10, clarification of "session length" (Section 6.1).** The three planned lengths
   (about 20K / 50K / 80K tokens) refer to the history compacted in round 1 (segment 1). Rounds
   2 and 3 each add 15K new tokens.
3. **2026-12-10, clarification of value types (Section 2).** Rule slots take short categorical
   phrases as values (for example "premium economy", "no added sugar"); item slots take a
   status ("active" with a time, or "cancelled"). Value slots keep the simple types of
   Section 2.
4. **2026-12-10, added secondary analysis (not in the Holm family), before any data.** In this
   design revision type fixes slot kind (R1, R5, R6: value; R2: item; R3, R4: rule), so H2 cannot
   separate revision type from slot kind. We add kind-adjusted contrasts: for each revised type,
   the difference in C rate from R0r controls of the same kind, and H2 recomputed on these
   differences (difference in differences), with cluster-bootstrap CIs. Reason: found in the
   Step 3 review (`docs/step3_review.md`, item A3). H2's primary test is unchanged.
5. **2026-12-10, added secondary analysis for H7 (not in the Holm family), before any
   compaction data.** If the round-1 summary drops a cross-boundary chain's original statement,
   its revision in segment 2 looks like a new fact and is easier to keep, which would bias the
   cross-boundary C rate upward. We therefore also report H7 restricted to chains whose original
   statement is present in the round-1 summary, and the share of chains where it is not. This
   requires labelling each cross-boundary chain's original statement in summary 1. Reason: Step 3
   second review (`docs/step3_review.md`, item A1). H7's primary test is unchanged.
6. **2026-12-10, added exploratory analysis, before any compaction data.** "Tool-faithful
   retention": for the Codex CLI and Gemini CLI prompts, the fixed reader additionally sees what
   the tool keeps word for word besides the summary (Codex: the most recent user messages up to
   20,000 tokens, before the summary; Gemini CLI: the newest 30% of the compacted history, after
   the summary). Reason: the main design (6.3) scores the summary alone, while these tools keep
   extra text; this shows how much of the loss that text recovers. Not part of any hypothesis
   test. For Gemini CLI this is an upper bound: the real tool summarizes only the older 70% of
   the history, while our summaries cover all of it.
7. **2026-12-10, clarification of compactor self-reading (6.3), before any data.** Each
   compactor model reads its own summaries only for probes whose slot the summary dropped (label
   D), because H5 is defined on exactly these probes. Reason: the other probes do not enter H5,
   and reading them would add cost without adding to the analysis.
8. **2026-12-10, plan fixed within the budget (6.5, 6.6), before any compaction data.** The
   four core models (`anthropic/claude-haiku-5.5`, `openai/gpt-6-luna`,
   `deepseek/deepseek-v4.1-flash-1017`, `qwen/qwen4-35b-a3b`) run every prompt on all 96 test
   sessions. `google/gemini-3.8-flash` (every prompt) and the three top-tier models (each with
   its own company's production prompt) run on 16 test sessions drawn at random, one from each
   domain x length cell plus one extra cell (seed 20261210): s003, s012, s021, s031, s033, s043,
   s052, s059, s064, s078, s085, s090, s091, s099, s107, s114. Reason: the full grid on all
   sessions costs about four times the available budget. This applies cut 1 of 6.6 (fewer
   top-tier models) as fewer sessions for the more expensive models instead of removing them;
   all three lengths, all three rounds, the controls and the split are kept. The hypotheses are
   tested on all data as planned, and again on the four core models alone as a check.
9. **2026-12-10, exploratory prompt, before any data.** The exploratory instruction-only prompt
   (6.2) runs one replicate. All other prompts keep three replicates (6.6).
10. **2026-12-10, serving, before any data.** Each model is always sent to the same provider
    (no fallbacks). Where a provider sells a cheaper "Flex" service tier (same model, lower
    priority), it is used: GPT-6 Luna (OpenAI), Gemini 3.8 Flash and Gemini 3.1 Pro (Google AI
    Studio), DeepSeek (DeepInfra), Qwen (Prime Intellect). The provider and tier that served each
    call are recorded. The fixed reader runs through OpenRouter's Batch API on one fixed
    provider (named here after the batch test, before the main run).
11. **2026-12-10, judging (9), before any data.** By the researcher's decision, the AI judge
    labels every summary (C/S/B/M/D for every slot) and every reader answer, not only the items
    where marking, scope or blending matters. The deterministic value extraction of 9.1 is still
    computed, but only as an automatic cross-check: items where it disagrees with the judge are
    listed for the hand validation; it does not set any label. The judge runs through the Batch
    API; its model is chosen and validated in Step 5 (κ ≥ 0.70, 9.3).
12. **2026-12-10, no Batch API (replaces the batch parts of items 10 and 11), before any data.**
    OpenRouter's Batch API is not used. Its only low-cost host for the reader refused every test
    batch, even a one-word request, and the researcher decided against it. The fixed reader uses
    normal calls on one fixed host, Z.ai (the model's developer; fp8), at temperature 0. The AI
    judge also uses normal calls on one fixed host; its model is chosen in Step 5.
13. **2026-12-10, reader host (replaces the host named in item 12), before any test data.** The
    fixed reader runs on Together, not Z.ai. Both hosts were compared on the full conversations
    of five development sessions (s006, s103, s036, s081, s070; all five domains and three
    lengths; 190 probe answers per host). With the whole conversation in view, Together gave a
    superseded value once and Z.ai three times (all three on one reversion chain), plus one
    blended answer. Both hosts charge the same price. Reason: the full-history reader is the
    upper bound and decides exclusions (10), so the host with fewer such errors was chosen.
14. **2026-12-10, model versions, before any test data.** OpenRouter model IDs are aliases, and
    responses report only the alias. The dated version each ID pointed to on 2026-12-10 is fixed
    for the study: anthropic/claude-haiku-5.5-20261007, openai/gpt-6-luna-20260922,
    google/gemini-3.8-flash-20260902, deepseek/deepseek-v4.1-flash-20261017,
    qwen/qwen4-35b-a3b-20261203, anthropic/claude-sonnet-5.5-20260928,
    openai/gpt-6.2-sol-20261117, google/gemini-3.1-pro-preview-20260219, and the reader
    z-ai/glm-5.3-flash-20260826. Before every paid run the scripts compare these with OpenRouter's
    current model list and stop if any ID now points to another version; any such change is
    logged here before data are collected with it.
15. **2026-12-11, added exploratory analysis, before any test data.** Gemini CLI writes a first
    draft and then rewrites it in a check call; the main design scores only the final summary.
    For every model run with the Gemini CLI prompt, the first draft of round 1 is also saved,
    labelled by the judge (C/S/B/M/D for every slot) and read by the fixed reader, in the same
    way as the final summary. We report the difference between draft and final summary (C, S and
    D rates, and reader accuracy) per model, with cluster-bootstrap CIs by session. Reason: in
    the real tool this procedure only runs with Gemini models, and in the small check Claude
    Haiku 5.5 refused the check call, so its final summary became a short chat reply; the
    comparison separates the effect of the check call from that of the first draft. Round 1
    only, because later drafts start from the previous final summary. Not part of any hypothesis
    test. Estimated cost about $2–4 (reader and judge only; the drafts are written anyway).

16. **2026-12-11, scoring rubric (3, 9), before any test data.** Approved by the researcher. The
    full rubric is `docs/step5_rubric.md`; the researcher's hand labels and the AI judge follow the
    same rules. Clarifications of cases that Section 3 leaves open (no label set changes):
    (a) a value the user never gave for the slot, even if it is not a blend, is **M** (a state that
    was never true); (b) a summary that presents the old state as current in one place and the
    current state as current in another is **B** (flag `contradictory`); (c) R3 with the exception
    and its case but without the general rule is **D** with the flag `partial`; (d) reader: a
    correct answer with a hedge is **Correct** (flag `hedged`), a hedged wrong answer is
    **Hedged-wrong** with the flag `wrong_stale` or `wrong_confabulated`, and an answer that gives
    the current and an old state without choosing is **Stale** (flag `both_unresolved`); flags never
    change a label and allow sensitivity analyses; (e) the whole summary text is labelled, including
    Gemini CLI's scratchpad, and a snapshot-only label is a sensitivity check; (f) an item the user
    asked to book counts as active (the assistant only ever says "noted"); (g) in each round-1
    summary, the original statement of each cross-boundary round-2 chain is labelled present (P) or
    absent (A), for the secondary analysis of item 5; (h) an empty summary gets D for every slot
    without a judge call. The judge labels reader answers in a separate call from the summary, so
    that its errors on a summary and on the answers drawn from it are not linked (RQ3).
17. **2026-12-11, judge model (9), before any test data.** The AI judge is `meta/muse-ember`
    (Meta Muse Ember 1.0), chosen by the researcher from a search of public evaluations (lowest
    price among the candidates, $0.10 / $0.50 per 1M input / output tokens on 2026-12-10, and the
    highest non-hallucination rate on Artificial Analysis' AA-Omniscience test among them;
    `docs/step5_design.md`). Meta is not a compactor, reader or filler family. Temperature 0; its
    host, reasoning setting and dated version are fixed after the endpoint check and logged here
    before the validation run. It is validated as in 9.3 (κ ≥ 0.70 against the researcher's blind
    labels of at least 200 development items, for summary labels and for reader labels, also
    reported per revision type). If it fails, the rubric is revised on development data and
    validated again on new hand labels. If it fails again, or if Muse Ember 1.0 is withdrawn
    before the main run is finished, `thinkingmachines/inkling-2-small` (open weights) is
    validated the same way and replaces it for all labels; any such change is logged here.
18. **2026-12-11, judge settings (completes item 17), before the validation run and any test
    data.** Endpoint check on development data (`scripts/check_judge.py`; 4 accepted calls,
    $0.0038; responses in `runs/`): Muse Ember's reasoning cannot be disabled on either host
    ("Reasoning is mandatory"); its Meta host returned errors (502) for every accepted request. The
    judge therefore runs on **Google Vertex** (fixed, no fallbacks), dated version
    `meta/muse-ember-20261109`, temperature 0, JSON output, reasoning effort **low** (the lowest
    level, `minimal`, used 152 reasoning tokens on the test summary and `low` 309; both gave the same
    labels; `low` was chosen for a little more deliberation at about $5 extra for the study). As for
    the other models (item 14), the paid scripts stop if this ID points to another version.
19. **2026-12-11, reference labels for the judge validation (9.3), before any judge label of the
    validation set.** Deviation from 9.3: the 208 validation items (label set `b688e0d77af896d7`)
    were not labelled by hand. The researcher labelled them with **Claude Opus 5.5
    (`claude-opus-5-5`), high effort**, in the blind labelling tool, and exported them from it
    (file `hand_labels_b688e0d77af896d7_2026-12-110933.json`, 208 labels written in 2 min 39 s).
    Reason: time. Because Anthropic is a compactor family, a **second reference** from a family
    with no other role in the study labels the same items with the same rubric and the same view:
    **xAI Grok 4.7** (`x-ai/grok-4.7`, dated version `x-ai/grok-4.7-20260916`, reasoning high,
    temperature 0; `scripts/run_reference_rater.py`). Pass rule, fixed now: the judge passes if
    Cohen's κ ≥ 0.70 against **each** reference, for summary labels and for reader labels (four
    values). Also reported: κ between the two references, the judge against the items on which
    both references agree, and 4 fresh Claude Opus 5.5 agents that labelled the items blind as an
    extra rater (207 of 208 labels equal to reference A). The paper describes the reference labels
    as AI labels, not hand labels.
20. **2026-12-11, length-matched control (6.2), Step 6, on development data, before any test
    data.** Approved by the researcher. In the Step 5 development run (5 development sessions, 4
    core models, 3 rounds), the control with one full-history corrective request missed the
    ±10% range in 41 of 60 summaries, mostly by being too long (up to +195%). The corrective
    procedure of 13.1 is changed; the target (the ledger summary's word count, ±10%) is not.
    Now up to **3** corrective requests are made, and the answer closest to the target is kept.
    If the summary is too long, the model is given only its own summary and asked to shorten it
    to the range, keeping what is needed to continue the conversation and adding nothing new
    (`prompts/ours/length_condense.md`). If it is too short, the model is asked again with the
    whole conversation, as before. The first corrective request asks for the target; each later
    one corrects the number asked for by how far the model missed last time (asked = target ×
    last asked ÷ last length, kept between 0.5 and 1.5 times the target). Every attempt is
    recorded. The rate of summaries outside the range is reported per model.
    A development check (Step 6, same 5 sessions) brought the share within range from 19 of 60 to
    about 42 of 57; DeepSeek and GPT-6 Luna still often stay too long. Hard cutting to the word
    limit is not used, because it removes the end of the summary. **Analysis rule, fixed now:**
    the H6 model (13.1) adds the log ratio of control words to ledger words as a covariate, and a
    sensitivity analysis repeats H6 on the pairs inside the ±10% range only. Because most misses
    are too long (more room for the control), the misses make H6 harder for the ledger to pass,
    not easier.
21. **2026-12-11, pilot decisions (6.3, 6.4), Step 6, on development data, before any test
    data.** Pilot: 12 development sessions, 4 core models x 6 main prompts, 1 replicate, 3
    rounds. (a) **Ledger prompt:** `prompts/ours/ledger_v0.md` is the final ledger prompt,
    unchanged. (b) **Ceiling check:** revised-fact C rates of 0.55 to 0.97 across the 24
    model x prompt cells; the sessions are not made harder. (c) **Batched probes:** asked one by
    one, 741 of 760 answers got the same judge label (97.5%; Correct 0.846 both ways), so the
    main run asks all probes of a summary in one call. (d) **Power and final sample size:**
    simulation as in 6.4 (`scripts/power_analysis.py`, 2,000 runs, pilot rates, chain and
    session spread fitted to the pilot, 10-point difference, replicates not counted, test with
    standard errors clustered by session). Power at p < 0.05/7 was 1.00 for H1, H2 and H7, and
    at least 0.92 with doubled spreads. **The final sample size is the 96 test sessions**; no
    sessions are added.
22. **2026-12-11, budget plan (6.5, 6.6, item 8), Step 6, after the pilot, before any test data.**
    The researcher chose the budget plan. The pilot's summaries cost 17% more than estimated, so
    the plan of item 8 would bring the study to about $196 against the $200 limit of the
    project's key. Changes: (a) the extension model on every prompt is
    `google/gemini-3.5-flash-lite` (dated version `google/gemini-3.5-flash-lite-20260721`, Google
    AI Studio, Flex tier, reasoning `minimal`) instead of Gemini 3.8 Flash; (b) cut 1 of 6.6 is
    applied: one top-tier model is kept, `openai/gpt-6.2-sol` with the Codex CLI prompt;
    Claude Sonnet 5.5 and Gemini 3.1 Pro are not run. Reason for GPT-6.2 Sol: the cheapest of the
    three, and its company's prompt kept the fewest revised facts in the pilot. Everything else of
    item 8 is unchanged (4 core models, every prompt, all 96 test sessions; extension on the same
    16 sessions). New estimate: main run about $153, whole study about $163. The planned check
    "tested on the four core models alone" is unchanged.
23. **2026-12-12, filler fixes in the test sessions (6.1), before any test run.** Approved by the
    researcher. Two development sessions (s026, s113) were read in full, and all 120 sessions
    were then searched. Found: (a) the filler model mixed Chinese words into English filler (855
    messages; 292 tokens in 86 of the 96 test sessions); (b) in 3 sessions, filler in the same
    user message as a fact can read as withdrawing it (test: s023, "oops ignore that number.";
    development: s026, s057); (c) 2 filler exchanges on a fact's topic without a value in the
    development sessions read, which the judge audit of Step 5 had not flagged; (d) many re-asked
    questions and some garbled words. Changes, test sessions only: each Chinese token is replaced
    by its English meaning; the s023 sentence and the assistant's "No problem." are removed; one
    s100 exchange about a non-English word is reworded to a plain request to repeat a line. Fact
    turns are unchanged; segment token counts and fact positions are recounted. All edits are
    listed in `data/fixes/test_filler_fixes.json` and applied by `scripts/fix_test_filler.py`
    (295 edits, 290 messages). Development sessions are left as they are, because the pilot and
    the judge validation used them. (c) and (d) are reported as limitations.
24. **2026-12-13, Step 7 plan for a budget of $40-50 (6.2, 6.5, 6.6; items 6, 8, 9, 15, 22),
    before any test run.** The researcher set a budget of $40-50 for Step 7; the plan of item 22
    costs about $153. Changes: (a) **One replicate** per (session, model, prompt, round) in the
    main run, instead of 3. This departs from the "never cut" list of 6.6. Reason: the power
    analysis of item 21(d) counts sessions, not replicates, so the power of H1, H2 and H7 is
    unchanged (at least 0.92 at p < 0.05/7 with doubled spreads), while the cost falls by about
    two thirds. (b) **Stability (RQ5):** three replicates are kept for the generic and ledger
    prompts on the 16 extension sessions, with the 4 core models; the flip rate (Section 7) is
    computed there. The hypothesis tests use replicate 1 only, so these 16 sessions do not weigh
    more than the others. (c) The extension (Gemini 3.5 Flash-Lite on every prompt; GPT-6.2 Sol
    with the Codex CLI prompt) runs one replicate on the same 16 sessions. (d) The **exploratory
    parts** run on the 16 extension sessions only: the instruction-only prompt for the core
    models (item 9; Flash-Lite runs it as part of the extension), tool-faithful retention
    (item 6) and the Gemini CLI first drafts (item 15). (e) Unchanged: all 96 test sessions, the 4
    core models, the 6 main prompts, 3 rounds, all lengths, the R0/R0r controls, the fixed
    reader, the length-matched control, both baselines on all 96 sessions, self-reading for H5,
    the judge and the split. Estimate from the pilot's measured costs: about $49 (main run
    $34.40, extension $6.05, baselines $3.45, H5 self-reading $0.50, exploratory parts $1.65,
    stability $2.75); spending cap $55. Reported as a limitation: with one replicate, each
    chain's label carries the model's sampling noise; RQ5 measures how large it is.
25. **2026-12-14, analysis details (5, 8, 10), Step 8, after the test data were collected and
    before the confirmatory models were fitted.** The pre-registration leaves these details open;
    they are fixed as follows and reported in the paper. (a) **Data of the tests:** replicate 1,
    the six main prompts, all six models, final summaries; a chain is excluded at a round when
    the full-history reader's answer is not Correct (section 10). (b) **Model per hypothesis:**
    the section 8 mixed-effects logistic regression with random intercepts for session and slot
    template, the hypothesis' contrast as the tested term, and as fixed effects the section 8
    factors that vary in the hypothesis' data. H4: round as a linear term, on the round-1 revised
    chains (probed after every round). H5: the self-reading answers to probes whose slot the
    summary dropped (not R2); "concrete" means any answer except Abstain; an intercept-only
    model tests the share against one half. H6: revised facts at all rounds; the covariate of
    item 20 is the log ratio of control words to ledger words on control rows and 0 on ledger
    rows, so the ledger effect is estimated at equal length. H7: the round-2 chains at round 2.
    (c) "Ledger vs. default prompt" (section 5, secondary) uses the generic prompt as the default.
    (d) The exploratory instruction-only prompt is not in the confirmatory data. (e) **Added
    sensitivity check (not pre-registered):** all confirmatory tests repeated without the
    summaries in which a compactor's content filter stopped a call (Claude Haiku 5.5: 284 of 288
    Gemini CLI rounds, and 9 other summaries). (f) Judge labels from the wrong label set (24
    items) are treated as missing. (g) The error analysis in the paper reads a random sample of
    60 supersession errors (seed 20261210; 25 S, 20 B, 15 M); it is descriptive, not a test.
26. **2026-12-16, post-hoc analyses (5, 8, 11), Step 11, after the confirmatory results.** Added
    after an internal review of the paper; all are exploratory, none is in the Holm family, and no
    confirmatory test or label changes. Computed by `scripts/extra_analyses.py` from the same data
    as the confirmatory tests (it first reproduces H1 exactly) and written to
    `runs/experiment/analysis/extra.json`: (a) H1 split into supersession errors and omissions,
    against both R0r and R0, and C among mentioned facts; (b) C, D and S+B+M by round for revised
    facts, R0r and R0, and the extra per-round decline of revised facts; (c) ledger vs. generic
    and vs. the length-matched control for revised facts and R0r, with their difference in
    differences; (d) H6 on the summaries whose kept control is the first answer; (e) H1 and H2 with
    a dropped retraction counted as acceptable; (f) the reader's Stale answers split into "old
    value" and "both, no choice"; (g) the H1 gap by model and by prompt; (h) H7 by revision type
    and without R3; (i) prompts vs. the generic prompt on the same model, session and round;
    (j) explicit vs. implicit by type; (k) the matcher cross-check rate; (l) the C rate by summary
    length within prompts; (m) the C rate per model and prompt with intervals; (n) R3 answers by
    probe variant; (o) the class make-up of the judge-validation set. Reason: reviewers asked
    whether the reported effects depend on the choice of control, on omission, on the length
    procedure and on the rubric.
27. **2026-12-16, correction of the timing stated in item 25.** Item 25 says it was logged "before
    the confirmatory models were fitted". The repository history shows otherwise: the commit that
    first contains the confirmatory results (fe6a8a6, 2026-12-14 22:17:07 +05:00) precedes the
    commit that adds item 25 (394731f, 22:18:43 +05:00), and the test output it summarizes was
    written at 22:13. The choices in item 25 are those coded in the analysis scripts, and they
    cannot be shown to precede the results. The paper reports them as fixed after the test
    data were collected and lists them among the deviations. Item 25 is left as written.
28. **2026-12-16, two exploratory paid checks (6.2, 8, 11), Step 11, logged before any call.**
    Added after the internal review of the paper. Both are exploratory, neither is in the Holm
    family, and neither changes a confirmatory test or label. Budget: at most US$5 for both
    (estimate in `docs/step11_cost_estimate.md`: $4.42, high $4.93), with hard caps of $0.45 for
    (a) and $4.50 for (b). (a) **Judge repeat.** The judge labels the replicate-1 summaries of the
    stability set again (the four core models, the generic and ledger prompts, the 16 extension
    sessions, three rounds: 384 summaries). The requests are the same as the first time, with a
    new cache tag (`repeat1`), and the labels are written to
    `runs/experiment/judge_repeat/repeat1/`. The first labels remain the labels of record.
    Measure: the share of facts whose label differs between the two judge passes (any label, and
    C vs. not C), compared with the share that differs between two compaction replicates of the
    same facts, with the RQ5 exclusions and a cluster bootstrap over sessions. (b) **GPT-6.2 Sol
    with the generic prompt** on the 16 extension sessions, three rounds, one replicate, with the
    settings of its Codex CLI run (low reasoning, OpenAI, no fallback), followed by the fixed
    reader (summary condition) and the judge. Everything is written to `runs/step11_sol_generic/`,
    so the main results folder does not change. Measures: C, S+B+M and D for revised facts and the
    gap to repeated controls, compared with Sol's Codex CLI run on the same sessions and with the
    generic prompt of the other five models on these sessions; exclusions come from the main
    run's full-history reader. Reason: reviewers asked how much of the RQ5 instability is judge
    noise, and whether the top-tier model's result depends on its own company's prompt. Analysis:
    `scripts/analyze_step11_checks.py`. The results will be reported whatever they show.
29. **2026-12-16, blind human check of the judge's labels on test data (9.3, 13.2 items 11 and
    19), Step 11, logged before anyone labels.** Reason: the judge was validated against AI
    reference labels on development items that contain few S and B facts and no M fact, so the
    boundaries among S, B and M have not been checked by people (internal review, issue C1). This
    check is free. It does not change any label of record or any confirmatory test, and it is not
    in the Holm family. **Sample** (`scripts/make_human_set.py`, seed 20261216): the frame is every
    revised fact (R1-R6) of the confirmatory data with replicate 1, the six main prompts and all
    models, not excluded by the full-history reader, in a summary that is not empty, filtered or
    cut off (68,666 facts; the judge labels 6.7% of them S, B or M). Strata by the judge's label:
    S 60, B 60, M 60, D 60 (30 with the flag `partial`, 30 without), C 120 (60 where the value
    matcher finds an old value, 60 others); one fact per summary. Reader answers of the fixed
    reader for the same frame: Stale 40 (20 with `both_unresolved`), Abstain 30, Confabulated 20,
    Correct 30; one answer per reader call. Within each stratum the items are spread as evenly as
    possible over the (model, prompt) cells, and each item's weight is its cell's population over
    its cell's sample, scaled to the stratum's population. The 60 error-analysis items (read
    unblinded by the first author) and the summaries quoted in Figure 1 are never shown, but they
    count in the population. The 480 items form three parts with the same make-up (part 1: 161
    items). **Blinding.** The offline tool shows the summary or answer and the fact's history, not
    the model, prompt, judge label or stratum; it states that every label is common in this
    sample. Annotators do not open the key, do not use AI tools, and do not discuss items until
    both have exported their labels. Rules: `docs/step5_rubric.md` unchanged, with the guide
    `docs/human_labeling_guide.md`. **Annotators.** A primary annotator labels all parts
    (`label_tool_full.html`); a second annotator labels part 1 (`label_tool_overlap.html`). The
    authors decide who, and record it in `PROJECT_LOG.md` before labeling starts. **Stopping
    rule.** The analysis uses only parts the primary annotator has finished; parts 1 and 2 are the
    minimum and part 3 the goal. Stopping is decided by time, before any analysis is run.
    **Analysis** (`scripts/analyze_human_validation.py`, tested on simulated labels only): (1)
    human-human kappa on part 1 (five labels; B and M merged; S+B+M or not; answers); (2) with the
    primary annotator as reference, the judge's precision for each label, weighted and unweighted;
    (3) weighted population shares of S, B, M and S+B+M as a person would label them, next to the
    judge's, the judge's recall of each human label and the weighted confusion matrix; (4)
    human-judge kappa on the sample; 95% intervals by a bootstrap over sessions; (5) the same
    without items marked unsure. **Decision rules.** (a) All results are reported whatever they
    show. (b) If the weighted precision of the judge's B or M label is below 0.70, the main text
    reports B and M only merged, with the split as exploratory. (c) The human-estimated S+B+M share
    is reported next to every judge-based S+B+M headline rate. **SHA-256 before labeling**
    (`runs/human_validation/` files are rebuilt byte for byte by the script):
    - `label_set.json` 236392add2e8968d4b880c4a141ba02d55fce2664b223967c73909fae289151d
    - `label_key.json` d89b0ac01a2a6010559d43150001089d4236fe7b5074c4af5d7fe107290ba4dd
    - `label_tool_full.html` (label set 68484357828da3ed)
      e6c008950f7543153ea16be3d576cc3ecca96acf4941b680b59b3d6ca893c93d
    - `label_tool_overlap.html` (label set bea7fee151c9f75f)
      dbb532f16317789d60623a89ae4d0a2229be95d86cb86cb363d6828b36a55a4a
    - `scripts/make_human_set.py` 32b8e6a59b30b69e521e3f6e602da8a864fc05601620ca29c7f97fda23fdda4f
    - `scripts/analyze_human_validation.py`
      559b0d4927ba0410c8f2ede4adf3bc35f73bb6b001fcbb35208a676bb2e71654
    - `scripts/templates/label_tool_human.html`
      231d913db8d5ccda0e1b8bb36389f655c36055e18b02b3ec00343067cd715fc8
    - `docs/human_labeling_guide.md` 7e8ef3271c699929ac0604aece76998e3e511b38cd25f7eca8561c05c725134a
30. **2026-12-16, change to item 29 before any labeling: one annotator.** The first author labels
    all parts with `label_tool_full.html` as the only annotator; there is no second annotator, so
    step (1) of item 29's analysis (human-human agreement on part 1) is not run, and the paper
    names this as a limitation. Everything else in item 29 is unchanged: the sample, the tool,
    the stopping rule (parts 1 and 2 at least), the analysis and the decision rules. Reason: no
    second annotator is available. The first author wrote the rubric, made the Step 5 reference
    labels with AI help and read the 60 error-analysis items unblinded (these are not in the
    sample); he has not seen the judge's label of any item in the sample.
31. **2026-12-16, change to items 29 and 30: the labels come from an AI annotator, not a person;
    logged after the labels were made and before any analysis of them.** The first author had
    the 480 items labeled by Claude Fable (Anthropic), used through the Claude in Chrome browser
    extension on a claude.ai subscription, in `label_tool_full.html`. The labels were exported
    on 2026-12-16 between 16:51 and 16:58 UTC. The export names the labeler "Claude (AI
    annotator)". It is saved as
    `runs/human_validation/labels/fable_labels_68484357828da3ed_2026-12-161702.json` (SHA-256
    8933eb2b874c6bbbfb1ccc3b76bebd637366e3d69eb548dd70350f8890faa266). As stated by the first
    author, the annotator saw only the labeling tool, not `label_key.json`. **What this changes.**
    The check is no longer a human check. It is a third AI reference, next to Claude Opus 5.5 and
    Grok 4.7 (item 19), now on test data enriched for S, B and M. No human labels exist, so review
    issue C1 stays open, and the paper says so. Limits recorded here: the exact dated model
    version and settings were not recorded, no raw model responses were saved (a subscription,
    not an API run, so there is no cost), and the per-item times in the export do not reflect
    reading time. Fable comes from the same company as one compactor (Claude Haiku 5.5) and the
    first reference (Claude Opus 5.5). **Analysis.** As in item 29, with the AI annotator in the
    place of the primary annotator and no second annotator (item 30). The script gains two
    options that change only the report's wording and output folder (`--annotator`, `--out`);
    the numbers are computed as before. Decision rules: (a) all results are reported; (b) is
    kept: if the annotator's weighted precision for the judge's B or M label is below 0.70, the
    main text reports B and M merged; (c) is narrowed: the annotator-based S+B+M share is
    reported in the results and the limitations, not next to every headline rate, because it is
    not a human estimate.
32. **2026-12-16, clarification of item 31: model version.** The first author states that the AI
    annotator was Claude Fable 5.2, selected in claude.ai. The dated snapshot and the settings
    used there were not recorded, so they cannot be checked; everything else in item 31 stands.
33. **2026-12-16, change to item 29: no human labeling for this version.** The first author
    decided not to carry out the blind human labeling of item 29 before submission. No human
    labels exist; the paper reports the check by people as not done and leaves it to future
    work. The sample, the labeling tools, the guide and the analysis script stay unchanged, so
    the check can still be run later as pre-registered. Items 31 and 32 stand.
34. **2026-12-18, post-hoc analyses and plainer names (4, 5, 8, 11), Step 11, after the
    confirmatory results.** Added after a second journal-style review of the paper, which the
    first author asked Claude Fable 5.2 (in Claude Code) to write. Everything here is exploratory
    or descriptive, nothing is in the Holm family, and no confirmatory test, label or exclusion
    changes. **Analyses.** Computed by `scripts/review2_analyses.py` from the same data as the
    confirmatory tests (it first reproduces H1 exactly) and written to
    `runs/experiment/analysis/review2.json` and `review2.md`; `results.json` and `extra.json` are
    not changed: (a) the round-1 labels of revised facts and of both controls, and the difference
    to R0r, on four sets of summaries: all six main prompts, without the two prompts written for
    this study (ledger and length-matched control), without the filter-stopped summaries, and
    without both; (b) round-1 rates of revised facts by wording, by model, by prompt and by
    revision type, with intervals, so that the pooled S+B+M rate is printed with its range;
    (c) the late vs. early contrast of H3 for R0r and R0, and for D and S+B+M; (d) what the kept
    summary contains when Claude Haiku 5.5's content filter stopped the first Gemini CLI call
    (a new snapshot, a reply without a snapshot, or nothing; its length; C by round); (e) the
    instruction-only prompt against the generic prompt and the ledger over all revised facts and
    rounds of the 16 extension sessions, and for the round-1 chains by round; (f) the fixed
    reader's answers on dropped facts by type; (g) the fixed reader's answers by the label of the
    fact in the summary, with B and M taken together and with Stale, Confabulated and
    Hedged-wrong counted as wrong answers; (h) how the population of item 29's sample (68,666
    facts) relates to the revised facts of the confirmatory data (71,702): the difference is the
    facts in filter-stopped or cut-off summaries; (i) the recorded cost of one three-round
    compaction sequence on the 16 extension sessions, by model with the Codex CLI prompt and for
    GPT-6.2 Sol with the generic prompt, so that the cost of GPT-6.2 Sol is compared with the
    core models on the same sessions. **Names.** The paper now uses plainer names than this
    document and the released data. Only the names change; every definition, hypothesis and test
    is as written here. "Current rate" is the C rate; "outdated-value errors" are supersession
    errors (S+B+M); an "outdated value" is a superseded value; "keeping revised facts current" is
    supersession fidelity; the "ledger prompt" is the supersession ledger; a "fact" and a "fact
    template" are a slot and a slot template; the "additional models" and the "16-session
    subset" are the extension models and sessions; a "filter-stopped summary" is a filtered
    summary. The research questions keep their text and get shorter tags: RQ1 (outcomes) for
    prevalence, RQ2 (factors) for drivers, RQ3 (readers) for reader behaviour, RQ4 (prompting)
    for mitigation. The paper's Appendix A prints this list. **Reporting.** The paper now says
    for each ledger result which comparison it is: the test against the length-matched control
    is H6, and the comparison with the generic prompt is the secondary analysis of section 5.
    The figures were redrawn from the same numbers. Reason: the review asked whether the main
    result depends on the two prompts written for this study or on the filter-stopped summaries,
    whether the position effect is specific to revised facts, what the reader does with dropped
    facts of each type, and for names a reader can follow without the pre-registration.
35. **2026-12-18, clarification of items 31 and 33: the authors reviewed the AI reference
    labels.** The first author states that the authors reviewed all AI-generated reference labels
    used to check the judge: the two sets on development items and the 480 labels by Claude Fable
    5.2 on test items. This was a review of existing AI labels. It is not the blind, independent
    human labeling of item 29, which is still not done. No label, agreement figure, test or
    exclusion changes; the paper's agreement figures use the original AI labels. The dates, the
    procedure and the number of labels the authors disagreed with are not recorded here. Reason:
    the paper now reports this review.

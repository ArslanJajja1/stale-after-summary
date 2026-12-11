# Step 5: scoring and judge validation (design notes)

Started 2026-12-11 on branch `step-5`. This file explains what was built and what still needs the
researcher's decision. The rules themselves are in `docs/step5_rubric.md`.

## Researcher's decisions so far (2026-12-11)

- Use a **cheaper judge** than Mistral Large, if one passes the validation.
- **Option A for hand labels:** the researcher labels at least 200 items blind; Claude does
  everything else and labels the same items as an extra rater (reported only as extra evidence,
  never as the validation).

- **Judge: Meta Muse Ember** (researcher's choice after the web search below). The 7 rubric
  clarifications are approved and logged in PREREGISTRATION 13.2 items 16 to 18 (rubric, judge
  model, judge settings). Inkling 2 Small is the logged backup.

## Items 1 to 3 (built, no cost)

### 1. Rubric and judge prompts

- `docs/step5_rubric.md`: the one set of rules for the researcher and the judge.
- `prompts/judge/summary_system.md`: labels C/S/B/M/D for every chain probed after the round, plus
  P/A for the original statement of the 2 cross-boundary round-2 chains in round-1 summaries
  (needed for the H7 secondary analysis, pre-registration 13.2 item 5).
- `prompts/judge/reader_system.md`: labels Correct/Stale/Confabulated/Abstain/Hedged-wrong.
- `src/stale/judge.py`: builds the requests (one per summary, one per reader round), reads and
  checks the JSON labels, and skips the call for an empty summary (all D, as pre-registration 10
  requires). The judge sees each fact's true history, but never the model or the prompt.

**Clarifications that need the researcher's OK** (then logged in PREREGISTRATION 13.2 before any
test data; none changes a hypothesis or a label set):

1. A wrong value that is not a blend (the user never gave it) counts as **M**, "a state that was
   never true".
2. A summary that contradicts itself (old value as current in one place, new value as current in
   another) counts as **B**.
3. R3 with the exception but without the general rule: **D** with the flag `partial`.
4. Reader: a correct answer with a hedge is **Correct** (flag `hedged`); a hedged wrong answer
   carries the flag `wrong_stale` or `wrong_confabulated`; current and old given without a choice
   is **Stale** with the flag `both_unresolved`.
5. The whole summary text is labelled, including Gemini CLI's scratchpad; a snapshot-only label is
   a sensitivity check.
6. "Noted" bookings count as active (the assistant never confirms a booking).
7. The judge selection rule (below), fixed before any candidate sees hand-labelled items.

### 2. Value matcher (cross-check only)

`src/stale/scoring.py` finds each chain's known values in a text. Numbers, money, times and dates
are normalised ($1,050 = 1050 dollars; 10:25 pm = 22:25; March 3 = 3rd of March), and a value
inside a longer one is ignored ("economy" inside "premium economy"). Rule and item slots are
matched by their content words. It never sets a label; it lists items where its finding conflicts
with the judge's label, and those go to the hand check.

Tried on the 18 smoke-check summaries of s006 (development data): it already finds a real error.
Claude Haiku 5.5's ledger summary says "Latest arrival time: 9:50 pm", the intermediate value of a
reversion (current: 10:25 pm), so that chain should be labelled S. Qwen's generic summary drops the
same chain (D).

Tests: `tests/test_scoring.py` (39 tests). All 129 offline tests pass.

### 3. Judge shortlist (updated after a web search, 2026-12-11)

Rules: not a compactor family (Anthropic, OpenAI, Google, DeepSeek, Qwen), not the reader (Z.ai),
not the filler (Tencent); cheap; JSON output.

Public evidence from Artificial Analysis (independent tests). "Intelligence" is its overall index;
"Non-hallucination" is the share of questions where the model does not invent an answer it does
not know, which matters most for a judge.

| Model | Intelligence | Non-hallucination | Long-context reading | OpenRouter price (in / out per 1M) | Judge cost, whole study* |
| --- | --- | --- | --- | --- | --- |
| **Meta Muse Ember** | 36 | 82.6% | not tested | $0.10 / $0.50 | about $32 |
| **Inkling 2 Small** (Thinking Machines, open weights) | 31 | 73.3% | 83.3% | $0.15 / $0.50 | about $41 |
| MiMo V2.6 Flash (Xiaomi) | 27 | 47.8% | 74.3% | $0.14 / $0.28 | about $32 |
| MiniMax M3.1 Flash | 29 | **6.3%** | 79.7% | $0.15 / $0.60 | about $44 |
| Mistral Small 4 (reasoning) | 4 | 33.5% | 49.7% | $0.15 / $0.60 | about $44 |
| Mistral Large 3 (deprecated) | n/a (IFBench 36%) | n/a | 36.0% | $0.50 / $1.50 | about $130 |

\* `python scripts/estimate_judge.py`, without reasoning tokens. The study needs 24,480 summary
calls (about 3,600 tokens in) and 38,352 reader calls (about 2,000 tokens in).

**Finalists: Muse Ember and Inkling 2 Small.** They have the best evidence of not inventing things,
at the lowest prices. Dropped: MiniMax M3.1 Flash (invents answers 94% of the time when it does not
know; an independent test called it the most likely to invent facts), Mistral Small 4 (very low
scores), Mistral Large 3 (deprecated, weak instruction following, four times the cost), MiMo V2.6
Flash (cheap, but invents answers half the time and is slow).

**Points to watch:**
- *Muse Ember is closed and already replaced.* Artificial Analysis marks it deprecated after Muse
  Ember 1.1 (2026-12-08; score 41, non-hallucination 75.8%). On 2026-12-10 OpenRouter offered 1.1
  only as a free, rate-limited version, not suitable for the study. If Meta retires Ember 1.0 before
  the main run, the judge would change, and nobody could rerun it later.
- *Inkling 2 Small has open weights* (Apache 2.0) and about 10 hosts, so it can be rerun for years.
  One Prime Intellect listing is $0.075 / $0.25 (about $20 for the study); the endpoint check will
  show what that offer is.
- *Both reason by default*, and the pages do not say whether reasoning can be lowered or turned off.
  Each 500 reasoning tokens per call would add about $16. The endpoint check and the validation run
  measure this.
- *Benchmarks are not our task.* No public test measures this kind of labelling, so the final choice
  rests on agreement with the researcher's hand labels. Testing both finalists on the same items
  costs only cents.

**Budget.** Without the judge, the study costs about $137 (main run, pilot and the $2.93 already
spent). With either finalist, about $170 to $180 (key limit $200), plus any reasoning tokens.

**Selection rule (fixed now, before any candidate sees hand-labelled items).** Both finalists label
the same items. Among those with Cohen's κ ≥ 0.70 for summary labels and for reader labels, the one
with the lowest measured study cost (reasoning tokens included) is chosen. If the two differ by less
than $5, the open-weight model (Inkling 2 Small) is chosen. Every candidate's κ is reported, overall
and per revision type. If none passes, the rubric is revised on development data and validated again
on new hand labels.

Sources: artificialanalysis.ai model pages (muse-ember, muse-ember-1-1, inkling-2-small,
mimo-v2-6-flash, minimax-m3-1-flash, mistral-small-4, mistral-large-3); openrouter.ai model pages;
vals.ai (Inkling 2 Small); dev.meta.ai blog (Muse Ember); miraflow.ai and aimlapi.com reviews
(MiniMax M3.1 Flash).

## Endpoint check (2026-12-11, `scripts/check_judge.py`, $0.0038)

- OpenRouter **is reachable** from Claude's session on the researcher's laptop (unlike the earlier
  sandboxes), so small runs can be started from here with the researcher's OK.
- Muse Ember is served by Meta and by Google Vertex, both at $0.10 / $0.50 per 1M tokens. Dated
  version: `meta/muse-ember-20261109`; OpenRouter lists no retirement date.
- **Reasoning cannot be turned off** on either host ("Reasoning is mandatory for this endpoint").
- The **Meta host returned errors (502)** for every request it accepted, with and without JSON mode
  and temperature. **Google Vertex works**: fixed as the judge's host.
- One real summary from the small check (Qwen with the Gemini CLI prompt, s006), which gives two
  reversions in their intermediate value: at reasoning `minimal` (152 reasoning tokens), `low`
  (309) and the default (2,870), the judge gave the same 12 labels, and all 8 that Claude had
  checked by hand were right (both stale reversions S, the cancelled tour C, both original
  statements P). Its evidence quotes were exact. The reader call (10 answers) also worked and
  marked the two stale answers Stale.
- Chosen: reasoning `low`. Measured cost per call about $0.0007 (summary) and $0.0005 (reader).
- **Judge cost for the whole study about $42; whole study about $177** (key limit $200;
  `python scripts/estimate_experiment.py`).

## Labelling set (step 4, built 2026-12-11, free)

`python scripts/make_label_set.py` (seed 20261211) writes to `runs/judge_validation/labelling/`:
`label_tool.html` (the tool), `label_set.json` (the blind items) and `label_key.json` (where each
item comes from; not to be opened before the labelling is finished). Label set fingerprint
`b688e0d77af896d7`.

- **208 items:** 128 summary items (32 summaries x 4 facts) and 80 reader answers.
- **Summaries:** 28 from the Step 5 development run, 7 per core model, 4 or 5 per prompt, 9 to 10
  per round, spread over the 5 sessions; 4 from the small check's replicate-2 files for Gemini 3.8
  Flash, Claude Sonnet 5.5, GPT-6.2 Sol and Gemini 3.1 Pro (replicate-1 files were read while the
  rubric was written, so they are not used).
- **Facts per type:** R0 12, R0r 12, R1 16, R2 16, R3 16, R4 16, R5 15, R6 14, original statements
  11.
- **Reader answers:** 9 per type from the development run (at most one per reader call; 17 to 19
  per core model), plus 2 from each extension model.
- **Enrichment:** in each summary, 2 facts come from those where the value matcher sees an old
  value, an unclear match or nothing, and 2 are random. Reader answers: 5 per type from answers
  where the matcher does not find just the expected state, 4 at random. Without this, almost all
  items would be C or Correct and κ could not be estimated well.
- **Blinding:** the tool shows exactly what the judge sees (summary, the user's statements, current
  and old states), never the model or the prompt. Coloured highlights of the slot's usual
  wordings are a search aid only.
- **Tool check:** an in-page test in headless Microsoft Edge passed 23 of 23 checks (keyboard
  labelling, autosave in the browser, navigation, flags, all 112 pages render, no errors).

### Validation analysis (fixed now, before any label exists)

1. The researcher labels all 208 items in the tool and exports the file.
2. Claude labels the same items as the extra rater, before seeing the judge's or the researcher's
   labels.
3. The judge (Muse Ember, settings of PREREGISTRATION 13.2 item 18) labels the same items: one call
   per summary with all its probed facts (as in the main run; only the sampled facts are scored),
   one call per reader round.
4. **Primary:** Cohen's κ between the researcher and the judge, separately for summary labels
   (C/S/B/M/D; original statements P/A are counted as a separate small table) and for reader labels
   (5 classes). Pass: κ ≥ 0.70 for both (pre-registration 9.3). 95% CIs from a bootstrap over
   summaries (summary items) or reader calls (reader items).
5. **Secondary, reported:** κ on the random half alone; raw agreement and κ per revision type and
   per model; confusion matrices; agreement on the collapsed outcome used by the hypotheses (C vs
   not C; Correct vs not); researcher vs Claude (extra rater only); items marked unsure; items the
   value matcher flags.
6. Disagreements are listed for discussion. If κ < 0.70, the rubric or the judge prompt is revised
   on these development items and validated again on a new hand-labelled set (pre-registration
   9.3); the first result is reported too.

### Reference labels (2026-12-11, PREREGISTRATION 13.2 item 19)

The researcher labelled the 208 items with **Claude Opus 5.5 (high effort)** in the labelling
tool, not by hand, and exported them (`hand_labels_b688e0d77af896d7_2026-12-110933.json`; the
file name is the tool's default). These are **reference A**. Because Anthropic is a compactor
family, **xAI Grok 4.7** labels the same items as **reference B** (`scripts/run_reference_rater.py`:
the full rubric, the same view as the tool, one call per summary page and one per 10 answers,
reasoning high). Pass rule, fixed before any judge label: κ ≥ 0.70 against each reference, for
summary and for reader labels.

Extra rater: 4 fresh Claude Opus 5.5 agents (`claude-opus-5-5`) labelled the items blind, each
reading only the rubric and its 52 items
(`runs/judge_validation/labelling/claude_extra_rater_b688e0d77af896d7.json`). They agree with
reference A on 207 of 208 labels (κ 0.97 for summary labels, 1.00 for reader labels): the same
model gives the same labels, which says nothing about a second family.

Scripts: `scripts/run_judge_validation.py` (judge calls exactly as in the main run: one per summary
with all its probed facts, one per reader round; version guard of item 18),
`scripts/analyze_judge_validation.py` (κ, bootstrap CIs, per type and per model, disagreements),
`src/stale/agreement.py` (tests in `tests/test_agreement.py`).

## What comes next

4. ~~Connection and endpoint check.~~ Done (above).
5. ~~Development summaries and reader answers to label.~~ Done 2026-12-11: 360 summaries ($1.0787)
   and 4,560 reader answers ($0.1649) on s103, s048, s081, s036, s022 (4 core models x 6 main
   prompts, 1 replicate, 3 rounds), in `runs/judge_validation/`. Finding for Step 6: the
   length-matched control missed its ±10% target in 41 of 60 summaries.
6. ~~Reference labels.~~ Done: AI labels (Claude Opus 5.5 via the tool; Grok 4.7), item 19.
7. ~~Judge and extra rater on the same items.~~ Done: Muse Ember $0.0658, Grok 4.7 $0.8532.
8. ~~κ overall and per revision type.~~ Done: Muse Ember passes (κ 0.94 / 0.89 summary, 0.89 /
   0.81 reader, against Claude / Grok). Report:
   `runs/judge_validation/validation/meta__muse-ember_b688e0d77af896d7.md`.
9. ~~Judge audit of the development filler.~~ Done: 1 harmless flag in 2.2M tokens; planted
   statements caught 6 of 6 ($0.2640 in total).
10. ~~Paper: scoring paragraph and judge appendix.~~ Done; PDF compiled (14 pages).

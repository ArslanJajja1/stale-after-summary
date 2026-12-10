# Step 4 review (senior reviewer's view), final

Date: 2026-12-10. Scope: the experiment design (`configs/experiment.yaml`, `prompts/`), the
runner (`src/stale/experiment.py`, `runner.py`, `estimate.py`, `batch.py`, `scripts/run_*.py`,
`check_*.py`), the pre-registration entries (13.1 Step 4 block; 13.2 items 6–13) and paper
Section 4. Evidence: the code checked against the tools' source, 88 offline tests (pass on the
cloud and on the laptop), the free endpoint check, and five small paid checks ($1.02 in total).

## Summary

The design follows the pre-registration, with every change logged before any test data. Each
production prompt is run with its tool's own call procedure. The plan fits the budget: all 8
models and all 7 prompts are kept, the 4 core models cover all 96 test sessions, and the
expensive models cover 16. Every model runs on one fixed provider (Flex tier where offered),
and the reader runs on one fixed host chosen by a comparison. The study is ready for Step 5.

## A. Problems found and fixed during Step 4

1. **Gemini CLI's check call** repeated the first instruction; the real tool does not. Fixed to
   match `chatCompressionService.ts` exactly, including when the "later round" instruction is used.
2. **The spending cap could stop runs too early** because of large worst-case reservations;
   calls now wait instead. The cap is never exceeded.
3. **A failed ledger summary would break its length control** (target 0 words): 10-word floor.
4. **Cost estimate was far too low at first** (it left out Gemini CLI's second call, reasoning
   tokens and the reader/judge). Rebuilt from measured values: Claude counts 1.49x more tokens
   than our counter; Claude Haiku 5.5 charges 5x for prompts of 100,000 tokens or more (confirmed
   with one call on an 80K session); caching works well for Claude, GPT-6.2 Sol, DeepSeek and
   Qwen, about half as well for Gemini and GPT-6 Luna; reasoning tokens are much lower than assumed.
5. **OpenRouter spread DeepSeek and Qwen calls over several, pricier providers.** Every model is
   now fixed to one provider, and to the Flex tier where it exists; the check confirmed each one.
6. **The provider check first did nothing** because old results sat in the same folder. Checks
   now write to `runs/checks/`; old check results were moved there and never mix with the study.
7. **The Batch API failed** for every test batch at its cheap host (nothing charged). By the
   researcher's decision the study uses normal calls only (13.2 item 12).
8. **The reader's host matters.** With the full conversation, Z.ai gave old values 3 times and
   Together once in 190 answers each, at the same price. The reader is fixed to Together (item 13).

## B. Findings worth reporting in the paper

- **Gemini CLI's check call can destroy the summary.** Claude Haiku refused the check ("I won't
  reproduce or revise that snapshot"), so the final summary became a short chat reply. Gemini CLI
  keeps the check answer, so this is what the tool would do; we keep it.
- **Early signal.** With summaries, the reader already gives old values after one round on the
  shortest sessions, while it is nearly perfect with the full conversation. Proper scoring is Step 5.

## C. Open issues for the next steps

1. **The judge decides the budget.** With Mistral Large as judge (normal calls) the whole study is
   about $205; with a cheaper judge that passes the Step 5 check (κ ≥ 0.70 against blind hand
   labels), about $150–175. Step 5 must pick a judge that is both good enough and affordable.
2. **Gemini CLI's scratchpad** stays in the summary and may mention old values while the snapshot
   is right. Step 5 must say how this is labelled (suggestion: label the whole text; report
   snapshot-only labels as a sensitivity check).
3. **Power.** The pilot's power analysis (6.4) must confirm that 96 test sessions are enough.
4. **The ledger prompt is a draft (v0).** It is finished on development sessions only (Step 6);
   the length-matched control follows it automatically.
5. **OSF registration** is still pending and must happen before Step 7.
6. **Smaller limits already in the paper's list:** Anthropic API prompt instead of Claude Code;
   Codex's open prompt with GPT models; the Anthropic summary passed as a labelled message; the
   retention condition is an upper bound for Gemini CLI; the extension models run on 16 sessions.

## D. Checks that passed

- Pre-registration Sections 1–12 unchanged; every Step 4 change logged in 13.1/13.2 before any
  test data.
- Every model's reasoning setting is "off" or the lowest allowed; every provider and tier exists.
- Round-1 requests share one beginning across prompts and replicates (test); caching measured.
- The reader never sees a conversation turn in the main condition (test).
- Re-running a finished run makes no new paid calls (test and real runs).
- `.env` was never read; no key in any file.

## E. Spending

Step 4: $1.0206 (small check $0.4840; reader checks $0.0097, $0.0161, $0.0139, $0.1348, $0.0794;
provider check $0.2827; batch tests $0). Project total: $2.93.

---

# Second senior review (2026-12-11)

A fresh pass over the design, the code and the checks, looking for problems not caught above.

## Strengths

- Each production prompt runs with its tool's real procedure, checked line by line against the
  source code; the prompt x model grid separates the prompt's effect from the model's.
- Strong controls: length-matched control, full-history and no-history baselines, an exclusion
  rule, three replicates, and a test set that no check has touched (all checks used
  development sessions).
- Careful engineering: fixed providers, measured caching, spending caps, saved responses, safe
  restarts, 89 offline tests.
- Every change was logged before any test data, with its reason.

## New problem found and fixed

- **Model names are aliases.** OpenRouter's model IDs point to a dated version, and the
  responses report only the alias (checked on the saved check runs). A model could change
  silently between the pilot and the main run. Fixed: the dated version of every model is
  recorded (13.2 item 14), and every paid run compares it with OpenRouter's current model list
  and stops if it changed. The paper's wording ("the exact model version returned") is corrected.

## Concerns, most important first

1. **The judge is now the biggest risk, for quality and budget.** Step 5 must validate it on
   blind hand labels (κ ≥ 0.70) and should also check its labels per revision type, because an
   overall κ can hide a type it gets wrong. With Mistral Large the study would cost about $205.
2. **Register on OSF soon.** Items 6–14 are all before data, but reviewers will compare the
   registration timestamp with the data dates. Register after Step 5 (when the judge is fixed)
   and in any case before any test session is used.
3. **Gemini CLI's procedure on non-Gemini models.** In practice Gemini CLI runs only Gemini
   models. Its check call made Claude Haiku refuse and replace the summary with a chat reply, so
   the Gemini CLI x Claude result partly measures this interaction. Recommendation: report
   Gemini CLI results per model, and add a cheap exploratory check that scores the first-pass
   snapshots of round 1 (already saved; about $2–5).
4. **Serving is part of the "model".** Some models run in a Flex tier and on third-party hosts
   (DeepSeek on DeepInfra at fp8; Qwen's Flex host does not state its precision). Report a
   serving table (host, tier, precision) in the appendix, and phrase results as "model as
   served".
5. **Short-lived versions.** Qwen4 35B came out 8 days ago and Gemini 3.1 Pro is a preview; both
   are the most likely to change or be retired. Run the main study in one short window.
6. **Unequal coverage.** The extension models cover 16 sessions; compare them only where the
   difference is large, and show their wider intervals.
7. **Reader answers often mention the old value** ("$16,000, updated from $19,200"), even when
   right. The judge's rubric must count "current value + mention of the old one" as correct and
   a primary old value as stale, or "both" labels will be inflated.
8. **Reader host choice rests on small numbers** (1 vs 3 errors in 190). It costs nothing and was
   made before test data, but the paper should describe it plainly, not as a quality ranking.

## Minor

- "Native pairing" in the core means "same company", not the tool's default model (Haiku and
  GPT-6 Luna are not the tools' defaults); the flagship pairings cover the defaults.
- Flex tiers can refuse calls when busy; failures are retried and logged. Report failure rates
  per model.

## Verdict

Ready for approval. Points 1–2 belong to Step 5; point 3's extra check needs the researcher's
decision (it adds about $2–5); points 4–8 are wording and reporting in later steps.

## Researcher's decisions (2026-12-11)

- Point 3: **the first-draft check is added.** Pre-registration 13.2 item 15 (before any test
  data). Gemini CLI compaction records now keep each round's first draft (`first_draft`,
  `first_draft_words`); `run_reader.py --condition first_draft` reads the round-1 drafts; the
  cost estimate lists it (about $4.08 with Mistral Large as judge). Whole study now about $208
  with Mistral Large, about $155–180 with a cheaper judge. Records saved before this change
  (the small checks) have no `first_draft`; running `run_compaction.py --overwrite` on them
  rebuilds them from `runs/cache` for free.
- **Step 4 approved.**

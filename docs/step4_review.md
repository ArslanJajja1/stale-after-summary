# Step 4 review (senior reviewer's view)

Date: 2026-12-10. Scope: the experiment design (`configs/experiment.yaml`, `prompts/`), the
runner (`src/stale/experiment.py`, `runner.py`, `estimate.py`, `scripts/run_*.py`), the
pre-registration entries (Section 13.1, Step 4 block; 13.2 items 6–7) and paper Section 4.
Checked: the code against the tools' source, the settings against OpenRouter's model list
(`scripts/check_experiment.py` passes), and 72 offline tests (all pass).

## Summary

The design follows the pre-registration and copies each tool's procedure closely. The code is
safe to run: every paid call is capped, cached and logged. **The main problem is cost:** the full
plan is about twice the available credit. Nothing paid has been run in Step 4.

## A. Problems found and fixed in this review

1. **Gemini CLI's check call was not exact.** Our second call repeated the first instruction;
   the real tool sends the history, the first snapshot as a model turn, then the check
   (`chatCompressionService.ts`, lines 770–799). Fixed and tested.
2. **Gemini CLI's "later round" instruction.** The tool chooses it only when the history contains
   a `<state_snapshot>`; we had used it in every later round. Fixed and tested.
3. **The spending cap could stop a run too early.** Each call reserves its worst case (16,000
   output tokens, up to $0.19 for Gemini 3.1 Pro). With many calls in parallel, the reservations
   alone could hit the cap while real spending was far below it. Calls now wait for running calls
   to finish; the cap is still never exceeded. Tested.
4. **A failed ledger summary would break its length control** (a target of 0 words). The target
   now has a floor of 10 words; logged in the pre-registration.
5. **Wasted cache fees for Anthropic.** Anthropic charges 25% extra to write to its cache. Cache
   marks are now placed only where the same beginning is sent again (round 1, and Gemini CLI's
   check call).
6. **Hidden failure modes would go unnoticed.** Each run now reports empty summaries, cut-off
   summaries, leftover `<think>` text and missed length targets, with average summary length and
   reasoning tokens per model.

## B. Open issues

1. **Budget (most important).** Free estimate for the main run on the 96 test sessions, with the
   reader, judge and extras: full plan about **$650** ($830 if caching fails), budget plan without
   flagships about $350, budget plan with Gemini 3.5 Flash-Lite about $230. Available credit is
   about $340. My earlier rough figure for the full plan ($350–400) was too low: it left out
   Gemini CLI's second call, the reasoning tokens of models that cannot turn reasoning off, and
   the reader, judge and extras. Realistic choices after the pilot: (a) add credit; (b) follow the
   pre-registered cut order (fewer flagships first); (c) swap Gemini 3.8 Flash for Flash-Lite in
   the grid; (d) use OpenRouter's Batch API (about half price, results later), which needs extra
   code. The plan must be fixed and logged before Step 7.
2. **Unknown sizes.** Reasoning tokens at "low" (assumed 1,000 per call), Gemini CLI summary
   length (assumed 3,500 tokens) and the cache hit rate (assumed 80%) drive the estimate. The
   small paid check measures all three.
3. **Caching through OpenRouter may not hit.** OpenRouter can send calls for one model to
   different providers, and each provider has its own cache. The small check measures this per
   model; if hits are low, plan C or D becomes the realistic choice.
4. **Two model turns in a row.** Gemini CLI's check call sends the last conversation reply and
   the first snapshot as two separate model turns, as the tool does. Some providers may refuse
   this; the small check runs the Gemini CLI prompt on every grid model to find out.
5. **Gemini CLI's scratchpad stays in the summary.** It may mention old values while the
   snapshot itself is right. Step 5 must decide how this is labelled. My suggestion: label the
   whole text (it is what the next turn sees), and report snapshot-only labels as a sensitivity
   analysis.
6. **Power.** If the pilot's power analysis (6.4) asks for more sessions, the budget cannot
   cover them under plan A.
7. **Smaller validity limits, already in the paper's list:** Anthropic API prompt instead of
   Claude Code; Codex's open prompt with GPT models; the Anthropic summary passed as a labelled
   message rather than a native compaction block; for Gemini CLI, the retention condition is an
   upper bound.

## C. Checks that passed

- Pre-registration Sections 1–12 unchanged; Step 4 details logged in 13.1 before any run.
- Every model's reasoning setting is "off" or the lowest allowed (checked against OpenRouter).
- The reader and judge candidates are not from a compactor family or the filler's family.
- Round-1 requests share one beginning across all shared-layout prompts and replicates (test).
- The reader never sees a conversation turn in the main condition (test).
- Re-running a finished run makes no new paid calls (test).
- `.env` was never read; no key in any file.

## D. Before Step 5

- Run the small check (about $0.80; command in `docs/step4_design.md`, Section 11), after your
  approval, and paste the output here.
- OSF registration is still pending; it must be done before Step 7.

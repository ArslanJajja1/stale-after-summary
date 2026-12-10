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

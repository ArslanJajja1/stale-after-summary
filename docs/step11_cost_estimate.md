# Step 11: cost estimate for the two optional paid checks

**Date:** 16 December 2026. **Limit set by the researcher:** US$5 extra in total.

The estimate comes from `python scripts/estimate_step11_checks.py`. The script is free and only
reads saved runs. It uses what the same kind of calls actually cost on 13 and 14 December, not list
prices. The scripts re-check the price list before any paid call.

| Check | What it buys | Calls | Central | High |
|---|---|---|---|---|
| A. Judge repeat | Separates judge noise from compactor noise in the stability result (RQ5, review minor item 16) | 386 judge calls | $0.32 | $0.40 |
| B. GPT-6.2 Sol with the generic prompt | Tests whether the top-tier model's near-perfect result holds beyond its own company's prompt (review C2) | 48 compaction + 48 reader + 96 judge calls | $4.11 | $4.54 |
| **Both** | | | **$4.42** | **$4.93** |

## How each number was made

**A.**
- The judge labels again the replicate-1 summaries of the stability set. That set is four core
  models × generic and ledger prompts × 16 sessions × 3 rounds, or 384 summaries. One of them is
  empty and needs no call, and 386 calls were made the first time.
- Those exact calls cost $0.318 then.
- The high figure adds 25% for longer judge reasoning and retries.
- A new cache tag is needed, so that the saved answers are not simply returned for free.

**B.**
- Sol's Codex CLI run on the same 16 sessions is the base: 48 calls, $3.630. Its recorded costs
  match $2.00/M prompt + $0.50/M cache write + $10/M completion exactly.
- The switch to the generic prompt is estimated from the five models that ran both prompts on
  these sessions:
  - prompt tokens change by 0–15%;
  - completion tokens grow 1.0 to 4.2 times, because generic summaries are longer;
  - "central" uses the median ratio and "high" the largest.
- Compaction is most of the cost: $4.02 central, $4.44 high. Most of that is round 1, because its
  input is about 52,000 tokens per session.
- The reader and the judge add about $0.09–0.10.

## Safety margins for the run

- Run A first, with a hard cap of `--max-usd 0.45`.
- Then run B with a hard cap of `--max-usd 4.50`. The client sets aside each call's worst case
  (listed price, generous token count, full output limit) before paying for it. So the cap cannot
  be overshot, though it may stop a run slightly early.
- The worst case for both is $4.95.
- If B reaches its cap, the sessions it finished are kept. Sessions it did not finish are reported
  as such.

## Free work needed before either run

1. Pre-registration: add a dated deviation item (28) that describes both checks as exploratory,
   before any call.
2. A: give `run_judge.py` a repeat option, with its own output folder and cache tag. Add a small
   analysis that compares the two judge passes, label by label.
3. B: add one exploratory cell (Sol × generic, 16 extension sessions) to `configs/experiment.yaml`.
   Then run the existing compaction, reader and judge scripts on that cell only. Add the result to
   `extra.json` with intervals.
4. A dry run of each (`--dry-run`, free) to confirm the call counts above.

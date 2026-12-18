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

## Spending caps

Each step has its own hard cap, and the caps add up to exactly $5.00:

| Step | Cap | Expected |
|---|---|---|
| A. Judge repeat | $0.45 | $0.32 |
| B1. Sol compaction | $4.35 | $3.6–4.4 |
| B2. Reader | $0.08 | about $0.03 |
| B3. Judge on summaries and answers | $0.12 | about $0.07 |

The client sets aside each call's worst case (listed price, generous token count, full output
limit) before paying for it, so a cap cannot be overshot, though it may stop a step slightly early.
Every paid step also asks you to type `yes`.

If B1 stops at its cap, the sessions it finished are kept, and B2 and B3 run on those. Rerunning
the same command later finishes the rest without paying twice, but only with a new approval,
because it would go past $5.

## Free preparation (done 2026-12-16)

1. `PREREGISTRATION.md` item 28 logs both checks before any call.
2. `scripts/run_judge.py` has a new `--repeat TAG` option, which labels again under a new cache
   tag and writes to `runs/experiment/judge_repeat/TAG/`. It also has `--models`, `--sessions` and
   `--replicates` filters. Without `--repeat` the calls are unchanged, so earlier commands still
   use the cache. Tests were added.
3. B needs no config change. The compaction, reader and judge scripts run Sol × generic through
   their filters into `runs/step11_sol_generic/`, so `runs/experiment` and `results.json` stay
   unchanged.
4. `scripts/analyze_step11_checks.py` (free) computes both results. Before using any new data, it
   reproduces the paper's RQ5 flip rate (22.7%) and Sol's Codex CLI numbers (98.3%; gap
   −1.8 [−4.7, 0.0]). On copies of existing labels it returned 0 difference, as it should.
5. Dry runs, which sent and spent nothing:
   - A: 128 files, 383 calls, about $0.32;
   - B1: 48 calls, about $3.62–4.05;
   - B2 and B3, tried on a temporary copy of Sol's summaries: 48 reader calls (about $0.02) and
     48 + 48 judge calls.

## How to run (PowerShell, in the project folder, on branch `step-11`)

```powershell
.venv\Scripts\Activate.ps1
$ext  = "s003,s012,s021,s031,s033,s043,s052,s059,s064,s078,s085,s090,s091,s099,s107,s114"
$core = "anthropic/claude-haiku-5.5,openai/gpt-6-luna,deepseek/deepseek-v4.1-flash-1017,qwen/qwen4-35b-a3b"

# A. Judge repeat (dry run first, then the paid run)
python scripts\run_judge.py --out experiment --what summaries --repeat repeat1 --models $core --prompts generic,ledger --sessions $ext --replicates 1 --dry-run
python scripts\run_judge.py --out experiment --what summaries --repeat repeat1 --models $core --prompts generic,ledger --sessions $ext --replicates 1 --max-usd 0.45

# B1. Sol with the generic prompt
python scripts\run_compaction.py --out step11_sol_generic --split test --sessions $ext --models openai/gpt-6.2-sol --prompts generic --replicates 1 --dry-run
python scripts\run_compaction.py --out step11_sol_generic --split test --sessions $ext --models openai/gpt-6.2-sol --prompts generic --replicates 1 --max-usd 4.35

# B2. Fixed reader on Sol's new summaries
python scripts\run_reader.py --out step11_sol_generic --split test --sessions $ext --dry-run
python scripts\run_reader.py --out step11_sol_generic --split test --sessions $ext --max-usd 0.08

# B3. Judge on the summaries and the reader's answers
python scripts\run_judge.py --out step11_sol_generic --what summaries,reader --dry-run
python scripts\run_judge.py --out step11_sol_generic --what summaries,reader --max-usd 0.12

# Results (free)
python scripts\analyze_step11_checks.py
```

Then tell Claude the amount each step printed as "Spent". Claude checks the results, records
the spend, model IDs and dates in `PROJECT_LOG.md`, and adds the results to the paper.

## What it actually cost (2026-12-16, run from Claude's session at the researcher's request)

| Step | Expected | Spent |
|---|---|---|
| A. Judge repeat (386 calls, including 2 reruns after a host error) | $0.32 | $0.3152 |
| B1. Sol compaction (48 calls) | $3.6–4.4 | $4.3845 |
| B2. Reader (48 calls) | about $0.03 | $0.0235 |
| B3. Judge (96 calls) | about $0.07 | $0.0620 |
| **Total** | **$4.42** | **$4.7853** |

B1 came in near the high estimate. Session s114 has an 80,000-token first round, which cost $0.22
on its own, and the generic prompt made Sol write long summaries (median 1,466 words). The $4.35
cap stopped s114 before its last rounds. It was finished with two small reruns (caps $0.45 and
$0.22), set from the actual spend, so the worst case for the whole run stayed under $5.


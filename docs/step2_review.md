# Step 2 internal review (senior-reviewer pass)

**Date:** 2026-12-10 · **Reviewed:** `paper/sections/related_work.tex`, Table 1,
`paper/sections/introduction.tex`, `paper/refs.bib` (step-2 draft, commit `5c1c5a6`)
· **Outcome:** revise before approval. All items below are fixed in the revised draft.

Severity: **Must** = a reviewer would flag it as a weakness or an error; **Should** =
weakens the paper; **Nice** = polish.

## A. Missing related work (the most common reviewer complaint)

| # | Severity | Gap | Why a reviewer would object | Fix |
| --- | --- | --- | --- | --- |
| A1 | Must | **MemoryAgentBench** (Hu, Wang, McAuley, ICLR 2026) | A peer-reviewed benchmark with a *conflict resolution / selective forgetting* competency, where a later fact overwrites an earlier one. All memory agents reach at most 7% on the multi-hop version. This is the best-known prior evidence that agents fail to keep the newest value. | Cited in text and added to Table 1. |
| A2 | Must | **Knowledge-conflict literature** (Xu et al., EMNLP 2024 survey) | Two values of the same fact inside one context form an *inter-context* knowledge conflict (the survey's term), a well-studied category. Not naming it makes the paper look unaware of the field. | Our setting is framed as an inter-context conflict that a compactor must resolve over time. |
| A3 | Must | **Memory systems with explicit update operations** (Mem0, Chhikara et al. 2025) | Mem0 maintains memory with ADD / UPDATE / DELETE / NOOP, deletes contradicted memories, and its graph variant *marks outdated relations invalid*. That is prior art for our supersession ledger; without it, H6 looks like a reinvention. | Cited in the revised-information paragraph and in the ledger contribution. |
| A4 | Should | **Entity tracking** (Kim & Schuster, ACL 2023) | Tracking how an entity's state changes through a text is the closest *capability* study. | One sentence, together with dialogue state tracking. |

## B. Accuracy and fairness

| # | Severity | Problem | Fix |
| --- | --- | --- | --- |
| B1 | Must | Table 1 used × for prior work, which reads as "this work lacks X". We can only claim it is **not reported** in their papers. | The caption now defines × as "not reported or not studied". |
| B2 | Must | "Our study is the **first** to combine…" is an unhedged priority claim in a field that moves weekly. | Changed to "To our knowledge, no prior study combines…". |
| B3 | Must | Supersede was described only by its limits. Its training contribution (in its title, "Diagnosing and *Training*") was omitted, which is unfair to the authors. | Its contributions are now stated before the differences. |
| B4 | Should | CompactBench's revision kinds were given as "several", which is vague. Its built-in **ledger** compactor (append-only accumulation) was not mentioned, although our H6 also uses a ledger. | The kinds are listed (change, revert, exception, scope change). Its ledger is described as append-only, which differs from a ledger that marks superseded values. |
| B5 | Should | The dialogue state tracking sentence said we "borrow" the slot view but did not say how compaction differs. | Added: DST updates a structured state turn by turn, while compaction rewrites free-text state in one pass. |
| B6 | Checked | Bibliography details. | The CIKM '26 location (Rome, Italy) was confirmed on the conference site. All new entries were checked at the source (ACL Anthology, arXiv, ICLR). |

## C. Style (ACL norms)

| # | Severity | Problem | Fix |
| --- | --- | --- | --- |
| C1 | Should | Bullet lists inside Related Work and "Our position" read as informal; ACL related-work sections are almost always prose. | Converted to prose. |
| C2 | Nice | The "Evaluating context compaction" paragraph was long (about 220 words) and mixed studies with methods. | Split into evaluations, then methods. |

## D. Introduction

| # | Severity | Problem | Fix |
| --- | --- | --- | --- |
| D1 | Should | Contribution 4 ("a simple supersession-ledger summary format") implied the format is new. Ledger and invalidation ideas exist (Mem0's graph variant, CompactBench). | Reworded: a *test* of whether explicitly marking superseded values helps beyond a length-matched control, connected to prior ledger and invalidation designs. |

## Verdict

The section was accurate in its numbers (every quoted figure matched its source), but it had
three literature gaps a reviewer would catch (A1–A3), one overclaim (B2), and one fairness
issue (B3). With the fixes, I recommend approval.

# Step 1 internal review (senior-reviewer pass)

**Date:** 2026-12-10 · **Reviewed:** `PREREGISTRATION.md` (draft v1), `paper/sections/introduction.tex`,
`paper/sections/appendix.tex` · **Outcome:** revise before freezing. All items below are fixed in
draft v2.

Severity: **Must** = a reviewer could reject the study for it; **Should** = weakens the paper;
**Nice** = improves credibility.

## A. Measurement validity

| # | Severity | Problem in v1 | Fix in v2 |
| --- | --- | --- | --- |
| A1 | Must | The labels assume one "current value". For **R3 exception** and **R4 scope narrowing**, the true current state has *two parts* (a rule and its exception or scope). Under v1, a correct summary would be labelled B ("both values"). | Section 3a now defines the current state for every revision type, with type-specific rules for C, S, B, M and D. |
| A2 | Must | For **R2 retraction**, v1 does not say what an omitted cancelled item counts as. An omission may be harmless. | Omission of a retracted item is labelled D but reported separately as "D-benign candidate"; the reader probe decides whether it causes harm. |
| A2b | Should | Production compactors keep the last few turns verbatim. If a revision sits in that kept window, the test becomes trivial. The probe setup was also unspecified. | Section 6.3 fixes the reader context (summary plus filler turns that contain no slot information) and the probe wording. |
| A3 | Should | v1 says deterministic matching comes first, but whether a summary *marks* which value is current is a semantic judgment, so the judge is needed for B vs. C, not only for M. | Scoring is split: deterministic **value extraction**, then a judge for **marking and scope**, validated against blind human labels. |

## B. Confounds

| # | Severity | Problem in v1 | Fix in v2 |
| --- | --- | --- | --- |
| B1 | Must | H1 compares revised facts with R0 facts mentioned **once**. Revised facts are mentioned 2–3 times and later in the session, so any difference could come from repetition and recency rather than revision. | A new matched control **R0r**: the same value repeated at the same turns where revisions would occur. H1 now compares revised facts against R0r. |
| B2 | Should | H3 "distance" is confounded with session length: far distances exist only in long sessions. A monotone trend also ignores the known U-shape of position effects. | Position is now relative (thirds of the pre-boundary history), crossed with length. H3 tests only late vs. early; the middle is exploratory. |
| B3 | Should | The LLM that writes the conversations could favour its own model family as a compactor or reader (self-preference). | The generator's model family is excluded from the compactor and reader sets. Facts are inserted by templates, so the ground truth is exact. |

## C. Hypotheses and tests

| # | Severity | Problem in v1 | Fix in v2 |
| --- | --- | --- | --- |
| C1 | Must | H5 conditions on S, M and D together. When the summary says the stale value (S), a stale answer is *faithful to the summary*, not reader confabulation. | H5 is restricted to D cases (the summary says nothing). Propagation of S values is reported descriptively. The reader is explicitly allowed to abstain. |
| C2 | Must | Several hypotheses contain more than one test (H2: 3; H4: 2; H6: 2), so the Holm correction over "six hypotheses" is ill-defined. | Each hypothesis now has **one primary test**. Sub-comparisons are secondary or exploratory. |
| C3 | Must | H6 (the ledger fix) would be designed and tested on the same sessions, so it could overfit the test data. | Sessions are split **20% development / 80% test**. Prompt design, rubric design and the pilot use the development set only. All confirmatory tests use the test set. |
| C4 | Should | A key realistic case is missing: the old value is **already inside a previous summary** when the user revises it, so the next compaction must reconcile the summary with the new raw turns. | A new factor, *within-history* vs. *cross-boundary* revision, and a new hypothesis **H7**. |
| C5 | Should | H6's length-matched control was undefined. | Defined: the default prompt instructed to hit the ledger summary's length (±10%). An instruction-only ablation is added (exploratory). |
| C6 | Nice | No rule said what counts as "supported". | Supported = Holm-adjusted p < 0.05 in the predicted direction. Two-sided tests. |

## D. Statistics and feasibility

| # | Severity | Problem in v1 | Fix in v2 |
| --- | --- | --- | --- |
| D1 | Must | The sample-size statement was wrong: "800 chains per condition" counted all revision types together, so there are only about 115 per type. | About 10 fact chains per session (no extra token cost), about 1,200 chains in total. A simulation-based power check after the pilot, with a rule to add sessions if power < 0.80. |
| D2 | Should | Topic domain was a random effect, but with about 5 levels a random effect is poorly estimated. | Domain is now a fixed effect; random intercepts are kept for session and fact slot. |
| D3 | Must | No rule existed for what to cut if the budget runs short. Cutting after seeing data looks like p-hacking. | A pre-specified cut order, plus the list of things that are never cut (Section 6.6). |
| D4 | Should | Reasoning ("thinking") settings were not fixed, which affects both cost and behaviour. | Reasoning off or at minimum where possible; recorded per call. |
| D5 | Should | Only production prompts were planned, so prompt effects cannot be separated from a plain baseline. | A generic summarization prompt is added as a neutral baseline. |

## E. Introduction (paper text)

| # | Severity | Problem | Fix |
| --- | --- | --- | --- |
| E1 | Must | The novelty claim was too broad. Prior work does report summaries misstating *task progress* (Compact-Bench: completed writes described as pending; CompAct-Bench: tentative findings presented as settled). | Acknowledged. The claim is narrowed to *user-revised information*. |
| E2 | Should | "Production compaction prompts already instruct…" overgeneralizes from one documented prompt. | Changed to "at least one widely used production prompt". |
| E3 | Should | The scope (interactive assistant conversations, information that cannot be re-read from files) was not stated. | One sentence added, citing Salle et al. |
| E4 | Nice | The contributions and the method paragraph did not mention the matched controls or the cross-boundary case. | Added. |

## F. Credibility (nice-to-have)

- **Public timestamp.** A git tag in a private repository can be moved, so it is weak proof of
  pre-registration. Recommended: upload the frozen file to OSF Registries (free, about 15 minutes)
  and cite the registration link in the paper. **Researcher decision.**

## Verdict

The study design is sound and the question is novel. However, v1 had four issues serious enough
for rejection: A1 (labels undefined for exceptions and scope), B1 (H1 confound), C1 (H5
conditioning) and C3 (no development/test split). All are fixed in v2. With v2, I recommend
approval.

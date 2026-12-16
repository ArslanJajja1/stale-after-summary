# Step 11, Phase 1: revision log

This log maps each item of the journal-style review (kept outside the repository, in
`paper_review.md`) to what was changed. "Open" means the item is still to do.

All new numbers come from `scripts/extra_analyses.py`, which writes
`runs/experiment/analysis/extra.json` and `extra.md`. The script is free and reads only saved
data. It checks itself by reproducing the H1 difference and interval from `results.json`.
`results.json` itself is unchanged (SHA-256 starts `22d9affd`). No paid calls were made.

## Critical issues

| Item | Status | What was done / where |
|---|---|---|
| C1 Judge not validated on S/B/M; no human outcome labels | **Partly addressed; still open** | The matcher cross-check is reported (8.7% of labels flagged; for S and B, 324 of 4,344, mostly because no value was found), along with the make-up of the validation classes (Appendix C). The blind human sample follows the review's design: 480 test items stratified by the judge's label (S, B, M 60 each), balanced over models and prompts, in three parts, with part 1 as the overlap for a second person. It is pre-registered with its analysis and decision rules (item 29; `docs/human_labeling_guide.md`). The labels were made by an AI annotator (Claude Fable; item 31), so this is a third AI reference, not a human check. Result: S+B+M as a group confirmed at 86%, and the S+B+M share agrees with the judge's (7.4% vs. 6.7%); B 57% and M 71%, so B and M are merged in the main text (decision rule b). A blind human check is still needed; the first author decided not to do it for this version (item 33), and the paper names it as future work. |
| C2 Claims rest on fast, low-cost compactors | Done, and tested | All claims are scoped to this class. GPT-6.2 Sol was also run with the generic prompt (pre-registration item 28, $4.38). It keeps 98.9% of revised facts current (difference from its own prompt: +0.7 [−0.4, +2.2]), so the top-tier result does not depend on the prompt (Section 6.5). |
| C3 Length and anonymity rules of the venue | Partly done | Anonymous build: `paper/main_anon.tex`. It hides names, links, DOI and the commit hash, and the PDF author field is empty. The length will depend on the venue. |

## Major issues

| Item | Status | Where |
|---|---|---|
| M1 Message vs. mitigation result | Done | Abstract, Introduction (contribution 4), Section 7: prompting fixes omission, not staleness |
| M2 No Discussion | Done | New `sections/discussion.tex` |
| M3 Construct and labels not defined in the main text | Done | New `sections/formulation.tex` (Section 3) |
| M4 Opening and Figure 1 | Done | Concrete opening example; Figure 1 shows four cases, quoted verbatim from the data |
| M5 Production prompts outside their tools | Done | Section 7, "Text kept word for word" (Codex retention by round); Limitations |
| M6 Pre-registered analyses not reported | Done | Explicit vs. implicit, domains, cost vs. quality, covariates, R2 drops, transitions (Section 6, Appendix E) |
| M7 Pre-registration timing and deviation list | Done | `PREREGISTRATION.md` items 26 and 27 (additions only); Appendix A with release time stamp; Appendix B table with all 27 items |
| M8 H1 depends on the control | Done | H1 split by error type and compared with both R0r and R0 (Section 6.1) |
| M9 Dropped label mixes benign R2 drops and partial R3 | Done | R2-benign sensitivity for H1 and H2; R3 "partial" counts (Section 6.1, Section 6.2) |
| M10 "Allows I don't know" | Done | The reader instruction is quoted verbatim (Appendix A, Section 6.3) |
| M11 Repeated labels treated as independent | Done | Clustered fallback reported as the conservative check (Section 5.7) |
| M12 One-sided realism claim | Done | Limitations, "Synthetic conversations" |
| M13 H4 decline also hits controls | Done | Figure 2a with control curves; extra decline vs. R0r and R0 (Section 6.2) |
| M14 H7 mostly in exceptions; wrong sentence | Done | H7 by type (Table 17), without R3: -2.0 [-4.7, 0.6] |
| M15 Both-unmarked reader sentence inverted | Done | Reader split old/both (Table 7, Section 6.3) |
| M16 CompactBench mis-versioned | Done | Related work, full description; Table 1 |
| M17 Sun et al. miscited | Done | Related work |
| M18 IntentFlux missing | Done | Introduction, Related work, Table 1 |
| M19 Established literature missing | Done | 58 references; update summarization, belief revision, DST, QA-based evaluation, FRANK, judge validity, pre-registration in NLP |
| M20 Anthropic "default" prompt | Done | Section 5.2 now says the default varies by model |
| M21 Machine-drafted texture | Partly done | Style pass by Claude; **the authors should reword it in their own voice** |
| M22 Terms with two meanings | Done | Terminology fixed: C rate, supersession errors, filter-stopped summaries, fact chain |
| M23 Abstract over-compressed | Done | New abstract, 244 words |
| M24 Contradictions between sections | Done | Numbers re-checked against `results.json` and `extra.json` |
| M25 AI-use disclosure | Done | Ethics Statement |
| M26 ACL Rolling Review | Noted | The paper is venue-neutral; a journal is the target |
| M27 Impact-factor requirement | Noted | The researcher confirmed that an impact factor is required; venue choice is in the supervisor note |
| M28 IEEE TAI front matter | Not needed | IEEE TAI was dropped because of the impact-factor requirement |

## Review section 8.1 (before sending to the supervisor)

Items 1–9 are done.

- **Item 2:** new numbers went to `extra.json`, not into new keys of `results.json`, so that the
  frozen file stays byte-identical.
- **Item 6:** the forest plot (Figure 3) shows the supersession gap by model and by prompt. The
  ledger's gain per model is given in the text (Section 7) and in Appendix Table 12, with
  intervals.

Items 10–12 are for the authors.

## Minor issues (review section 9)

Done:
- 1–5, 7, 8: numbers and wording;
- 6: first-draft intervals, Appendix E;
- 9: truncated summaries and missing labels, Section 5;
- 10: cost parts add up;
- 11: 16-session caveats;
- 12: length covariate analysis;
- 13: 315 contradictory B labels;
- 14: all 71 exclusions are revised facts, so H1 is conservative;
- 15: fp8 Flex endpoints;
- 16: judge repeat run (item 28, $0.32). 0.8% of labels change, against 15.8% between compaction
  replicates, so the RQ5 instability is the compactor's (Section 6.5);
- 18: content filter;
- 19: prompt texts in Appendix G;
- 20–25 and 27: citations;
- 28–31: presentation;
- 31: American spelling, except in verbatim prompt texts;
- 32–36: formats and wording;
- 37: figure text at 8 pt, intervals added, Figure 5 removed;
- 17: the human sample is balanced over prompts and models (item 29);
- 38: Table 1 single-column;
- 39: Table 12 intervals.

Open:
- 26: rewording three close paraphrases (Kwon, Chen, TEPA); the authors should check these;
- 40: deadlines, which depend on the venue.

## Checks run

- `latexmk -pdf main.tex` and `main_anon.tex`: 30 pages each; no errors, no undefined references
  and no overfull lines.
- Anonymous PDF text has no author names, affiliation, GitHub user, DOI or commit hash.
- `pytest`: 144 passed.
- `scripts/make_arxiv.py`, tested in a scratch copy: 31 files and 30 pages, compiling without
  errors. The Step 10 package in `release/` was not overwritten.
- `sections/analysis.tex` was removed: it is no longer included and nothing refers to it.

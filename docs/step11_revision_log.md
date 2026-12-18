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
| C1 Judge not validated on S/B/M; no human outcome labels | **Partly addressed; still open** | The matcher cross-check is reported (8.7% of labels flagged; for S and B, 324 of 4,344, mostly because no value was found), along with the make-up of the validation classes (Appendix C). The blind human sample follows the review's design: 480 test items stratified by the judge's label (S, B, M 60 each), balanced over models and prompts, in three parts, with part 1 as the overlap for a second person. It is pre-registered with its analysis and decision rules (item 29; `docs/human_labeling_guide.md`). The labels were made by an AI annotator (Claude Fable; item 31), so this is a third AI reference, not a human check. Result: S+B+M as a group confirmed at 86%, and the S+B+M share agrees with the judge's (7.4% vs. 6.7%); B 57% and M 71%, so B and M are merged in the main text (decision rule b). A blind human check is still needed; the first author decided not to do it for this version (item 33), and the paper names it as future work. Update 2026-12-18: the authors reviewed all AI reference labels (item 35). A blind, independent human check is still not done. |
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

# Step 11, Phase 2: second journal-style review (2026-12-18)

The first author asked Claude Fable 5.2 (in Claude Code) to review the paper as a senior reviewer
of a big journal would, and then to fix what it found. The review looked at commit `3db103b`. Its
verdict was "major revision". This log restates each item of that review and says what was done.
"Open" means the item needs the authors.

All new numbers come from `scripts/review2_analyses.py`, which writes
`runs/experiment/analysis/review2.json` and `review2.md`. The script is free and reads only saved
data. It first reproduces the H1 difference and interval from `results.json`. `results.json`
(SHA-256 starts `22d9affd`) and `extra.json` (`e4c710be`) are unchanged. No paid calls were made.
The analyses and the new names are logged as `PREREGISTRATION.md` item 34 (additions only).

## A. Science

| Item | Status | What was done / where |
|---|---|---|
| A1 No person has checked the judge's labels | **Open (authors)** | Not something Claude can do. The paper now says it plainly in the abstract, Section 5.6, the Limitations and the Conclusion. The blind sample of 480 items, the labeling tool, the guide and the analysis script are ready (`runs/human_validation/`, `docs/human_labeling_guide.md`, items 29 to 33). Update 2026-12-18: the authors reviewed all AI reference labels (item 35). A blind, independent human check is still not done. |
| A2 The reader result partly repeats the reader's instructions | Done in the text; paid check open | The heading of Section 6.3, the abstract and the Introduction now say "a reader told not to guess". New paragraph "What this result does not show", with the ConPACT inbox example (an agent acted after the rule was dropped). New numbers: the reader abstains on at least 99.2% of dropped facts of every type except exceptions (70.8%). Limitations paragraph "One reader, told not to guess". Not done: the reader without that instruction, and a second reader (paid). |
| A3 Credit Kwon's "Reclaim" paper earlier | Done | Introduction (contribution 4), Related Work, Section 6.3. |
| A4 Claims are wider than the models tested | Done in the text; paid check open | Every claim is limited to fast, low-cost models run with little or no reasoning (abstract, Introduction, Sections 6.5 and 8, Conclusion, Limitations). New Discussion paragraph "Cost and model strength", which also discusses Supersede. The cost of GPT-6.2 Sol is now compared with the core models on the same 16 sessions (20 to 80 times; before: "20 to 100", which mixed 16 and 96 sessions). Not done: a model with more reasoning, or a second top-tier model (paid). |
| A5 The 7.5% is a property of the benchmark | Done | RQ1 is now tagged "outcomes", not "prevalence". New paragraph "How far these numbers generalize" gives the range by wording (3.4% to 11.9%), by model (3.7% to 10.3%) and by prompt (6.0% to 8.3%). The guess about real conversations was deleted. Appendix Table `tab:subsets`. |
| A6 Three supported hypotheses say little about revised facts | Done | Second paragraph of Section 6; new last column of the hypotheses table ("Specific to revised facts?"); the H3 contrast for both controls (Table `tab:position`: +2.9 revised, +5.2 repeated controls, +13.8 single-mention controls); H4, H6 and H7 are read against the controls. |
| A7 A broken run sits inside the headline | Done | The headline is given on four sets of summaries (Table `tab:subsets`): all (−8.8), without our two prompts (−9.1), without the filter-stopped summaries (−8.8), without both (−9.2). Section 6.5 "One prompt failed on one model" and Appendix E say what these summaries are: 210 short new snapshots, 42 replies without a snapshot, 32 empty. |
| A8 "Pre-registered" promises more than was done | Done | The abstract says "fixed in a public, time-stamped plan before data collection". Section 5.7 has a paragraph "What 'pre-registered' covers" (own repository, 34 logged items, the four that matter). Related Work and Limitations agree with it. The ledger's 5.9 points are named a pre-registered secondary analysis, and the H6 test (8.5 points) is reported separately. |
| A9 Only synthetic conversations | **Open (authors)** | The Limitations now say that no human-written conversation was tested and call this the most important next step. A test on human-written dialogue is new work: it needs a plan, a cost estimate and a logged deviation. |
| A10 Statistics, small points | Done | Differences use unrounded rates (Section 5.7, hypotheses table). R 4.6.2 and lme4 2.1.0 are named and cited. The tokenizer is named (Section 4.2). Exploratory intervals are said to be uncorrected (Section 5.7, Limitations, Table `tab:subsets`). The hypotheses table keeps the intervals of the pre-registered model and says that the clustered fallback gives wider ones (Table `tab:robustness`). |

## B. Title and story

| Item | Status | What was done / where |
|---|---|---|
| B1 Title | Done; **the first author should confirm** | New title: *Outdated Facts After Context Compaction: A Controlled Study of User-Revised Information in LLM Assistants.* It replaces the title that the first author chose earlier on the same day. To go back, change `\papertitle` in `paper/main.tex` and the title lines in `README.md`, `CITATION.cff` and `docs/step11_supervisor_note.md`. |
| B2 One word for the main idea | Done | "Current rate", "outdated-value errors" and "outdated value" are used everywhere. "Stale" is kept only as the name of one label. Table 2 lists the terms, and Appendix A maps them to the names in the pre-registration and the data. |
| B3 State the story in one sentence, early | Done | Introduction: "repeating a fact protects it from compaction, but revising it removes that protection, and the loss appears as outdated values, not as missing facts". |
| B4 Too many side threads | Done | Details on position, session length, H7, stability and the length-matched control moved to Appendix E. The main text keeps a short paragraph on each. |
| B5 Answer RQ1 to RQ5 one by one | Done | First paragraph of the Discussion. |
| B6 Heading "How compactors get time wrong" | Done | Now "What the errors look like". |

## C. Simple English

Measured on the main text, before and after: reading ease (Flesch) 48.5 to 56.9; words per
sentence 20.6 to 15.2; sentences over 35 words 58 to 20; longest sentence 119 to 58 words;
"therefore" 12 to 0; semicolons 95 to 40; brackets 227 to 198.

| Item | Status | What was done / where |
|---|---|---|
| C1 A 119-word sentence lists H1 to H7 | Done | The Introduction points to the hypotheses table. |
| C2 "Validation" is one 506-word paragraph | Done | Section 5.6 has four short parts; details are in Appendix C. |
| C3 Too many numbers per sentence in Results | Partly done | 10.6 to 9.0 numbers per 100 words; more numbers moved to tables and figures. Results is still the densest section. |
| C4 Too many codes and coined terms | Done | Words in the text, the figures and the main-text tables. Letter codes remain only where the data use them (the table of types, the appendix). |
| C5 Repeated balanced one-liners | Done | Removed; one is kept in Section 6.3. |
| C6 "Therefore", brackets, semicolons | Done | See the numbers above. |
| C7 Model names vary | Done | One full name per model. |
| C8 The authors rewrite the main sections in their own words | **Open (authors)** | Claude simplified the text, but it is an AI. This item is for the authors. |

## D. Plagiarism and citations

| Item | Status | What was done / where |
|---|---|---|
| D1 "When users change their minds" is the title of a cited paper | Done | Removed from the abstract and the Introduction. A word-overlap check against the cited abstracts finds no shared run longer than a few words. |
| D2 Similarity scan | **Open (authors)** | Run the PDF through the university's Turnitin or iThenticate. Claude did not upload the paper anywhere. |
| D3 Numbers taken from other papers | Done | Checked in the full texts: Sun et al. (seven models, 16.0%, 79.1%), Chen et al. (twelve compactors, 56.7%), Satish et al. (65 policies), IntentFlux (0.354, 0.392, 0.367), Supersede (300 characters). Checked on the web on 2026-12-18: the CompactBench leaderboard (28.7; stale-answer rate 6.4%) and guide (4% against 17%). |
| D4 Woolford's paper has a new title | Done | `refs.bib` and the sentence in Related Work. |
| D5 Four uncited entries in `refs.bib` | Done | All 58 entries are cited, and every citation has an entry. |
| D6 How the ledger differs from other proposals | Done | Related Work, "Methods that change what a summary keeps". |
| D7 Every column of Table 1 favours "Ours" | Done | New columns "Task" and "People"; the caption says the table is not a ranking; the text says where other studies are stronger. |
| D8 Venues and access dates | Done | Workshop venues added; every web source has an access date. The ICLR 2026 venue of Laban et al. was confirmed in the conference's paper list on 2026-12-18. |

## E. Wrong or unclear numbers

| Item | Status | What was done |
|---|---|---|
| E1 Cost US$63.07 in the Ethics Statement | Done | US$67.85, as in Appendix D. |
| E2 Figure caption says Left/Right | Done | The figure was redrawn; the caption matches its panels. |
| E3 Differences that do not match the printed rates | Done | Section 5.7 and the hypotheses table say that differences use unrounded rates. |
| E4 The both-unmarked label used alone | Done | The main text reports it together with blended; the split is in the appendix, marked exploratory. |
| E5 "7.8 below" and "6.1 above" not in the table | Done | The prompts table has a column for the difference from the generic prompt on the same models, sessions and rounds. |
| E6 68,666 against 71,702 facts | Done | Appendix C: 3,036 facts in filter-stopped (2,861) or cut-off (175) summaries are left out. |
| E7 22.7% and 15.8% measure different things | Done | Appendix E defines both; the main text keeps 22.7%. |
| E8 The instruction-only prompt: 9.9 points against per-round gaps | Done | Section 7 says which facts each number covers. |
| E9 The abstract named four prompts | Done | "Six compaction prompts, three from production tools". |
| E10 Appendix E table order and near-empty pages | Done | Tables are cited in order; float settings in `main.tex` removed the near-empty pages. |
| E11 Figure 1 user quotes were fragments | Done | Full user sentences from the data. |

## F. Figures

| Item | Status | What was done |
|---|---|---|
| F1 Overview figure | Done | Figure 2 (drawn in the paper source). |
| F2 Main-result figure | Done | Figure 3 (`figures/outcomes`), with intervals. |
| F3 Reader result as a bar chart | Done | Figure 5 (`figures/reader`). |
| F4 Figure with grey, overlapping lines | Done | Figure 4 (`figures/rounds`) redrawn. |
| F5 Exact dated model versions | Done | Appendix Table `tab:versions`. |

One colour language in every figure: blue for current or correct, orange for outdated-value errors
or wrong answers, teal for dropped facts or abstentions. Figures: `scripts/make_result_figures.py`.

## G. Journal readiness (all for the authors)

| Item | Status |
|---|---|
| G1 Choose the venue; then its template and its statements (data availability, funding, competing interests, author contributions) | **Open (authors)** |
| G2 Read the venue's policy on AI use before choosing it | **Open (authors)** |
| G3 Corresponding author, a university email for the first author, "FOIT" spelled out | **Open (authors)** |
| G4 A DOI archive for the pre-registration commit | **Open (authors)** |

The Ethics Statement says that the authors reviewed and approved each section. Both authors should
read this version in full before submission, so that this sentence is true of it.

## Checks run (2026-12-18)

- `latexmk -pdf main.tex` and `main_anon.tex`: 35 pages each; no errors, no undefined references
  and no overfull lines.
- The anonymous PDF has no author names, affiliation, email, GitHub user, DOI or commit hash, and
  its PDF author field is empty.
- `pytest`: 148 passed.
- Every number in the rewritten sections was matched against the earlier text, the generated
  tables or the analysis files.
- The abstract has 250 words.
- `scripts/make_arxiv.py`, tested in a scratch copy: 35 files and 35 pages, compiling without
  errors. The Step 10 package in `release/` was not overwritten.

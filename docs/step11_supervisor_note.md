# Stale After Summary: note for the supervisor (Step 11)

**Date:** 16 December 2026, updated 18 December 2026. **Branch:** `step-11` (not yet approved).
**PDFs:** `paper/main.pdf` (named) and `paper/main_anon.pdf` (anonymous, for double-blind review).

## Update of 18 December 2026: second review and revision

The first author asked an AI assistant (Claude Fable 5.2) to review the paper as a senior reviewer
of a big journal would, and then to fix what it found. The verdict was "major revision". The
science did not change: no new paid runs, no change to any hypothesis test or label. What changed
is how the paper reads and what it claims.

- **New title:** *Outdated Facts After Context Compaction: A Controlled Study of User-Revised
  Information in LLM Assistants.* It replaces the title chosen earlier the same day, so the first
  author should confirm it.
- **Simpler English.** Every section was rewritten in shorter sentences. On the main text, average
  sentence length fell from 21 to 15 words, and the reading-ease score rose from 49 to 57 of 100.
- **Plainer terms.** The paper now says "current rate" and "outdated-value errors" where it said
  "C rate" and "supersession errors". Appendix A maps the new names to the pre-registration.
- **Claims match the evidence.** Every result is limited to fast, low-cost models. The reader
  result is described as that of a reader told not to guess. The paper says plainly that no person
  has checked the judge's labels, and that the pre-registration is a commit in our own repository
  with 34 logged later items.
- **New free analyses** (pre-registration item 34): the main result with and without our own two
  prompts and the one failed run; the effect of position for control facts; what the reader does
  with dropped facts of each type; the cost of the strong model on the same sessions.
- **New figures:** an overview of the study, the main result, the reader result, and a clearer
  figure of the three rounds. A new table gives the dated version of every model.
- **Citations:** every number taken from another paper was checked against that paper or its web
  page. All 58 references are cited.

**Length now:** the main text runs to page 18, Limitations, Ethics and references to page 22, and
the appendix to page 35. The abstract has 250 words.

**Still open, and only the authors can close it:**

1. **Labels checked by people.** This is the most likely reason for rejection. The blind sample of
   480 items and the tool are ready.
2. **A similarity scan** (Turnitin or iThenticate) through the university.
3. **The authors' own wording** of the abstract, Introduction, Discussion and Conclusion, and a
   full read of this version by both authors. The Ethics Statement says that the authors reviewed
   and approved each section.
4. **Venue, and its policy on AI use.** The AI assistants wrote most of the code, drafted and
   revised the text, and made the reference labels. Some journals do not accept this.
5. **Author details:** corresponding author, a university email for the first author, and "FOIT"
   spelled out.
6. **Optional paid checks**, each after a cost estimate and approval: the reader without the "do
   not guess" instruction and a second reader; a second strong model or a model with more
   reasoning; a small test on conversations written by people.

Details: `docs/step11_revision_log.md` (Phase 2) lists every review item and what was done.

## Phase 1 (16 December 2026): what changed since the arXiv-ready version (Step 10)

The paper was reviewed as if submitted to a journal, and Phase 1 of that review is now done. No new
paid runs were made. All new numbers come from the saved data, and the frozen `results.json` is
unchanged.

- **One clear message:** compactors lose revised facts in two ways. They drop them, and the reader
  then says "I don't know". Or they keep a stale value, and the reader passes it on with
  confidence. Prompting fixes the first problem, not the second.
- **New sections:** Problem Formulation, Discussion, and benchmark and prompt-text appendices.
  Results are now organized by finding. The Conclusion is one paragraph.
- **Corrections from the review:** four headline results were reinterpreted:
  - H1 is now compared against both controls.
  - H4 now shows the control curves, so the decline is shown to be mostly omission.
  - H7 is broken down by revision type.
  - The ledger is led by its comparison with the generic prompt.
- **Factual errors fixed:** about ten sentences that did not match the data or the cited sources
  were corrected.
- **New analyses:** the pre-registered analyses that were computed but not reported are now in the
  paper (explicit vs. implicit, domains, cost, covariates, transitions). A per-model forest plot
  was added.
- **Pre-registration record:** item 27 corrects the timing of item 25. The appendix lists every
  logged item (27 on that date, 34 now).
- **Citations:** 58 references, re-checked. CompactBench, IntentFlux, Supersede and OpenClaw are
  described accurately, and the established literature that was missing has been added.
- **AI-use disclosure:** completed in the Ethics Statement.
- **Venue-neutral:** the paper uses no journal template yet, and an anonymous build exists. The
  journal template will change the page numbers given above.

## Decisions needed (as of 16 December; the update above lists what is still open)

1. **Venue (must have a JCR impact factor).** Candidates:
   - *Computational Linguistics* (long articles fit);
   - *Information Processing & Management*;
   - *ACM TIST*;
   - *Computer Speech & Language*;
   - *Language Resources and Evaluation* (benchmark angle);
   - *IEEE Access* (fast, but charges a publication fee);
   - *TACL*: its page limit would need deep cuts.

   Please check the current JCR list and each journal's preprint policy before choosing. The
   template change is mechanical.
2. **Human validation (the review's main open issue).** All reference labels so far were made with
   AI help. The blind sample is now ready and pre-registered (item 29): 480 test items, 60 each
   that the judge labeled stale, both-unmarked or blended, plus dropped, current and reader
   answers, in three parts (`runs/human_validation/`, guide in `docs/human_labeling_guide.md`).
   Outcome (items 30 and 31): the labels were made by an AI annotator, Claude Fable, not by a
   person, and the paper reports them that way, as a third AI reference. Fable confirms the
   judge's error labels as a group (86%), and its S+B+M share matches the judge's (7.4% vs.
   6.7%). It does not confirm the line between B and M (57% and 71%), so the main text now
   reports them merged. The reviewer's main point (no human check) stays open. On 16 December the
   first author decided not to do the human labeling for this version (pre-registration item
   33); the paper names it as a limitation and future work. A person labeling parts 1 and 2
   (about 7 to 8 hours) could still close it later.
3. **Paid checks: done, US$4.79 of the US$5 limit** (pre-registration item 28, logged before
   the runs):
   - (a) A second judge pass changes 0.8% of labels, against 15.8% between two compaction
     replicates. The stability result reflects the compactors, not the judge.
   - (b) GPT-6.2 Sol with the generic prompt keeps 98.9% of revised facts current (98.3% with its
     own prompt). The top-tier result does not depend on the prompt.

   Both results are in the paper. No decision is needed here.
4. **Authorship, author order and the AI-use wording** in the Ethics Statement.
5. **Language.** The review recommends that the authors reword the main sections in their own
   voice before submission. Claude has done a style pass (American spelling, consistent terms,
   fewer semicolons), but this is not a substitute.

Details: `docs/step11_revision_log.md` maps each review item to its fix.

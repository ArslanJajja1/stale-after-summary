# Stale After Summary: note for the supervisor (Step 11, Phase 1)

**Date:** 16 December 2026. **Branch:** `step-11` (not yet approved). **PDFs:** `paper/main.pdf`
(named) and `paper/main_anon.pdf` (anonymous, for double-blind review).

## What changed since the arXiv-ready version (Step 10)

The paper was reviewed as if submitted to a journal, and Phase 1 of that review is now done. No new
paid runs were made. All new numbers come from the saved data, and the frozen `results.json` is
unchanged.

- **New title:** *Context Compaction in Large Language Models Can Leave Outdated Facts in
  Conversational AI Memory.*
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
- **Pre-registration record:** item 27 corrects the timing of item 25. The appendix lists all 27
  deviations.
- **Citations:** 58 references, re-checked. CompactBench, IntentFlux, Supersede and OpenClaw are
  described accurately, and the established literature that was missing has been added.
- **AI-use disclosure:** completed in the Ethics Statement.
- **Venue-neutral:** the paper uses no journal template yet. An anonymous build exists, and the
  abstract is 244 words.

**Length:** in the current one-inch, two-column layout, the main text runs to page 16, Ethics and
references to page 20, and the appendix to page 30. The journal template will change these
numbers.

## Decisions needed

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

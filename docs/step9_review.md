# Step 9 review (senior reviewer's view)

Date: 2026-12-15. Scope: Abstract, Conclusion, Limitations, Ethics Statement, Figure 1 and the
appendix cost sentence written in Step 9, checked against the whole paper and the analysis
outputs (`runs/experiment/analysis/results.json`, `summary_labels.csv`). The review was done by
an independent reviewer agent that had not written the text; every finding below was then checked
again before it was acted on. No API calls, no cost.

## Verdict

Most numbers held up, and Figure 1 is a real, verbatim case. Three claims were wrong or premature
(below, 1 to 3). One of them also exposed a misleading passage in the Step 8 results, which is
corrected here.

## Must fix (all fixed)

1. **"Two production prompts keep about 68% after three rounds"** (abstract). Only Codex CLI does
   (67.6%). Gemini CLI's pooled rates are pulled down by Claude Haiku's content filter (284 of 288
   rounds). Without the filtered summaries, Gemini CLI keeps 88.4% of revised facts (pooled 77.2%),
   more than the generic prompt (84.6% on the same basis), and 89.0 / 87.3 / 85.4% over rounds 1 to
   3. Checked by recomputation from `summary_labels.csv`.
   - Abstract: now names Codex CLI only.
   - Results 5.4 (Step 8 text, outside Step 9): rewritten. Two of three production prompts lose
     more than the generic prompt, and the Gemini CLI numbers are given with and without the
     filtered summaries.
   - Table 9: new row "without filtered". Figure 4: dashed Gemini CLI line without the filtered
     summaries. Figure 5 caption, Mitigation ("Gemini CLI by 4 points without ...") and the RQ2
     main-model sentence (Gemini CLI odds ratio includes these summaries) now say so too.
   - `scripts/analyze_results.py` adds `prevalence.by_prompt_nofilter` and
     `by_round_prompt_nofilter`. All other values in `results.json` are unchanged: without the two
     new keys the file has the SHA-256 recorded at the Step 8 approval.
2. **"Reversions and multi-step updates fare worst"** (conclusion). False for the current-state
   rate: R5 79.7%, R3 85.4%, R6 86.0%, R4 86.1% after round 1, and R3 is second-worst on every
   measure. R5 and R6 lead only in stale labels. Fixed in the Conclusion and in Results 5.2 (Step 8
   text: "Multi-step updates (R6) follow").
3. **Release claims.** The abstract and conclusion said summaries and labels are released. `runs/`
   is not in git and the providers' terms are unchecked. Both now say "We release the benchmark
   and code"; what else is released is decided in Step 10.

## Should fix (all fixed unless noted)

4. Figure 1 caption: the case is the most often stale of all 719 revised round-1 chains (24/31;
   next 18/24; all exceptions 2.9% S). The caption now says so. The figure reference moved to "It
   can keep the old value", and each quoted user turn ends with "..." (a filler question follows
   in the same message).
5. Limitations: "one fixed reader answers all probes" was inaccurate (H5 uses self-reading). Fixed.
6. Limitations: only the four core models cover all 96 sessions; the top-tier model kept 98.3%, so
   the failure rates may mainly describe fast, low-cost compactors. Added.
7. Limitations: the content filter explains most of Gemini CLI's pooled losses. Added.
8. Limitations: the ledger and instruction-only prompts name the benchmark's revision kinds, and
   the ledger asks for every fact (which fits its gain being mostly fewer omissions). Added.
9. Limitations: size of the retained-text effect (Codex CLI 77.7% to 93.8%, Gemini CLI 75.4% to
   77.2%), and "mostly on models from other companies". Added.
10. Ethics, compute: the $63.07 covers the experiment calls through OpenRouter (filler, compactors,
    reader, judge, Grok references; 40 Grok calls and no Claude Opus calls in `runs/spend.jsonl`)
    and excludes the AI assistant. The AI-use paragraph now also says the assistant produced one
    of the two reference label sets, and that the authors take full responsibility. Not added: a
    claim that the authors checked every citation.
11. Ethics: intended use, the Anthropic prompt as an attributed quotation, and a privacy note (a
    ledger keeps what a user withdrew) added. **Licence for code and data: Step 10.**
12. "Each revised fact is paired with an unchanged fact": controls are matched in distribution,
    not one to one. Fixed in the abstract and the introduction.
13. Conclusion, cross-boundary: now says the gap comes mostly from the earlier summary losing the
    original statement; the unsupported "or across a compaction boundary" clause was removed.
14. Abstract now mentions the exploratory one-sentence instruction, as the introduction and
    conclusion do.

## Nits

- "Readers ... pass on" is now "The reader ... passes on" (fixed reader only).
- RQ5: "a fact's label differs at least once across three repeats in 23% of cases".
- Appendix: development cost $9.58 is now $9.60 (spend log $9.5962), so the parts add up to $63.07.
- Pilot table: "Claude API" is now "Anthropic API".
- "Supersession fidelity" is now used in the Conclusion.
- "Facts that change more than twice" (no chain does) is now "more than once" (Error Analysis,
  Conclusion).
- Not changed: the body runs to page 14, fine for arXiv but over the 8 pages of an ACL Rolling
  Review submission. This matters only if the paper is submitted to a venue.

## Result

Abstract 200 words. Paper compiles to 23 pages with no warnings, no overfull lines and no TODO or
draft note left.

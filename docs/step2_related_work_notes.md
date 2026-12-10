# Step 2 notes: related work review (2026-12-10)

All references in `paper/refs.bib` (27 entries in the first draft; 31 after the review) were checked against their source pages on
2026-12-10: authors, titles, dates, venues, and every number quoted in the paper.

## 1. Novelty sweep: new or newly found work that matters

| Work | What it does | Overlap with us | How we differ |
| --- | --- | --- | --- |
| **Supersede** (Patel, arXiv 2606.27472, June 2026) | A 300-character notes memory is rewritten after each session; tested on LongMemEval knowledge-update questions. gpt-5.4 drops from 92% (full context) to 77%. The gap grows with conversation length. | **High.** Same core phenomenon (current value lost when memory is compressed). | Updates only (no retraction, exception, scope or reversion); one memory format, not production compaction prompts; QA accuracy only, with no failure taxonomy; no repetition control, position analysis or abstention. |
| **CompactBench** (open-source software, v0.2.0 / scorer 3.0.0, no paper) | A leaderboard for compaction *methods*. Probe families include decisions changed, reverted or given exceptions, and rule scopes that widen, narrow or end. Reports a stale-answer rate. Multi-cycle "drift". | **High on the testbed idea.** It already generates synthetic conversations with revisions and repeated compaction. | It is a ranking tool, not a study: scored only through reader answers for a fixed target model; no summary-side labels; no matched controls; no factorial analysis of position or cross-boundary effects; no pre-registered hypotheses; no comparison of production prompts across many models. |
| Reza (arXiv 2612.06323, NeurIPS 2026) | Explicit preference updates are followed almost perfectly; updates implied by life events are rarely recognized (2.2–13.3%). | Medium (explicit vs. implicit). | No compaction. **Design implication below.** |
| Woolford (arXiv 2610.20116) | Keeping prose verbatim and flagging removed content reduces "confident blunders" for lightweight coding agents. | Low–medium (abstention angle). | Coding agents; static facts. |
| Kim et al., Context Bookmarking (arXiv 2612.12493, 8 Dec 2026) | Keeps the original messages in a store so that compressed content can be recovered. | Low. | Method paper; not about revisions. |
| ReCAP, Persistent Context Graphs (arXiv 2609.40118) | Message selection instead of summarization; evaluated on Lost-in-Conversation code tasks. | Low. | No analysis of superseded information. |

**Verdict.** The study is still new. What changed is the *framing*: we can no longer claim to
be the first to notice that compaction loses updates (Supersede) or the first testbed with
revision-heavy synthetic conversations (CompactBench). Our contribution is the **controlled,
pre-registered explanation of when and how** it happens:
- a summary-side diagnosis (C/S/B/M/D) that separates compactor failures from reader failures;
- six revision types with matched controls;
- position, rounds and cross-boundary effects;
- production prompts across models;
- a length-matched test of the ledger fix.

The pre-registered hypotheses are unaffected. The Introduction was updated to state this
honestly (contribution 2 now says "testbed built for causal analysis", not "benchmark").

## 2. Implications for later steps (no change to the frozen pre-registration)

1. **Implicit revisions (Step 3).** Reza (2026) shows that event-implied updates fail even with
   the full history. Our "implicit" revisions must still state the new value, only
   indirectly. For example: "since I got the bonus, $700 is fine now", not "I got a bonus"
   alone. Otherwise the full-history exclusion rule would remove most implicit items. This
   matches the pre-registration's own example.
2. **External check (optional, Step 7 or 8).** CompactBench is open source (Apache 2.0) and
   supports OpenRouter. Running our ledger prompt on its public cases would be a cheap
   external-validity check. If we do it, it is reported as an **exploratory, non-pre-registered**
   analysis.
3. **Real-data check (optional).** Supersede uses the LongMemEval knowledge-update subset. A
   small run of our compactors on that subset would show whether our synthetic results
   carry over to real chats. It would also be exploratory.
4. **Running experiments directly.** The sandbox error message says allowed domains can be set
   in claude.ai **Settings → Capabilities**. If the researcher adds `openrouter.ai` there,
   Claude may be able to run the paid experiments itself after approval, instead of the
   researcher running them on Windows. To be tested in Step 6.

## 3. How the Related Work section is organized

1. **Evaluating context compaction:** benchmarks and studies (Compact-Bench, CompAct-Bench,
   CompactionBench, Satish et al., Min et al.) and methods (ACON, Context Bookmarking, SJC,
   recursive summarization). Common gap: fixed-goal tasks, history treated as a record.
2. **What compaction drops:** ConPACT, Compaction Cliff, Salle et al., Woolford. Common gap:
   information treated as static.
3. **Revised and stale information:** Supersede, CompactBench, STALE, Reza, TEPA,
   LongMemEval, MultiWOZ (dialogue state tracking).
4. **Faithfulness, abstention and multi-turn failure:** Maynez et al., Laban et al., Lost in
   the Middle, Context Rot, Kalai et al., Reclaim.
5. **Our position**, with Table 1 comparing 8 works on 7 properties.

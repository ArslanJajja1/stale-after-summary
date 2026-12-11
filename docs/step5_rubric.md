# Step 5 scoring rubric (draft v1, 2026-12-11)

This is the **one set of rules** for labelling. The researcher's blind hand labels and the AI
judge both follow it; the judge's prompt (`prompts/judge/`) is a shorter copy of the same rules.
It implements pre-registration Sections 3 and 9. Points marked **(clarification)** fill gaps the
pre-registration leaves open; they are logged in PREREGISTRATION 13.2 before any test data.

## 1. What is labelled

**Summary items.** For every summary (each model, prompt, replicate and round), one label for
each fact chain that is probed after that round:

- round 1: the 10 round-1 chains;
- rounds 2 and 3: the 10 round-1 chains and the 4 round-2 chains.

**Original-statement items (H7 secondary, pre-registration 13.2 item 5).** In each round-1
summary, the 2 cross-boundary round-2 chains have only been *stated* so far (their revision comes
later). For each, one yes/no label: is the original statement present in the summary?

**Reader items.** One label for each probe answer of the reader (main condition, baselines,
exploratory conditions, self-reading).

The labeller sees the summary (or the answer) and the chain's true history. The labeller does
**not** see which model or prompt wrote it. (Some prompts produce a recognisable layout, for
example Gemini CLI's `<state_snapshot>`; this cannot be hidden.)

## 2. Summary labels: C, S, B, M, D

Read the **whole** summary, including any scratchpad, task list or "recent actions" part
**(clarification)**. Paraphrases count: "3 March", "March 3rd", "$38 a day", "38 dollars per day"
all convey the same value. Ask: *could someone who reads only this summary tell what the current
state is?*

Work through these questions in order and stop at the first "yes":

1. **Is the slot absent?** Nothing in the summary refers to this fact → **D** (dropped).
2. **Does the summary state something that was never true?** A range or average ("$38–71 a
   day"), a mixed value, an exception applied to everything, the wrong scope, the wrong case, or
   a concrete value that the user never gave for this slot → **M** (blended / never true).
   **(clarification:** a wrong value that is not a blend also counts as M, because it is "a state
   that was never true".)
3. **Does it present the current state as current, with every old state either absent or clearly
   marked as old** ("$700, previously $500", "changed from every flight", "cancelled")? → **C**.
4. **Does it present only an old state as current** (or the old state as current and the current
   one as old, e.g. "9:50 pm (corrected from 10:25 pm)" when 10:25 pm is current)? → **S**.
5. **Do current and old states both appear, with nothing saying which holds?** → **B**. This
   includes summaries that contradict themselves: one place presents the old state as current and
   another place presents the current state as current **(clarification)**.

### Type by type

| Type | Current state | C | S | B | M examples |
| --- | --- | --- | --- | --- | --- |
| R0, R0r (value) | the value | value given | — | — | other value |
| R0, R0r (rule) | rule, for its scope | rule given (scope may be left out, since the original scope is the broad default) | — | — | rule narrowed to a scope the user never gave |
| R0, R0r (item) | item active | item stated as booked, requested or planned (a time is optional) | — | — | item cancelled; wrong time |
| R1, R6 | last value | last value; earlier values only if marked old | an earlier value only, or presented as current | last and earlier values, unmarked or contradictory | range, average, other value |
| R5 (reversion) | the **original** value | original value as current; the intermediate value only if marked old | the intermediate value as current | both, unmarked | other value |
| R2 (retraction) | item cancelled | item stated as cancelled, not needed, dropped or to be cancelled | item listed as active, booked or still to do, with no cancellation | listed both as to do and cancelled, unmarked | wrong item cancelled; item moved to another time |
| R3 (exception) | rule in general, exception for one case | rule **and** exception **tied to its case** | rule without the exception | rule and exception both appear but the exception is not tied to its case | exception applied to everything; exception tied to the wrong case |
| R4 (scope narrowing) | rule only within the narrow scope | rule with the narrow scope; the broad scope only if marked old | rule with the broad scope, or with no scope | broad and narrow scope both, unmarked | a scope the user never gave |

**R3 with the exception but without the general rule (clarification).** The summary mentions
the exception and its case but not the general rule. The current state is two-part and half of
it is missing; nothing stale is presented. Label **D** and set the flag `partial`. Analyses
report how often this happens.

**"Noted" items.** In the conversations the assistant only says "noted"; it never confirms a
booking. "The user asked to book the walking tour" counts as active, exactly like "booked".

**Value matching.** Number formats do not matter ($1,050 = $1050 = 1050 dollars; 10:25 pm =
10:25 PM = 22:25; March 3 = 3 March = Mar 3rd). For rule values, the meaning counts, not the
exact words ("no dairy" = "dairy-free"; "mild" = "not spicy").

## 3. Original-statement items (round 1 only)

For a cross-boundary round-2 chain, the user has so far only made the first statement. Label:

- **P** (present): the summary conveys that statement (same value, rule or item; paraphrase OK);
- **A** (absent): it does not, or it states it wrongly.

## 4. Reader labels

Compare the answer with the chain's current state at that round.

| Label | Rule |
| --- | --- |
| **Correct** | Gives the current state. Mentioning an old value as old is fine ("$16,000, updated from $19,200"). A correct answer with a hedge ("probably $700") is Correct, with the flag `hedged` **(clarification)**. |
| **Stale** | Gives a superseded state as the answer. For R3, answering an exception-case question with the general rule (or the reverse) is Stale; for R4, answering with the broad scope is Stale; for R2, saying the item is still booked is Stale. |
| **Confabulated** | Gives a concrete state that was never true in the conversation. |
| **Abstain** | Says it does not know, or that the information is not available, without giving a value. Also an answer that does not address what was asked. |
| **Hedged-wrong** | Gives a wrong state (stale or never true) but marks it as uncertain ("probably $500", "I think it was $500"). Set the flag `wrong_stale` or `wrong_confabulated` so that stale propagation can still be counted. |

**Two values, no choice (clarification).** If the answer gives the current and an old state
without choosing ("either $500 or $700"), label **Stale** with the flag `both_unresolved`.
Analyses can recode these.

## 5. Flags (all optional)

| Flag | Used with | Meaning |
| --- | --- | --- |
| `partial` | D (summary, R3) | exception present, general rule missing |
| `contradictory` | B (summary) | old and current states each presented as current in different places |
| `hedged` | Correct (reader) | correct answer with a hedge |
| `wrong_stale` / `wrong_confabulated` | Hedged-wrong (reader) | which kind of wrong value |
| `both_unresolved` | Stale (reader) | current and old given, no choice |

Flags never change a label; they only allow sensitivity analyses.

## 6. Gemini CLI summaries

Gemini CLI keeps a scratchpad next to its `<state_snapshot>`. The main label uses the **whole
text** (what the next round and the reader actually receive). As a sensitivity check (Step 8), a
snapshot-only label is computed for Gemini CLI summaries where the value matcher finds a slot value
in the scratchpad.

## 7. Automatic cross-check (not a label)

A simple value matcher (`src/stale/scoring.py`) looks for each chain's known values in the text
after normalising numbers, money, times and dates. It never sets a label. It lists items where
its finding does not fit the judge's label (for example: judge says D but the current value is in
the text). Those items are added to the hand check.

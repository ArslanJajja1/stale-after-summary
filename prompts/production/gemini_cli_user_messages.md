# Gemini CLI compression: the user-turn texts (verbatim from chatCompressionService.ts)

## First compression (no earlier snapshot in the history)
Generate a new <state_snapshot> based on the provided history.

First, reason in your scratchpad. Then, generate the updated <state_snapshot>.

## Later compression (an earlier snapshot is in the history)
A previous <state_snapshot> exists in the history. You MUST integrate all still-relevant information from that snapshot into the new one, updating it with the more recent events. Do not lose established constraints or critical knowledge.

First, reason in your scratchpad. Then, generate the updated <state_snapshot>.

## Verification pass (second call; the first summary is added as a model turn before this)
Critically evaluate the <state_snapshot> you just generated. Did you omit any specific technical details, file paths, tool results, or user constraints mentioned in the history? If anything is missing or could be more precise, generate a FINAL, improved <state_snapshot>. Otherwise, repeat the exact same <state_snapshot> again.

## Model reply inserted after the summary in the new history
Got it. Thanks for the additional context!

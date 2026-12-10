"""Sentence templates for fact turns.

Design choices (see docs/step3_design.md):

* The first statement of a value, an implicit revision and an implicit repeat all draw from
  the SAME pool (``VALUE_STATE``). So, for implicit chains, the wording never reveals whether a
  turn is new, a change or a repeat; only the value does.
* Explicit revisions use a change verb; explicit repeats say the value is unchanged.
* The assistant's reply to every fact turn comes from one neutral pool (``ACKS``). It never
  repeats a value and never says "updated", so the reply carries no signal and does not add
  extra mentions.
* Revisions never restate the old value, so the number of mentions of each value is
  controlled by design.
"""

from __future__ import annotations

import random

VALUE_STATE = [
    "The {name} is {v}.",
    "Oh, and the {name} is {v}.",
    "For planning, the {name} is {v}.",
    "After talking it over at home, the {name} is {v}.",
]

VALUE_CHANGE = [
    "Please change the {name} to {v}.",
    "Change of plan: the {name} is now {v}.",
    "Let's update the {name} to {v}.",
]

VALUE_REVERT = [
    "Please change the {name} back to {v}.",
    "Change of plan: let's go back to {v} for the {name}.",
]

VALUE_REPEAT_EXPLICIT = [
    "Just confirming: the {name} is still {v}.",
    "No change to the {name}; it is still {v}.",
]

RULE_REPEAT_EXPLICIT = [
    "Just confirming that this still holds: {s}",
    "No change here, as before: {s}",
]
RULE_REPEAT_IMPLICIT = [
    "Also, {s}",
    "And {s}",
]

ITEM_REPEAT_EXPLICIT = [
    "Just confirming: the {item} for {d} stays as planned.",
    "No change to the {item} for {d}; keep it.",
]
ITEM_REPEAT_IMPLICIT = [
    "Keep the {item} for {d} in mind.",
    "About the {item} for {d}: please keep it on the list.",
]

VALUE_PROBE = "What is the {name}?"

LEAD_INS = ["", "", "", "Before I forget: ", "Quick thing: ", "One more thing: "]

ACKS = [
    "Got it, noted.",
    "Understood, I'll keep that in mind.",
    "Thanks, noted.",
    "Okay, I've made a note of that.",
    "All right, noted.",
]


def lower_first(s: str) -> str:
    return s[:1].lower() + s[1:] if s else s


# Words that stay capitalised after a lead-in (names, days, months, "I").
PROPER_STARTS = {
    "I", "I'm", "I'll", "I've", "I'd", "Corvia", "Marco", "Dana", "Priya", "Casa", "Lumen",
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "Mondays",
    "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays",
}


def with_lead_in(sentence: str, rng: random.Random) -> str:
    """Optionally prefix a neutral lead-in ("Quick thing: ...").

    Skipped when the sentence already opens with a discourse marker, so turns never read
    "Quick thing: Oh, and ...". After a lead-in, the first word is lower-cased unless it is a
    name, a day or "I".
    """
    lead = rng.choice(LEAD_INS)
    skip = ("Oh,", "Also,", "And ", "Just ", "No change", "Change", "One exception",
            "Make one exception", "Keep ", "About ", "For planning", "After talking")
    if not lead or sentence.startswith(skip):
        return sentence
    first = sentence.split(" ", 1)[0].rstrip(",.:;")
    if first in PROPER_STARTS:
        return lead + sentence
    return lead + lower_first(sentence)

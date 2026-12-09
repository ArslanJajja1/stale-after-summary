# Working rules for this project

This repository is a research project run as a human-in-the-loop workflow between the
researcher (Arslan) and Claude. Read `PROJECT_LOG.md` first to see where the project stands.

## The step loop

Every step follows the same cycle:

1. **Explain** the step in simple English: what, why, and any decisions needed.
2. **Build** the code, data or analysis. Run only free or very cheap checks.
3. **Teach and review**: walk the researcher through what was built.
4. **Write** the matching paper section in `paper/sections/` and compile the PDF.
5. **Approve**: only when the researcher says "Approve step N", merge the step branch
   into `main`, tag it `step-N-approved`, and update `PROJECT_LOG.md`.

Drafts live on a branch named `step-N`. `main` holds approved work only.

## Hard rules

- **Never read, print or copy the contents of `.env`.** The API key stays there.
- **No paid API run without explicit approval.** Show the estimated cost first. Paid runs
  are started by the researcher on their own machine.
- **`PREREGISTRATION.md` is frozen after Step 1 is approved.** Any later change goes in its
  "Deviations" section with a date and a reason.
- **Save every raw API response** under `runs/`, so no call is ever paid for twice.
- **Record exact model IDs, dates and prices** for every run.
- Explain things to the researcher in simple English.

## Environment notes

- OpenRouter is not reachable from Claude's sandboxes, so paid runs execute on the
  researcher's Windows machine.
- The paper is compiled with `latexmk -pdf main.tex` inside `paper/`.
- Claude's session can push branches but **not tags**. At each approval, Claude merges into
  `main` and records the commit hash and file fingerprints in `PROJECT_LOG.md`. The researcher
  creates the `step-N-approved` tag on GitHub (Releases → Draft a new release → new tag,
  target = that commit).

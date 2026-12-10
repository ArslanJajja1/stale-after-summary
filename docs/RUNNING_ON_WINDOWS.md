# Running the scripts on your Windows laptop

Paid model calls run on your laptop, because OpenRouter is not reachable from Claude's
sandboxes. Everything here uses PowerShell inside the project folder:

```powershell
cd C:\Users\arslanharoon\Documents\Research\Stale-after-summary
```

## One-time setup

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell says running scripts is disabled, run this once and try again:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Next time, you only need `.venv\Scripts\Activate.ps1`.

Your `.env` file must contain one line `OPENROUTER_API_KEY=sk-or-...`. Never paste the key
into the chat.

## Step 3, part A: free setup check (costs nothing)

```powershell
python scripts\check_setup.py
```

It checks Python, the packages, the token counter and your key (without showing it), shows
your OpenRouter credit, and saves the current model and price list in `runs\`. Tell Claude when
it has finished; Claude can read the saved price list from the `runs` folder (never `.env`).

## Step 3, part B: tests (free)

```powershell
python -m pytest -q
```

All tests should pass.

## Step 3, part C: filler pilot (paid, only after you approve the cost)

First the free estimate:

```powershell
python scripts\fill_sessions.py --sessions s006,s079 --dry-run
```

Then, if you approve, the paid run with a spending cap. The script asks you to type `yes`:

```powershell
python scripts\fill_sessions.py --sessions s006,s079 --max-usd 0.25
python scripts\check_sessions.py
python scripts\preview_session.py s006
python scripts\preview_session.py s079
```

The pilot uses two short development sessions from different topics (travel and health; the
health topic has the strictest leak filter).

## Step 3, part D: filler for all 120 sessions (paid, only after you approve the cost)

Before you start, plug the laptop in and stop it from sleeping (Settings > System > Power >
Screen and sleep: "Never" while plugged in). The run takes about 3 hours.

```powershell
python scripts\fill_sessions.py --split all --overwrite --dry-run
python scripts\fill_sessions.py --split all --overwrite --max-usd 5
python scripts\check_sessions.py
```

`--overwrite` re-writes the two pilot sessions with the final code. If the run stops (cap,
internet, sleep), continue with the same command **without** `--overwrite`; finished calls come
from `runs\cache\` and are not paid again.

The preview is written to `results\previews\`. If a run stops early (cap reached, internet
problem), run the same command again: finished calls are read from `runs\cache\` and are not
paid again.

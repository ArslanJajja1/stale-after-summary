"""Check written sessions for leaks, length and position drift (free).

    python scripts/check_sessions.py              # data/sessions
    python scripts/check_sessions.py --placeholder
"""
from __future__ import annotations

import argparse
from collections import Counter

from _common import PLACEHOLDER, SESSIONS, load_cfg, read_json

from stale import checks


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--placeholder", action="store_true")
    args = ap.parse_args()
    folder = PLACEHOLDER if args.placeholder else SESSIONS
    files = sorted(folder.glob("s[0-9][0-9][0-9].json"))
    if not files:
        raise SystemExit(f"No sessions in {folder}")
    cfg = load_cfg()
    n_err, n_warn, totals = 0, 0, Counter()
    for f in files:
        sess = read_json(f)
        errs, warns = checks.check_session(sess, cfg)
        n_err += len(errs)
        n_warn += len(warns)
        for e in errs[:5]:
            print("ERROR  ", e)
        for w in warns[:3]:
            if "placeholder" not in w:
                print("warning", w)
        fl = sess.get("filler", {})
        totals["calls"] += fl.get("calls", 0)
        totals["rejected"] += fl.get("rejected", 0)
        totals["cost_micro_usd"] += round(1e6 * fl.get("cost_usd", 0.0))
        totals["tokens"] += sum(s["tokens"] for s in sess["segments"])
    print(f"\n{len(files)} sessions, {totals['tokens']:,} tokens, {totals['calls']} filler calls, "
          f"{totals['rejected']} rejected exchanges, ${totals['cost_micro_usd'] / 1e6:.4f}")
    print(f"{n_err} errors, {n_warn} warnings")
    raise SystemExit(1 if n_err else 0)


if __name__ == "__main__":
    main()

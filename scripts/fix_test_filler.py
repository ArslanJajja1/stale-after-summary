"""Apply the recorded filler fixes to the test sessions (free; PREREGISTRATION 13.2 item 23).

    python scripts/fix_test_filler.py --check    # show what would change
    python scripts/fix_test_filler.py            # apply, then run scripts/pack_sessions.py

Reading two development sessions in full (Step 6) and a scan of all sessions found (a) English
filler with stray Chinese words mixed in by the filler model and (b) one test session (s023) whose
filler, in the same user message as a fact, says "oops ignore that number.", which a reader could
take as withdrawing the fact. The edits are listed in data/fixes/test_filler_fixes.json:
each replaces one whitespace-delimited token (or one exact text) in one filler part of one
message. Only filler parts of test sessions change; fact parts never change. Afterwards the
script recounts each edited segment's tokens and the fact positions exactly as the filler step
does (src/stale/filler.py), and checks that no non-Latin characters are left in test filler.
"""
from __future__ import annotations

import argparse
import json
import re

from _common import ROOT, SESSIONS, read_json, write_json

from stale import tokens

FIXES = ROOT / "data" / "fixes" / "test_filler_fixes.json"
NON_LATIN = re.compile(r"[　-〿㐀-鿿぀-ヿ가-힯＀-￯"
                       r"Ѐ-ӿ֐-ۿऀ-෿฀-๿]")


def recount(session: dict, seg: dict) -> None:
    """Segment tokens and actual fact positions, as in src/stale/filler.py."""
    chains = {c["chain_id"]: c for c in session["chains"]}
    msgs = seg["messages"]
    running, total = 0, tokens.count_messages(msgs)
    for i, m in enumerate(msgs):
        if m["role"] == "user":
            for ref in m.get("facts", []):
                ment = chains[ref["chain_id"]]["mentions"][ref["mention"]]
                ment["message_index"] = i
                ment["actual_frac"] = round(running / total, 4)
        running += tokens.count(m["content"]) + 4
    seg["tokens"] = total


def apply(session: dict, edits: list[dict]) -> int:
    segs = {s["index"]: s for s in session["segments"]}
    touched = set()
    # apply from the end of each part backwards, so earlier offsets stay valid
    for e in sorted(edits, key=lambda e: (e["segment"], e["message"], e["part"], -e["offset"])):
        seg = segs[e["segment"]]
        m = seg["messages"][e["message"]]
        p = m["parts"][e["part"]]
        if p["kind"] != "filler":
            raise SystemExit(f"{e['id']}: not a filler part")
        t, o = p["text"], e["offset"]
        if t[o:o + len(e["old"])] != e["old"]:
            raise SystemExit(f"{e['id']}: text at offset does not match {e['old']!r}")
        p["text"] = t[:o] + e["new"] + t[o + len(e["old"]):]
        m["content"] = "\n\n".join(x["text"] for x in m["parts"])
        touched.add(e["segment"])
    for k in touched:
        recount(session, segs[k])
    return len(touched)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="show the edits; change nothing")
    args = ap.parse_args()
    fixes = read_json(FIXES)
    by_sid: dict[str, list] = {}
    for e in fixes["edits"]:
        by_sid.setdefault(e["id"].split(":")[0], []).append(e)
    n_edits = n_segs = 0
    for sid, edits in sorted(by_sid.items()):
        path = SESSIONS / f"{sid}.json"
        s = read_json(path)
        if s["split"] != "test":
            raise SystemExit(f"{sid} is not a test session")
        if args.check:
            for e in edits:
                print(f"{e['id']}: {e['old']!r} -> {e['new']!r}")
            continue
        n_segs += apply(s, edits)
        n_edits += len(edits)
        left = [m["content"] for seg in s["segments"] for m in seg["messages"]
                for p in m["parts"] if p["kind"] == "filler" and NON_LATIN.search(p["text"])]
        if left:
            raise SystemExit(f"{sid}: non-Latin characters left after the fixes")
        write_json(path, s)
    if not args.check:
        print(f"Applied {n_edits} edits in {len(by_sid)} test sessions ({n_segs} segments "
              f"recounted). Now run: python scripts/pack_sessions.py")


if __name__ == "__main__":
    main()

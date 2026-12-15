"""Build the data release (Step 10): one zip of the processed run outputs, for Zenodo.

Free, no API calls. Packs, under one top folder:

    experiment/        runs/experiment: every summary, reader answer, judge label, baseline,
                       manifest and the analysis tables (the paper's numbers)
    judge_validation/  runs/judge_validation: the 208 validation items, the judge's labels and
                       the two AI reference label sets
    pilot/             runs/step6_pilot: the pilot on 12 development sessions
    spend.jsonl        one line per paid call: model, provider, tokens, cost
    README.md          the data card (docs/DATA_RELEASE.md)
    MANIFEST.sha256    SHA-256 of every file above

Changes made to the copies, and only to the copies:
- reference A (`hand_labels_*.json`): the "labeler" field holds the name the researcher typed into
  the labelling tool; it is replaced by a description;
- reference B (xAI Grok 4.7) is left out, because xAI's terms may not allow sharing its output:
  its label file and the Markdown validation reports (which list its labels item by item) are
  not packed, and in the JSON validation summary its labels and quotes for the disagreement items
  read "withheld" (all agreement figures are kept);
- spend.jsonl: the OpenRouter generation ID (account metadata) is removed from every line.
Nothing else is edited. The script stops if any text file contains a local folder path or
something that looks like an API key.

    python scripts/package_release.py
    -> release/stale-after-summary-runs-v1.zip   (upload this file to Zenodo)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

from _common import ROOT, RUNS

NAME = "stale-after-summary-runs-v1"
PARTS = [("experiment", RUNS / "experiment"), ("judge_validation", RUNS / "judge_validation"),
         ("pilot", RUNS / "step6_pilot")]
FILES = [("spend.jsonl", RUNS / "spend.jsonl"),
         ("README.md", ROOT / "docs" / "DATA_RELEASE.md")]
SKIP_SUFFIXES = (".lock", ".tmp")
REFERENCE_A = re.compile(r"hand_labels_[0-9a-f]+_.*\.json$")
REFERENCE_A_LABELER = "researcher, entering labels made with Claude Opus 5.5 (reference A)"
LEAVE_OUT = re.compile(r"judge_validation/(labelling/reference_x-ai__grok-[^/]*\.json"
                       r"|validation/[^/]*\.md)$")  # the .md reports list reference B per item
VALIDATION = re.compile(r"judge_validation/validation/[^/]*\.json$")
WITHHELD = "withheld (xAI Grok 4.7 output; xAI's terms may not allow sharing it)"
BAD = [re.compile(rb"sk-or-v1-[A-Za-z0-9]{16,}"), re.compile(rb"sk-ant-[A-Za-z0-9_-]{16,}"),
       re.compile(rb"[A-Za-z]:[/\\]{1,2}Users[/\\]{1,2}", re.I),
       re.compile(rb"(?:^|[\s\"'(=])/(?:home|Users)/[A-Za-z_][\w.-]*/")]  # a path, not "work/home/me"
STAMP = (2026, 12, 15, 0, 0, 0)  # fixed time stamp, so the zip is the same on every build


def files() -> list[tuple[str, Path]]:
    out = []
    for prefix, folder in PARTS:
        for p in sorted(folder.rglob("*")):
            arc = f"{prefix}/{p.relative_to(folder).as_posix()}"
            if p.is_file() and not p.name.endswith(SKIP_SUFFIXES) and not LEAVE_OUT.search(arc):
                out.append((arc, p))
    out += [(a, p) for a, p in FILES]
    return out


def content(arc: str, path: Path) -> bytes:
    data = path.read_bytes()
    if REFERENCE_A.search(arc):
        d = json.loads(data.decode("utf-8"))
        d["labeler"] = REFERENCE_A_LABELER
        data = json.dumps(d, ensure_ascii=False, indent=1).encode("utf-8")
    elif VALIDATION.search(arc):
        d = json.loads(data.decode("utf-8"))
        for item in d.get("disagreements", []):
            for k in ("ref_b", "ref_b_evidence"):
                if k in item:
                    item[k] = WITHHELD
        data = json.dumps(d, ensure_ascii=False, indent=1).encode("utf-8")
    elif arc == "spend.jsonl":
        lines = []
        for line in data.decode("utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                row.pop("generation_id", None)
                lines.append(json.dumps(row, ensure_ascii=False))
        data = ("\n".join(lines) + "\n").encode("utf-8")
    if b"grok" in data.lower() and arc.startswith("judge_validation/") and b"withheld" not in data:
        raise SystemExit(f"stopped: {arc} still holds Grok output")
    for pat in BAD:
        m = pat.search(data)
        if m:
            raise SystemExit(f"stopped: {arc} contains {m.group(0)[:24]!r}")
    return data


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(ROOT / "release"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    zpath = out / f"{NAME}.zip"
    manifest = []
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for arc, path in files():
            data = content(arc, path)
            manifest.append(f"{hashlib.sha256(data).hexdigest()}  {arc}")
            info = zipfile.ZipInfo(f"{NAME}/{arc}", date_time=STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
        info = zipfile.ZipInfo(f"{NAME}/MANIFEST.sha256", date_time=STAMP)
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, ("\n".join(manifest) + "\n").encode("utf-8"))
    digest = hashlib.sha256(zpath.read_bytes()).hexdigest()
    print(f"{zpath.relative_to(ROOT).as_posix()}: {len(manifest) + 1} files, "
          f"{zpath.stat().st_size / 1e6:.1f} MB, SHA-256 {digest}")


if __name__ == "__main__":
    main()

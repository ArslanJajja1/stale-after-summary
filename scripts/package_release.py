"""Build the data release (Step 10): one zip of the processed run outputs, for Zenodo.

Free, no API calls. Packs, under one top folder, with the same names as under runs/ (so the
folders can be moved into runs/ as they are):

    experiment/        every summary, reader answer, judge label, baseline, manifest and the
                       analysis tables (the paper's main numbers)
    judge_validation/  the 208 validation items, the judge's labels and the two AI reference
                       label sets
    step6_pilot/       the pilot on 12 development sessions
    step6_length/      the length test of the length-matched control
    checks/            small development checks (smoke test, provider tiers, reader hosts,
                       judge settings, Gemini Flash-Lite)
    spend.jsonl        one line per paid call: model, provider, tokens, cost
    README.md          the data card (docs/DATA_RELEASE.md)
    MANIFEST.sha256    SHA-256 of every file above

Changes made to the copies, and only to the copies:
- reference A (`hand_labels_*.json`): the "labeler" field and the "who" field of every label hold
  the name the researcher typed into the labelling tool; both are replaced by a description;
- spend.jsonl: the OpenRouter generation ID (account metadata) is removed from every line.
Nothing else is edited. The script stops if any file contains a local folder path, something
that looks like an API key or an OpenRouter generation ID, or (outside README.md) an author's name.


    python scripts/package_release.py
    -> release/stale-after-summary-runs-v2.zip   (upload this file to Zenodo)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

from _common import ROOT, RUNS

NAME = "stale-after-summary-runs-v2"
PARTS = [(name, RUNS / name) for name in
         ("experiment", "judge_validation", "step6_pilot", "step6_length", "checks")]
FILES = [("spend.jsonl", RUNS / "spend.jsonl"),
         ("README.md", ROOT / "docs" / "DATA_RELEASE.md")]
SKIP_SUFFIXES = (".lock", ".tmp")
REFERENCE_A = re.compile(r"hand_labels_[0-9a-f]+_.*\.json$")
REFERENCE_A_LABELER = "researcher, entering labels made with Claude Opus 5.5 (reference A)"
BAD = [re.compile(rb"sk-or-v1-[A-Za-z0-9]{16,}"), re.compile(rb"sk-ant-[A-Za-z0-9_-]{16,}"),
       re.compile(rb"[A-Za-z]:[/\\]{1,2}Users[/\\]{1,2}", re.I),
       re.compile(rb"(?:^|[\s\"'(=])/(?:home|Users)/[A-Za-z_][\w.-]*/"),  # a path, not "work/home/me"
       re.compile(rb"\bgen-[0-9A-Za-z]{8,}")]  # OpenRouter generation IDs
NAMES = re.compile(rb"arslan|haroo[nm]|mustaqeem|\banam\b", re.I)  # allowed only in README.md
STAMP = (2026, 12, 15, 0, 0, 0)  # fixed time stamp, so the zip is the same on every build


def files() -> list[tuple[str, Path]]:
    out = []
    for prefix, folder in PARTS:
        for p in sorted(folder.rglob("*")):
            arc = f"{prefix}/{p.relative_to(folder).as_posix()}"
            if p.is_file() and not p.name.endswith(SKIP_SUFFIXES):
                out.append((arc, p))
    out += [(a, p) for a, p in FILES]
    return out


def content(arc: str, path: Path) -> bytes:
    data = path.read_bytes()
    if REFERENCE_A.search(arc):
        d = json.loads(data.decode("utf-8"))
        d["labeler"] = REFERENCE_A_LABELER
        for label in d["labels"].values():
            if "who" in label:
                label["who"] = REFERENCE_A_LABELER
        data = json.dumps(d, ensure_ascii=False, indent=1).encode("utf-8")
    elif arc == "spend.jsonl":
        lines = []
        for line in data.decode("utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                row.pop("generation_id", None)
                lines.append(json.dumps(row, ensure_ascii=False))
        data = ("\n".join(lines) + "\n").encode("utf-8")
    for pat in BAD + ([] if arc == "README.md" else [NAMES]):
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

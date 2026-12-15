"""Build the arXiv source package (Step 10) and check that it compiles on its own.

Free. Packs what the paper needs as release/stale-after-summary-arxiv.tar.gz: main.tex,
sections/, tables/, the four figure PDFs, the ACL style files and main.bbl (arXiv does not run
BibTeX, so the bibliography is sent ready-made). Then it unpacks the archive in a temporary
folder, compiles it three times with pdflatex and reports the page count, so a missing file
shows up here and not on arXiv. Fixed time stamps (tar and gzip headers) make the archive the
same on every build of the same files.

    cd paper && latexmk -pdf main.tex        # first, so that main.bbl is current
    python scripts/make_arxiv.py
"""
from __future__ import annotations

import gzip
import io
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from _common import ROOT

PAPER = ROOT / "paper"
OUT = ROOT / "release"
STAMP = 1797292800  # 2026-12-15 00:00 UTC, fixed so the archive is the same on every build


def needed() -> list[Path]:
    files = [PAPER / "main.tex", PAPER / "main.bbl", PAPER / "acl.sty",
             PAPER / "acl_natbib.bst"]
    files += sorted((PAPER / "sections").glob("*.tex"))
    files += sorted((PAPER / "tables").glob("*.tex"))
    text = "\n".join(p.read_text(encoding="utf-8") for p in files if p.suffix == ".tex")
    for fig in sorted(set(re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", text))):
        files.append(PAPER / fig)
    missing = [p for p in files if not p.exists()]
    if missing:
        raise SystemExit(f"missing: {[p.relative_to(ROOT).as_posix() for p in missing]}")
    if (PAPER / "main.bbl").stat().st_mtime < (PAPER / "refs.bib").stat().st_mtime:
        raise SystemExit("main.bbl is older than refs.bib: run latexmk in paper/ first")
    return files


def pages(log: str) -> int:
    m = re.search(r"Output written on \S+ \((\d+) pages", log.replace("\n", ""))
    return int(m.group(1)) if m else -1


def main() -> None:
    files = needed()
    OUT.mkdir(exist_ok=True)
    tgz = OUT / "stale-after-summary-arxiv.tar.gz"

    def clean(info: tarfile.TarInfo) -> tarfile.TarInfo:
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        info.mtime = STAMP
        return info

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for p in files:
            tar.add(p, arcname=p.relative_to(PAPER).as_posix(), filter=clean)
    with open(tgz, "wb") as fh:  # no file name and a fixed time in the gzip header
        with gzip.GzipFile(filename="", mode="wb", fileobj=fh, mtime=STAMP) as gz:
            gz.write(buf.getvalue())
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(tgz) as tar:
            tar.extractall(tmp, filter="data")
        for _ in range(3):
            r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "main.tex"], cwd=tmp,
                               capture_output=True, text=True, encoding="utf-8",
                               errors="replace")
        log = (Path(tmp) / "main.log").read_text(encoding="utf-8", errors="replace")
        errors = [line for line in log.splitlines() if line.startswith("!")]
        undefined = "There were undefined" in log
        rerun = "Rerun to get" in log or "may have changed. Rerun" in log
        built = Path(tmp, "main.pdf").exists()
        n = pages(log)
    print(f"{tgz.relative_to(ROOT).as_posix()}: {len(files)} files, "
          f"{tgz.stat().st_size / 1e6:.2f} MB")
    print(f"test build: {'ok' if built and not errors else 'FAILED'}, {n} pages, "
          f"errors {len(errors)}, undefined references {'yes' if undefined else 'no'}, "
          f"rerun needed {'yes' if rerun else 'no'}")
    if errors or not built or undefined or rerun:
        raise SystemExit("\n".join(errors[:10]) or "build failed")


if __name__ == "__main__":
    main()

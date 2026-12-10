"""Shared helpers for the scripts: project paths, config loading, safe console output."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

try:  # Windows consoles can choke on unusual characters; never crash on printing
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
except AttributeError:
    pass

SKELETONS = ROOT / "data" / "skeletons"
SESSIONS = ROOT / "data" / "sessions"
PLACEHOLDER = ROOT / "data" / "sessions_placeholder"
RUNS = ROOT / "runs"


def load_cfg() -> dict:
    import yaml

    return yaml.safe_load((ROOT / "configs" / "generation.yaml").read_text(encoding="utf-8"))


def read_json(path: Path) -> dict:
    path = Path(path)
    if path.suffix == ".gz":
        import gzip

        with gzip.open(path, "rt", encoding="utf-8") as f:
            return json.load(f)
    return json.loads(path.read_text(encoding="utf-8"))


def session_files(folder: Path) -> list[Path]:
    """Session files in a folder: sXXX.json, or the compressed sXXX.json.gz kept in git."""
    plain = {p.name[:4]: p for p in folder.glob("s[0-9][0-9][0-9].json")}
    packed = {p.name[:4]: p for p in folder.glob("s[0-9][0-9][0-9].json.gz")}
    return [plain.get(k) or packed[k] for k in sorted(set(plain) | set(packed))]


def write_json(path: Path, data, indent: int | None = 1) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=indent), encoding="utf-8")
    tmp.replace(path)


def load_skeletons(split: str = "all", ids: list[str] | None = None) -> list[dict]:
    files = sorted(SKELETONS.glob("s[0-9][0-9][0-9].json"))
    if not files:
        sys.exit("No skeletons found. Run:  python scripts/make_skeletons.py")
    sks = [read_json(f) for f in files]
    if ids:
        sks = [s for s in sks if s["session_id"] in ids]
    elif split != "all":
        sks = [s for s in sks if s["split"] == split]
    return sks

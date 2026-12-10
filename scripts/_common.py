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


def key_spend_left() -> float | None:
    """What the API key may still spend before its own limit (free call; None if no limit)."""
    import httpx

    from stale.llm import BASE_URL, load_api_key

    try:
        key = load_api_key(ROOT / ".env")
        d = httpx.get(f"{BASE_URL}/key", headers={"Authorization": f"Bearer {key}"},
                      timeout=30).json().get("data", {})
    except Exception:  # noqa: BLE001 - this check is only advisory
        return None
    if d.get("limit") is None:
        return None
    rem = d.get("limit_remaining")
    return rem if rem is not None else d["limit"] - (d.get("usage") or 0)


def confirm_spend(max_usd: float | None, estimate_usd: float) -> bool:
    """The safety steps before any paid run: a cap, a key-limit check and a typed yes."""
    if max_usd is None:
        raise SystemExit("Paid run: please set a spending cap, e.g. --max-usd 0.50")
    if estimate_usd > max_usd:
        print(f"Note: the estimate is above your cap (${max_usd:.2f}); the run will stop at the "
              "cap and can be resumed later without paying twice.")
    left = key_spend_left()
    if left is not None and left < max_usd:
        print(f"Warning: your OpenRouter key can only spend about ${left:.2f} more before its own "
              "limit. Raise the key limit on openrouter.ai (Settings > API Keys) or lower --max-usd.")
    answer = input(f"This run may spend up to ${max_usd:.2f}. Type yes to start: ")
    if answer.strip().lower() != "yes":
        print("Cancelled. Nothing was spent.")
        return False
    return True


def load_sessions(split: str = "all", ids: list[str] | None = None) -> list[dict]:
    """The written sessions (data/sessions), filtered by split or by id."""
    files = session_files(SESSIONS)
    if not files:
        sys.exit("No sessions found in data/sessions.")
    out = []
    for f in files:
        sid = f.name[:4]
        if ids and sid not in ids:
            continue
        s = read_json(f)
        if not ids and split != "all" and s["split"] != split:
            continue
        out.append(s)
    if ids:
        missing = set(ids) - {s["session_id"] for s in out}
        if missing:
            sys.exit(f"Unknown session id(s): {', '.join(sorted(missing))}")
    return out


def git_commit() -> str | None:
    import subprocess

    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, timeout=10).stdout.strip() or None
    except Exception:  # noqa: BLE001 - not a git folder (e.g. a copied project folder)
        return None

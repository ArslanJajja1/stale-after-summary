import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture(scope="session")
def cfg():
    return yaml.safe_load((ROOT / "configs" / "generation.yaml").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def dataset(cfg):
    from stale import design

    return design.build_dataset(cfg)

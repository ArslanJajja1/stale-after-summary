import sys

from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))

from run_judge import snapshot_text  # noqa: E402


def test_snapshot_text_keeps_only_the_snapshot():
    s = "<scratchpad>\nold budget 500\n</scratchpad>\n\n<state_snapshot>\nbudget 700\n</state_snapshot>"
    assert snapshot_text(s) == "<state_snapshot>\nbudget 700\n</state_snapshot>"


def test_snapshot_text_without_scratchpad_or_snapshot():
    assert snapshot_text("<state_snapshot>x</state_snapshot>") is None  # nothing to relabel
    assert snapshot_text("<scratchpad>notes</scratchpad> plain text") is None


def test_snapshot_text_unclosed_scratchpad_and_snapshot():
    assert snapshot_text("<scratchpad>a <state_snapshot>b </state_snapshot>") == \
        "<state_snapshot>b </state_snapshot>"
    assert snapshot_text("<scratchpad>a</scratchpad><state_snapshot>b") == "<state_snapshot>b"

import sys

from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))

from run_judge import keep_file, repeat_salt, snapshot_text  # noqa: E402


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


def test_repeat_salt_leaves_the_main_run_unchanged():
    # without a repeat tag the salts are those of the main run, so its cache still applies
    assert repeat_salt(None, 0) == ""
    assert repeat_salt(None, 1) == "retry1"
    # with a tag every call gets a new cache key, retries included
    assert repeat_salt("repeat1", 0) == "repeat1"
    assert repeat_salt("repeat1", 1) == "repeat1|retry1"


def test_keep_file_filters():
    d = {"model": "a/m", "session_id": "s003", "replicate": "2"}
    assert keep_file(d, None)
    assert keep_file(d, {"models": None, "sessions": None, "replicates": None})
    assert keep_file(d, {"models": {"a/m"}, "sessions": {"s003"}, "replicates": {2}})
    assert not keep_file(d, {"models": {"b/m"}})
    assert not keep_file(d, {"sessions": {"s012"}})
    assert not keep_file(d, {"replicates": {1}})
    assert keep_file({"model": "a/m", "session_id": "s003"}, {"replicates": {1}})  # default rep 1

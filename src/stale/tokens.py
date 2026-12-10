"""Token counting.

Lengths and positions are measured in tokens of the ``o200k_base`` encoding (tiktoken). Every
model tokenizes differently, so these counts are a shared, model-neutral ruler, not the exact
count any one model sees. If tiktoken or its encoding file is unavailable (for example in an
offline sandbox), a rough fallback of one token per four characters is used, and the method is
recorded in every file, so the two are never mixed by accident.
"""

from __future__ import annotations

_ENC = None
_METHOD = None


def _init() -> None:
    global _ENC, _METHOD
    if _METHOD is not None:
        return
    try:
        import tiktoken

        _ENC = tiktoken.get_encoding("o200k_base")
        _METHOD = "tiktoken:o200k_base"
    except Exception:  # noqa: BLE001 - any failure means we fall back
        _ENC = None
        _METHOD = "approx:chars/4"


def method() -> str:
    _init()
    return _METHOD


def count(text: str) -> int:
    _init()
    if _ENC is not None:
        return len(_ENC.encode(text, disallowed_special=()))
    return max(1, round(len(text) / 4))


def count_messages(messages: list[dict]) -> int:
    """Tokens of a list of chat messages, with a small per-message overhead (4 tokens)."""
    return sum(count(m["content"]) + 4 for m in messages)

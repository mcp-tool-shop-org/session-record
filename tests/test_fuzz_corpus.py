"""Deterministic seed corpus and edge-case regression tests for the Atheris fuzz target."""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzz.fuzz_session_record import TestOneInput

from session_record.grok import turns_from_grok_jsonl
from session_record.store import RecordError, RecordStore, parse_address

CORPUS_SEEDS: tuple[bytes, ...] = (
    b"",
    b"alpha",
    b"alpha/turns/0",
    b"alpha/turns/\xc2\xb2",
    b"alpha/turns/999999999999999999999999999999",
    b"alpha/sections/decision-1",
    b"../traversal/attempt",
    b"alpha/turns/-1",
    b"\xff\xfe\x00invalid-utf8-\x80\x81",
    b"abc\x00def",
    b'""quoted"" fts5 OR AND NOT * ^',
    b"--project widgets --limit 5 --replace",
    b"--limit not-an-int --unknown",
    b"[" * 1500,
    (
        json.dumps({"type": "system", "content": "skip system"})
        + "\n"
        + json.dumps({"type": "reasoning", "encrypted_content": "blob"})
        + "\n"
        + json.dumps(
            {
                "type": "assistant",
                "content": "Checking file",
                "tool_calls": [
                    {"id": "c1", "name": "read_file", "arguments": {"path": "README.md"}}
                ],
            }
        )
        + "\n"
        + json.dumps({"type": "tool_result", "tool_call_id": "c1", "content": "ok line"})
        + "\n"
        + json.dumps({"type": "user", "content": [{"type": "text", "text": "ship it"}]})
    ).encode("utf-8"),
    json.dumps(
        {
            "session_id": "seed-1",
            "title": "Fuzz Seed Session",
            "project": "hardening",
            "host": "grok",
            "turns": [
                {"ordinal": 0, "role": "user", "text": "Verify boundary checks."},
                {
                    "ordinal": 1,
                    "role": "tool",
                    "tool_name": "pytest",
                    "text": "57 passed with strict warnings",
                },
            ],
            "sections": [
                {
                    "slug": "verdict",
                    "kind": "decision",
                    "title": "Verdict",
                    "body": "Keep strict bounds.",
                    "source_ordinal": 1,
                }
            ],
        }
    ).encode("utf-8"),
    json.dumps(
        {
            "session_id": "BAD_UPPER",
            "title": "",
            "turns": [{"ordinal": 1 << 70, "role": "user", "text": "overflow"}],
        }
    ).encode("utf-8"),
)


@pytest.mark.parametrize("seed", CORPUS_SEEDS)
def test_fuzz_seed_corpus(seed: bytes) -> None:
    TestOneInput(seed)


def test_fuzz_deterministic_mutations() -> None:
    rng = random.Random(20261208)
    alphabet = list(CORPUS_SEEDS)
    for _ in range(100):
        base = bytearray(rng.choice(alphabet))
        if base:
            idx = rng.randrange(len(base))
            base[idx] ^= rng.randrange(1, 256)
        else:
            base.extend(rng.randbytes(16))
        TestOneInput(bytes(base))


def test_oversized_input_is_ignored_cleanly() -> None:
    TestOneInput(b"a" * 70_000)


def test_unicode_superscript_and_64bit_overflow_addresses_rejected(tmp_path: Path) -> None:
    with pytest.raises(RecordError) as unicode_digit:
        parse_address("alpha/turns/\u00b2")
    assert unicode_digit.value.code == "bad_address"

    with pytest.raises(RecordError) as huge_ordinal:
        parse_address(f"alpha/turns/{1 << 64}")
    assert huge_ordinal.value.code == "bad_address"

    store = RecordStore(tmp_path / "bounds.sqlite")
    with pytest.raises(RecordError) as huge_turn:
        store.file_session(
            "alpha",
            "Bounds",
            [{"ordinal": 1 << 64, "role": "user", "text": "too big"}],
        )
    assert huge_turn.value.code == "bad_turn"

    with pytest.raises(RecordError) as huge_pos:
        store.file_session(
            "alpha",
            "Bounds",
            [{"ordinal": 0, "role": "user", "text": "ok"}],
            sections=[
                {
                    "slug": "sec",
                    "kind": "note",
                    "title": "Sec",
                    "body": "ok",
                    "position": 1 << 64,
                }
            ],
        )
    assert huge_pos.value.code == "bad_section"


def test_deeply_nested_jsonl_raises_record_error() -> None:
    with pytest.raises(RecordError) as caught:
        turns_from_grok_jsonl("[" * 1500)
    assert caught.value.code == "bad_transcript"

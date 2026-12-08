#!/usr/bin/env python3
"""Atheris fuzzing harness for session-record parsing, validation, and storage.

Exercises:
- Grok JSONL transcript parsing (`turns_from_grok_jsonl`)
- Address, identifier, and preview helpers (`parse_address`, `check_id`, `preview`)
- CLI option and integer parsing (`_flags`, `_integer`)
- Session filing, section attachment, FTS5 search, and paged referral (`RecordStore`)
"""

from __future__ import annotations

import atexit
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

try:
    import atheris
except ImportError:  # pragma: no cover - atheris ships native wheels for Linux
    atheris = None  # type: ignore[assignment]

if atheris is not None:  # pragma: no cover
    with atheris.instrument_imports():
        from session_record.__main__ import _flags, _integer
        from session_record.grok import turns_from_grok_jsonl
        from session_record.store import (
            PREVIEW_LEN,
            RecordError,
            RecordStore,
            check_id,
            parse_address,
            preview,
        )
else:
    from session_record.__main__ import _flags, _integer
    from session_record.grok import turns_from_grok_jsonl
    from session_record.store import (
        PREVIEW_LEN,
        RecordError,
        RecordStore,
        check_id,
        parse_address,
        preview,
    )

_SCRATCH_DIR: Path | None = None


def _fuzz_store() -> RecordStore:
    global _SCRATCH_DIR
    if _SCRATCH_DIR is None:
        _SCRATCH_DIR = Path(tempfile.mkdtemp(prefix="session-record-fuzz-"))
        atexit.register(shutil.rmtree, _SCRATCH_DIR, ignore_errors=True)
    store = RecordStore(_SCRATCH_DIR / "fuzz.sqlite")
    store.initialize()
    return store


def _exercise_transcript(text: str, store: RecordStore) -> None:
    try:
        turns = turns_from_grok_jsonl(text)
    except RecordError as exc:
        assert exc.code == "bad_transcript"
        return

    for index, turn in enumerate(turns):
        assert turn["ordinal"] == index
        assert turn["role"] in {"user", "assistant", "tool"}
        assert isinstance(turn["text"], str) and turn["text"].strip()
        if turn["role"] == "tool":
            assert isinstance(turn.get("tool_name"), str) and turn["tool_name"]

    if turns and len(turns) <= 32:
        try:
            mapped = store.file_session("fuzz-grok", "Fuzz Transcript", turns, replace=True)
        except RecordError:
            return
        assert mapped["turn_count"] == len(turns)


def _exercise_addresses(text: str, store: RecordStore) -> None:
    short = preview(text)
    assert len(short) <= PREVIEW_LEN
    assert "\n" not in short

    try:
        checked = check_id(text[:80], label="fuzz id")
    except RecordError as exc:
        assert exc.code == "bad_id"
    else:
        assert 1 <= len(checked) <= 64

    try:
        addr = parse_address(text)
    except RecordError as exc:
        assert exc.code in {"bad_address", "bad_id"}
    else:
        assert addr.kind in {"session", "turn", "section"}
        try:
            store.refer(text)
        except RecordError as exc:
            assert exc.code in {"not_found", "bad_address", "bad_id", "bad_page"}


def _exercise_structured_session(text: str, store: RecordStore) -> None:
    try:
        payload: Any = json.loads(text)
    except (json.JSONDecodeError, RecursionError):
        return

    if not isinstance(payload, dict):
        return

    turns = payload.get("turns")
    sections = payload.get("sections")
    if not isinstance(turns, list):
        return
    if sections is not None and not isinstance(sections, list):
        return

    session_id = payload.get("session_id", "fuzz-session")
    title = payload.get("title", "Fuzz Title")
    project = payload.get("project", "")
    host = payload.get("host", "")
    started_at = payload.get("started_at")

    try:
        mapped = store.file_session(
            session_id,  # type: ignore[arg-type]
            title,  # type: ignore[arg-type]
            turns,
            project=project if isinstance(project, str) else "",
            host=host if isinstance(host, str) else "",
            started_at=started_at if isinstance(started_at, str) else None,
            sections=sections,
            replace=True,
        )
    except RecordError:
        return

    sid = mapped["session_id"]
    outline = store.session_map(sid, outline_limit=5)
    assert outline["session_id"] == sid
    referred = store.refer(f"{sid}/turns/{turns[0]['ordinal']}")
    assert referred["session_id"] == sid
    listed = store.list_sessions(limit=5)
    assert isinstance(listed["sessions"], list)


def _exercise_find_and_cli(text: str, store: RecordStore) -> None:
    try:
        result = store.find(text[:200])
    except RecordError as exc:
        assert exc.code in {"bad_query", "bad_page", "not_found"}
    else:
        assert isinstance(result["matches"], list)

    tokens = text.split()[:16]
    try:
        _flags(
            tokens,
            valued=("--project", "--limit", "--offset"),
            switches=("--replace",),
        )
    except ValueError:
        pass

    if tokens:
        try:
            _integer(tokens[0], flag="--limit", default=10)
        except ValueError:
            pass


def TestOneInput(data: bytes) -> None:
    """Fuzz entrypoint invoked by Atheris and deterministic pytest corpus tests."""
    if len(data) > 65_536:
        return
    text = data.decode("utf-8", errors="replace")
    store = _fuzz_store()
    _exercise_addresses(text, store)
    _exercise_transcript(text, store)
    _exercise_structured_session(text, store)
    _exercise_find_and_cli(text, store)


def main() -> int:  # pragma: no cover
    if atheris is None:
        print(
            "atheris is not installed on this platform; run `pytest tests/test_fuzz_corpus.py`.",
            file=sys.stderr,
        )
        return 2
    atheris.Setup(sys.argv, TestOneInput)
    atheris.Fuzz()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

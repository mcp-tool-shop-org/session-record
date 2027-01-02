"""Filing a session from a JSON file, then referring to one address."""

from __future__ import annotations

import json

import pytest

from session_record.__main__ import main
from session_record.server import db_path, record_list, record_map, record_refer, record_section


def _db(tmp_path, monkeypatch):
    monkeypatch.setenv("SESSION_RECORD_DB", str(tmp_path / "record.sqlite"))


def _read(capsys) -> dict:
    return json.loads(capsys.readouterr().out)


def test_file_then_refer_and_list(tmp_path, monkeypatch, capsys) -> None:
    _db(tmp_path, monkeypatch)
    transcript = tmp_path / "session.json"
    transcript.write_text(
        json.dumps(
            {
                "turns": [
                    {"ordinal": 0, "role": "user", "text": "Keep the original error."},
                    {
                        "ordinal": 1,
                        "role": "tool",
                        "tool_name": "pytest",
                        "text": "Error code TS-999",
                    },
                ],
                "sections": [
                    {
                        "slug": "licence",
                        "kind": "decision",
                        "title": "Licence",
                        "body": "Stay MIT.",
                        "source_ordinal": 0,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    assert (
        main(
            [
                "file",
                "alpha",
                "Licence pass",
                str(transcript),
                "--project",
                "widgets",
                "--host",
                "claude",
                "--started-at",
                "2026-04-01T00:00:00+00:00",
            ]
        )
        == 0
    )
    filed = _read(capsys)
    assert filed["address"] == "alpha"
    assert filed["host"] == "claude"
    assert filed["started_at"] == "2026-04-01T00:00:00+00:00"
    assert filed["sections"][0]["source"] == "alpha/turns/0"
    assert "TS-999" not in json.dumps(filed)

    assert main(["refer", "alpha/turns/1"]) == 0
    assert _read(capsys)["text"] == "Error code TS-999"

    assert main(["map", "alpha", "--outline-limit", "1"]) == 0
    mapped = _read(capsys)
    assert mapped["outline"][0]["address"] == "alpha/turns/0"
    assert mapped["outline_truncated"] is True

    assert main(["list", "--project", "widgets", "--limit", "10"]) == 0
    assert _read(capsys)["sessions"][0]["session_id"] == "alpha"


def test_file_replace_and_bad_shapes(tmp_path, monkeypatch, capsys) -> None:
    _db(tmp_path, monkeypatch)
    first = tmp_path / "first.json"
    first.write_text(
        json.dumps({"turns": [{"ordinal": 0, "role": "user", "text": "one"}]}),
        encoding="utf-8",
    )
    second = tmp_path / "second.json"
    second.write_text(
        json.dumps({"turns": [{"ordinal": 0, "role": "user", "text": "two"}]}),
        encoding="utf-8",
    )
    assert main(["file", "alpha", "First", str(first)]) == 0
    _read(capsys)
    assert main(["file", "alpha", "Second", str(second), "--replace"]) == 0
    assert _read(capsys)["title"] == "Second"
    assert main(["refer", "alpha/turns/0"]) == 0
    assert _read(capsys)["text"] == "two"

    not_turns = tmp_path / "not-turns.json"
    not_turns.write_text(json.dumps({"turns": {}}), encoding="utf-8")
    assert main(["file", "beta", "T", str(not_turns)]) == 1
    assert _read(capsys)["error"]["code"] == "bad_file"

    not_sections = tmp_path / "not-sections.json"
    not_sections.write_text(
        json.dumps({"turns": [{"ordinal": 0, "role": "user", "text": "x"}], "sections": {}}),
        encoding="utf-8",
    )
    assert main(["file", "beta", "T", str(not_sections)]) == 1
    assert _read(capsys)["error"]["code"] == "bad_file"
    assert main(["list", "--limit"]) == 1
    assert "needs a value" in _read(capsys)["error"]["message"]


def test_file_rejects_a_transcript_without_turns(tmp_path, monkeypatch, capsys) -> None:
    _db(tmp_path, monkeypatch)
    path = tmp_path / "empty.json"
    path.write_text("[]", encoding="utf-8")
    assert main(["file", "alpha", "Title", str(path)]) == 1
    assert _read(capsys)["error"]["code"] == "bad_file"


def test_file_usage_and_unknown_command(capsys) -> None:
    assert main(["file"]) == 2
    assert "usage:" in capsys.readouterr().err
    assert main(["map"]) == 2
    map_usage = capsys.readouterr().err
    assert "--outline-offset" in map_usage
    assert "--outline-limit" in map_usage
    assert main(["nope"]) == 2
    assert "Unknown command" in capsys.readouterr().err
    assert main(["--help"]) == 0
    help_text = capsys.readouterr().out
    assert "session-record file" in help_text
    assert "--outline-offset" in help_text
    assert "session/turns/N" in help_text
    assert "session/sections/slug" in help_text
    assert "at least 3 characters" in help_text
    assert "session-record section" in help_text
    assert "--offset" in help_text
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.startswith("session-record 0.1.0")


def test_bad_number_and_bad_file_say_what_to_fix(tmp_path, monkeypatch, capsys) -> None:
    _db(tmp_path, monkeypatch)
    assert main(["list", "--limit", "nope"]) == 1
    error = _read(capsys)["error"]
    assert error["code"] == "bad_file"
    assert error["message"] == "--limit needs a whole number"

    assert main(["map", "alpha", "--outline-offset", "1.5"]) == 1
    error = _read(capsys)["error"]
    assert error["code"] == "bad_file"
    assert error["message"] == "--outline-offset needs a whole number"

    session = tmp_path / "session.json"
    session.write_text("not json", encoding="utf-8")
    assert main(["file", "alpha", "Title", str(session)]) == 1
    error = _read(capsys)["error"]
    assert error["code"] == "bad_file"
    assert error["message"] == "The session file is not JSON. Check line 1."

    session.write_bytes(b"\xff")
    assert main(["file", "alpha", "Title", str(session)]) == 1
    error = _read(capsys)["error"]
    assert error["code"] == "bad_file"
    assert error["message"] == "The session file must be UTF-8."

    sections = tmp_path / "sections.json"
    sections.write_text("{", encoding="utf-8")
    transcript = tmp_path / "chat_history.jsonl"
    transcript.write_text(
        json.dumps({"type": "user", "content": "hello from the handoff"}) + "\n",
        encoding="utf-8",
    )
    assert (
        main(["handoff", "grok", "alpha", "T", str(transcript), "--sections", str(sections)]) == 1
    )
    error = _read(capsys)["error"]
    assert error["code"] == "bad_file"
    assert error["message"] == "The sections file is not JSON. Check line 1."

    sections.write_bytes(b"\xff")
    assert (
        main(["handoff", "grok", "alpha", "T", str(transcript), "--sections", str(sections)]) == 1
    )
    error = _read(capsys)["error"]
    assert error["code"] == "bad_file"
    assert error["message"] == "The sections file must be UTF-8."


def test_section_and_offsets_continue(tmp_path, monkeypatch, capsys) -> None:
    _db(tmp_path, monkeypatch)
    assert main(["section"]) == 2
    assert "usage:" in capsys.readouterr().err

    first = tmp_path / "first.json"
    first.write_text(
        json.dumps(
            {
                "turns": [
                    {"ordinal": 0, "role": "user", "text": "TOKEN one"},
                    {"ordinal": 1, "role": "user", "text": "TOKEN two"},
                ]
            }
        ),
        encoding="utf-8",
    )
    second = tmp_path / "second.json"
    second.write_text(
        json.dumps({"turns": [{"ordinal": 0, "role": "user", "text": "other session"}]}),
        encoding="utf-8",
    )
    assert main(["file", "alpha", "First", str(first), "--project", "widgets"]) == 0
    _read(capsys)
    assert main(["file", "beta", "Second", str(second), "--project", "widgets"]) == 0
    _read(capsys)

    assert (
        main(
            [
                "section",
                "alpha",
                "licence",
                "decision",
                "Licence",
                "Stay MIT.",
                "--source",
                "0",
            ]
        )
        == 0
    )
    named = _read(capsys)
    assert named["address"] == "alpha/sections/licence"
    assert named["source"] == "alpha/turns/0"
    assert main(["refer", "alpha/sections/licence"]) == 0
    assert _read(capsys)["body"] == "Stay MIT."

    assert main(["find", "TOKEN", "--project", "widgets", "--limit", "1"]) == 0
    found = _read(capsys)
    assert found["truncated"] is True
    assert found["next_offset"] == 1
    assert (
        main(
            [
                "find",
                "TOKEN",
                "--project",
                "widgets",
                "--limit",
                "1",
                "--offset",
                str(found["next_offset"]),
            ]
        )
        == 0
    )
    rest = _read(capsys)
    assert rest["truncated"] is False
    assert rest["next_offset"] is None
    assert rest["matches"][0]["address"] != found["matches"][0]["address"]

    assert main(["list", "--project", "widgets", "--limit", "1"]) == 0
    listed = _read(capsys)
    assert listed["truncated"] is True
    assert listed["next_offset"] == 1
    assert (
        main(
            ["list", "--project", "widgets", "--limit", "1", "--offset", str(listed["next_offset"])]
        )
        == 0
    )
    later = _read(capsys)
    assert later["truncated"] is False
    assert {listed["sessions"][0]["session_id"], later["sessions"][0]["session_id"]} == {
        "alpha",
        "beta",
    }


def test_serve_starts_the_mcp_transport(monkeypatch) -> None:
    from session_record import server

    seen: list[str] = []

    def fake_run(transport: str) -> None:
        seen.append(transport)

    monkeypatch.setattr(server.mcp, "run", fake_run)
    assert main([]) == 0
    assert main(["serve"]) == 0
    assert seen == ["stdio", "stdio"]


def test_tools_return_errors_as_data(tmp_path, monkeypatch) -> None:
    _db(tmp_path, monkeypatch)
    from session_record import server

    server._store = None
    missing = record_refer("not-filed")
    assert missing["error"]["code"] == "not_found"
    assert record_map("not-filed")["error"]["code"] == "not_found"
    assert record_section("not-filed", "a", "note", "A", "body")["error"]["code"] == "not_found"
    listed = record_list()
    assert listed["sessions"] == []


def test_default_db_path_is_under_the_home_directory(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("SESSION_RECORD_DB", raising=False)
    monkeypatch.setattr("session_record.server.Path.home", lambda: tmp_path)
    assert db_path() == tmp_path / ".session-record" / "record.sqlite"


def test_bad_option_is_a_file_error(tmp_path, monkeypatch, capsys) -> None:
    _db(tmp_path, monkeypatch)
    assert main(["list", "--nope"]) == 1
    assert _read(capsys)["error"]["code"] == "bad_file"


@pytest.mark.parametrize(
    ("args", "code"),
    [
        (["refer"], None),
        (["map"], None),
    ],
)
def test_refer_and_map_need_an_address(args, code, capsys) -> None:
    assert main(args) == 2
    assert "usage:" in capsys.readouterr().err
    assert code is None


def test_handoff_then_find(tmp_path, monkeypatch, capsys) -> None:
    _db(tmp_path, monkeypatch)
    transcript = tmp_path / "chat_history.jsonl"
    transcript.write_text(
        "\n".join(
            [
                json.dumps({"type": "system", "content": "SECRET-SYSTEM"}),
                json.dumps({"type": "user", "content": "Where is the widget licence?"}),
                json.dumps(
                    {
                        "type": "assistant",
                        "content": "It is MIT.\nSENTINEL-SECOND-LINE",
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "name": "read_file",
                                "arguments": '{"target_file": "src/session_record/store.py"}',
                            }
                        ],
                    }
                ),
                json.dumps(
                    {
                        "type": "tool_result",
                        "tool_call_id": "call_1",
                        "content": "short\nError code ZX-404\nTAIL-SENTINEL",
                    }
                ),
            ]
        ),
        encoding="utf-8",
    )
    sections = tmp_path / "sections.json"
    sections.write_text(
        json.dumps(
            [
                {
                    "slug": "licence",
                    "kind": "decision",
                    "title": "Licence",
                    "body": "Stay on MIT.",
                    "source_ordinal": 1,
                }
            ]
        ),
        encoding="utf-8",
    )
    assert (
        main(
            [
                "handoff",
                "grok",
                "alpha",
                "Licence pass",
                str(transcript),
                "--project",
                "widgets",
                "--sections",
                str(sections),
                "--started-at",
                "2026-04-01T00:00:00+00:00",
            ]
        )
        == 0
    )
    filed = _read(capsys)
    assert filed["host"] == "grok"
    assert filed["started_at"] == "2026-04-01T00:00:00+00:00"
    assert filed["outline"][1]["preview"] == "It is MIT."
    assert "SENTINEL-SECOND-LINE" not in json.dumps(filed)
    assert "SECRET-SYSTEM" not in json.dumps(filed)

    assert main(["refer", "alpha/turns/1"]) == 0
    assert _read(capsys)["text"] == "It is MIT.\nSENTINEL-SECOND-LINE"
    assert main(["refer", "alpha/turns/3"]) == 0
    assert _read(capsys)["text"] == "short\nError code ZX-404\nTAIL-SENTINEL"

    assert main(["find", "ZX-404", "--project", "widgets"]) == 0
    found = _read(capsys)
    assert found["matches"][0]["address"] == "alpha/turns/3"
    assert "text" not in found["matches"][0]

    again = tmp_path / "again.jsonl"
    again.write_text(
        json.dumps({"type": "user", "content": "A replaced handoff sentence."}) + "\n",
        encoding="utf-8",
    )
    assert main(["handoff", "grok", "alpha", "Again", str(again), "--replace"]) == 0
    assert _read(capsys)["title"] == "Again"
    assert main(["find", "ZX-404"]) == 0
    assert _read(capsys)["matches"] == []


def test_handoff_usage_and_bad_input(tmp_path, monkeypatch, capsys) -> None:
    _db(tmp_path, monkeypatch)
    assert main(["handoff"]) == 2
    assert "usage:" in capsys.readouterr().err
    assert main(["find"]) == 2
    assert "usage:" in capsys.readouterr().err
    assert main(["handoff", "codex", "alpha", "T", "missing.jsonl"]) == 1
    assert _read(capsys)["error"]["code"] == "bad_host"
    assert main(["find", "ab"]) == 1
    assert _read(capsys)["error"]["code"] == "bad_query"

    sections = tmp_path / "sections.json"
    sections.write_text("{}", encoding="utf-8")
    transcript = tmp_path / "chat_history.jsonl"
    transcript.write_text(
        json.dumps({"type": "user", "content": "hello from the handoff"}) + "\n",
        encoding="utf-8",
    )
    assert (
        main(["handoff", "grok", "alpha", "T", str(transcript), "--sections", str(sections)]) == 1
    )
    assert _read(capsys)["error"]["code"] == "bad_file"

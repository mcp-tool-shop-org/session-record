"""Deterministic contention using two SQLite connections, without threads or sleeps."""

import json
import sqlite3
from contextlib import closing

import pytest

from session_record import server
from session_record.__main__ import main
from session_record.store import RecordError, RecordStore

TURNS = [{"ordinal": 0, "role": "user", "text": "Synthetic turn"}]


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    path = tmp_path / "fixture.sqlite"
    monkeypatch.setenv("SESSION_RECORD_DB", str(path))
    monkeypatch.setattr(server, "_store", None)
    connect = sqlite3.connect
    statements = []

    def immediate_timeout(database):
        assert database == path
        conn = connect(database, timeout=0)
        conn.set_trace_callback(statements.append)
        return conn

    monkeypatch.setattr(sqlite3, "connect", immediate_timeout)
    store = RecordStore(path)
    store.file_session("sample", "Original", TURNS)
    with closing(connect(path, timeout=0)) as peer:
        assert peer.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"
        statements.clear()
        yield store, peer, statements


def test_writer_reservation_precedes_session_and_position_reads(workspace):
    store, _, statements = workspace
    store.file_session("second", "Second", TURNS)
    store.add_section("second", "alpha", "note", "Alpha", "one")
    store.add_section("second", "beta", "note", "Beta", "two")
    reserved = False
    reads = []
    for sql in statements:
        if sql == "BEGIN IMMEDIATE":
            reserved = True
        elif sql in ("COMMIT", "ROLLBACK"):
            reserved = False
        elif "SELECT id FROM sessions" in sql or "MAX(position)" in sql:
            reads.append(reserved)
    assert reads == [True, True, True]


def test_writer_contention_is_structured_for_cli_and_mcp(workspace, capsys):
    store, peer, _ = workspace
    peer.execute("BEGIN IMMEDIATE")
    # A reader of an initialized database must not require the writer lock.
    assert store.session_map("sample")["title"] == "Original"
    args = ["section", "sample", "first", "note", "First", "one"]
    assert main(args) == 1
    error = json.loads(capsys.readouterr().out)
    assert error["error"]["code"] == "store_busy"
    assert server.record_section("sample", "second", "note", "Second", "two") == error
    assert server.record_file("new", "New", TURNS) == error
    peer.rollback()
    assert main(args) == 0
    assert "error" not in server.record_section("sample", "second", "note", "Second", "two")
    assert peer.execute("SELECT slug, position FROM sections ORDER BY position").fetchall() == [
        ("first", 0),
        ("second", 1),
    ]


def test_invalid_filings_still_report_validation_before_lock_contention(workspace):
    store, peer, statements = workspace
    peer.execute("BEGIN IMMEDIATE")
    section = {"slug": "one", "kind": "note", "title": "One", "body": "Text"}
    for turns, sections, code in [
        ([], [], "bad_session"),
        (TURNS * 2, [], "bad_turn"),
        (TURNS, [section, section], "bad_section"),
    ]:
        with pytest.raises(RecordError) as failed:
            store.file_session("sample", "Invalid", turns, sections=sections, replace=True)
        assert failed.value.code == code
    assert not statements


def test_busy_commit_rolls_back_replacement_and_callbacks_before_retry(workspace):
    store, peer, statements = workspace
    peer.execute("BEGIN")
    original = peer.execute("SELECT address, callback_text FROM callbacks").fetchall()
    replacement = [{"ordinal": 1, "role": "assistant", "text": "New turn"}]
    with pytest.raises(RecordError) as failed:
        store.file_session("sample", "Replacement", replacement, replace=True)
    assert failed.value.code == "store_busy"
    # FTS5 can emit internal writes between the attempted commit and rollback.
    boundaries = [sql for sql in statements if sql in ("BEGIN IMMEDIATE", "COMMIT", "ROLLBACK")]
    assert boundaries == ["BEGIN IMMEDIATE", "COMMIT", "ROLLBACK"]
    peer.rollback()
    assert peer.execute("SELECT title FROM sessions").fetchall() == [("Original",)]
    assert peer.execute("SELECT ordinal FROM turns").fetchall() == [(0,)]
    assert peer.execute("SELECT address, callback_text FROM callbacks").fetchall() == original
    result = store.file_session("sample", "Replacement", replacement, replace=True)
    assert result["title"] == "Replacement"
    assert peer.execute("SELECT ordinal FROM turns").fetchall() == [(1,)]
    assert peer.execute("SELECT address FROM callbacks").fetchall() == [("sample/turns/1",)]


def test_foreign_key_failure_is_not_a_duplicate_slug(workspace):
    store, peer, _ = workspace
    store.add_section("sample", "alpha", "note", "Alpha", "one")
    with pytest.raises(RecordError) as duplicate:
        store.add_section("sample", "alpha", "note", "Alpha", "two")
    assert duplicate.value.code == "section_exists"
    # Force a genuine FK violation after validation, entirely inside this fixture.
    peer.execute("""
        CREATE TRIGGER remove_source BEFORE INSERT ON sections
        BEGIN
            DELETE FROM turns WHERE session_id = NEW.session_id AND ordinal = NEW.source_ordinal;
        END
    """)
    with pytest.raises(RecordError) as failed:
        store.add_section("sample", "beta", "note", "Beta", "two", source_ordinal=0)
    assert failed.value.code == "store_error"
    assert failed.value.__cause__.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY
    assert peer.execute("SELECT ordinal FROM turns").fetchall() == [(0,)]
    assert peer.execute("SELECT slug FROM sections").fetchall() == [("alpha",)]

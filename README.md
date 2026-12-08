# session-record

[![M8ven Score](https://m8ven.ai/badge/mcp/mcp-tool-shop-org/session-record)](https://m8ven.ai/mcp/mcp-tool-shop-org/session-record?s=readme)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/mcp-tool-shop-org/session-record/badge)](https://scorecard.dev/viewer/?uri=github.com/mcp-tool-shop-org/session-record)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/17740/badge)](https://www.bestpractices.dev/projects/17740)

Store a session as a record a later turn can refer to.

When a context window fills, what usually remains is a summary. session-record keeps the session itself: the turns, verbatim, plus named sections for the decisions, files, and open items. The map is a table of contents. Referring to an address returns that one part.

This repo is the graduation of the `context-window-manager` prototype. The prototype froze vLLM KV-cache tensors. This product stores the session as text you can address. Version 0.1.0, private, Python 3.11 or newer. MIT, see LICENSE. CI runs the tests on Python 3.11 and 3.12.

## Addresses

| Address | What you get |
| --- | --- |
| `alpha` | The map for that session |
| `alpha/turns/4` | Turn 4, verbatim |
| `alpha/sections/licence` | The named section |

A section has a kind (`decision`, `file`, `open`, `note`) and may point at the turn it came from.

## Tools

| Tool | What it does |
| --- | --- |
| `record_file` | File the turns, and any sections you already want to name. Returns the map. |
| `record_handoff` | File a Grok `chat_history.jsonl` from a path. Pass `started_at` to record when the session started. Returns the map and the first page of turn previews. |
| `record_section` | Name one part of a session that is already filed. |
| `record_map` | Table of contents. Set `outline_limit` (max 20) to page through one-line turn previews. |
| `record_refer` | One address. Long text comes back in pages; pass `next_offset` to continue. |
| `record_find` | Addresses and one-line previews for an exact string. Open one with `record_refer`. |
| `record_list` | Sessions already filed, newest first. Filter with `project`. |

`record_list` returns sessions when you know the project or the title. `record_find` returns addresses when you know a string from the session: a path, an error code, a tool name, a section slug. `record_refer` opens the address. Pass `offset` to continue a list or a find. An outline page includes `outline_next_offset` when another page of turn previews remains.

## Handoff

At the end of a Grok session, file `chat_history.jsonl` from its path. User text, assistant text, each tool call, and each tool result become turns, numbered from 0. System lines and reasoning lines are skipped.

```bash
session-record handoff grok alpha "Licence pass" chat_history.jsonl --project widgets --sections sections.json
session-record find "ZX-404" --project widgets
session-record refer alpha/turns/3
```

`sections.json` is an array of sections. `source_ordinal` is the turn number the handoff assigns. Pass `--started-at` to record when the session started. Leave it off and that time is the moment of filing. The command prints the map and the first page of turn previews. Name one section on a session that is already filed with `session-record section SESSION_ID SLUG KIND TITLE BODY`. `--source N` points at the turn.

Filing writes one callback row per turn and per section. The row stores a situating prefix plus the verbatim text, and leaves `embedding_id` empty so a later pass can attach a vector to that same address. `record_find` searches the row and returns addresses and one-line previews. A query needs at least 3 characters.

## File a session from disk

A session file is JSON with a `turns` array and an optional `sections` array.

```bash
session-record file alpha "Licence pass" session.json --project widgets
session-record refer alpha/turns/1
session-record list --project widgets
```

With no command, `session-record` runs the MCP server.

## Run

The database file is `SESSION_RECORD_DB`. If that is unset, the server uses `.session-record/record.sqlite` under the home directory. The file stays on this machine.

```json
{
  "mcpServers": {
    "session-record": {
      "command": "session-record",
      "env": {
        "SESSION_RECORD_DB": "record.sqlite"
      }
    }
  }
}
```

## Trust model

session-record reads the files you name and writes one SQLite file. The path is `SESSION_RECORD_DB`. When that is unset, the file is `.session-record/record.sqlite` under the home directory.

It stores the turns and the sections you file. A Grok handoff skips system lines and reasoning lines, including encrypted reasoning, and does not keep them.

It does not send the session anywhere. There is no telemetry. The process does not open a network connection of its own.

`--replace` overwrites a session that is already filed. The caller passes that flag to ask for the overwrite.

## Develop

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
pytest
python verify.py
```

`pytest` fails when coverage of `session_record` drops below 90%. CI uploads the same report to Codecov, and the project and patch checks use that same 90% bar. `python verify.py` runs the tests, builds a wheel, and checks `--help` and `--version`.

Built by MCP Tool Shop.

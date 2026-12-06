"""Every registered MCP tool declares all four behavior hints explicitly.

tools/list must emit readOnlyHint, destructiveHint, idempotentHint, and
openWorldHint as booleans on 100% of the tools, with values that match what
each handler actually does to the record store.
"""

from __future__ import annotations

import asyncio

import session_record.server as server

# The four MCP behavior hints, in both the wire (camelCase) spelling that
# tools/list serializes and the model (snake_case) attribute spelling.
WIRE_HINTS = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")
MODEL_HINTS = ("read_only_hint", "destructive_hint", "idempotent_hint", "open_world_hint")

# Behavior-accurate expectations, audited against the server.py handlers and the
# store/grok helpers they reach: (read_only, destructive, idempotent, open_world).
#
# record_map/refer/find/list only SELECT, so they are read-only and idempotent.
# record_file/section/handoff write records; file and handoff overwrite on
# replace=True (destructive), while section only inserts (additive). Nothing
# opens a network connection, so open_world is False everywhere.
EXPECTED = {
    "record_file": (False, True, False, False),
    "record_section": (False, False, False, False),
    "record_map": (True, False, True, False),
    "record_refer": (True, False, True, False),
    "record_handoff": (False, True, False, False),
    "record_find": (True, False, True, False),
    "record_list": (True, False, True, False),
}


def _listed_tools():
    """The protocol-level tools/list payload (mcp.types.Tool objects)."""
    return asyncio.run(server.mcp.list_tools())


def test_tools_list_covers_exactly_the_known_tools() -> None:
    names = {tool.name for tool in _listed_tools()}
    assert names == set(EXPECTED)


def test_every_tool_emits_all_four_boolean_hints() -> None:
    tools = _listed_tools()
    assert tools, "tools/list returned nothing"
    for tool in tools:
        annotations = tool.annotations
        assert annotations is not None, f"{tool.name} has no annotations"
        # Model attributes are explicit booleans, never left at the None default.
        for field in MODEL_HINTS:
            value = getattr(annotations, field)
            assert isinstance(value, bool), f"{tool.name}.{field} is {value!r}, not a bool"
        # The serialized tools/list payload carries every wire hint as a bool.
        wire = tool.model_dump(by_alias=True)["annotations"]
        for key in WIRE_HINTS:
            assert key in wire, f"{tool.name} tools/list is missing {key}"
            assert isinstance(wire[key], bool), f"{tool.name}.{key} is {wire[key]!r}, not a bool"


def test_hint_values_match_each_handler_behavior() -> None:
    by_name = {tool.name: tool for tool in _listed_tools()}
    assert set(by_name) == set(EXPECTED)
    for name, (read_only, destructive, idempotent, open_world) in EXPECTED.items():
        annotations = by_name[name].annotations
        assert annotations.read_only_hint is read_only, name
        assert annotations.destructive_hint is destructive, name
        assert annotations.idempotent_hint is idempotent, name
        assert annotations.open_world_hint is open_world, name


def test_no_tool_claims_the_open_world() -> None:
    # The package opens no network connection, and the handoff parser only reads
    # a local file, so no tool interacts with an open world of external entities.
    for tool in _listed_tools():
        assert tool.annotations.open_world_hint is False, tool.name


def test_only_search_and_inspect_tools_are_read_only() -> None:
    read_only = {tool.name for tool in _listed_tools() if tool.annotations.read_only_hint}
    assert read_only == {"record_map", "record_refer", "record_find", "record_list"}

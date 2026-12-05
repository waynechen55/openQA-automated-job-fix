from types import SimpleNamespace

import pytest
from mcp.types import Tool

from openqa_fixer.agent import _get_mcp_tool_input_schema


def test_get_mcp_tool_input_schema_supports_mcp_v2():
    schema = {"type": "object", "properties": {"name": {"type": "string"}}}
    mcp_tool = Tool(name="example", input_schema=schema)

    assert _get_mcp_tool_input_schema(mcp_tool) == schema


def test_get_mcp_tool_input_schema_supports_legacy_mcp():
    schema = {"type": "object"}
    mcp_tool = SimpleNamespace(name="example", inputSchema=schema)

    assert _get_mcp_tool_input_schema(mcp_tool) == schema


def test_get_mcp_tool_input_schema_rejects_missing_schema():
    with pytest.raises(ValueError, match="has no input schema"):
        _get_mcp_tool_input_schema(SimpleNamespace(name="example"))

import json
import sys
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator
from langchain_core.tools import StructuredTool
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import Field, create_model

@asynccontextmanager
async def open_mcp_session() -> AsyncIterator[ClientSession]:
    """Spawns the FastMCP server over stdio and yields an initialized MCP ClientSession."""
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "src.mcp_server.server"],
    )
    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            yield session

async def get_scoped_mcp_tools(
    session: ClientSession,
    allowed_tool_names: set[str],
    locked_params: dict[str, Any] | None = None,
) -> list[StructuredTool]:
    """
    Discovers tools from the MCP server via `list_tools()`, filters to `allowed_tool_names`,
    and binds them as LangChain StructuredTools that execute via `session.call_tool()`.
    `locked_params` (like `user_role`) are hidden from the LLM and injected deterministically.
    """
    locked = locked_params or {}
    mcp_tools_resp = await session.list_tools()
    lc_tools: list[StructuredTool] = []

    for tool_meta in mcp_tools_resp.tools:
        if tool_meta.name not in allowed_tool_names:
            continue

        schema = (
            getattr(tool_meta, "input_schema", None)
            or getattr(tool_meta, "inputSchema", None)
            or {}
        )
        properties = schema.get("properties", {})
        required = set(schema.get("required", []))

        fields: dict[str, Any] = {}
        for prop_name, prop_info in properties.items():
            if prop_name in locked:
                continue
            desc = prop_info.get("description", "")
            if prop_name in required:
                fields[prop_name] = (str, Field(..., description=desc))
            else:
                fields[prop_name] = (str | None, Field(default=None, description=desc))

        ArgsModel = create_model(f"{tool_meta.name}_Args", **fields)

        async def _invoke_mcp(
            _tool_name: str = tool_meta.name, **kwargs: Any
        ) -> dict[str, Any]:
            merged_args = {**kwargs, **locked}
            result = await session.call_tool(_tool_name, arguments=merged_args)
            text_blocks = [c.text for c in result.content if hasattr(c, "text")]
            raw_text = "\n".join(text_blocks)
            try:
                return json.loads(raw_text)
            except json.JSONDecodeError:
                return {"raw_output": raw_text}

        lc_tools.append(
            StructuredTool.from_function(
                coroutine=_invoke_mcp,
                name=tool_meta.name,
                description=tool_meta.description or "",
                args_schema=ArgsModel,
            )
        )

    return lc_tools

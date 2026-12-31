import json
import time
from typing import Any
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from src.agent.llm_factory import get_llm
from src.agent.state import AgentState
from src.mcp_server.client import get_scoped_mcp_tools, open_mcp_session

SAP_ALLOWED_TOOLS = {
    "get_open_work_orders",
    "get_maintenance_history",
}

async def sap_ops_node(state: AgentState) -> dict[str, Any]:
    """[Step 4B] Connects to MCP Server with SAP-scoped tools and locked user_role identity."""
    tasks = [t for t in state["plan"] if t["target_agent"] == "SAP_Ops_Agent"]
    if not tasks:
        return {}

    start = time.perf_counter()
    tools_called: list[str] = []
    evidence: list[str] = []
    redacted: list[str] = []
    outputs: list[dict[str, Any]] = []
    in_tok, out_tok = 0, 0

    async with open_mcp_session() as session:
        # Lock authenticated user_role so the LLM cannot override or escalate it
        scoped_tools = await get_scoped_mcp_tools(
            session,
            SAP_ALLOWED_TOOLS,
            locked_params={"user_role": state["user_role"]},
        )
        tool_map = {t.name: t for t in scoped_tools}
        llm = get_llm(temperature=0.0).bind_tools(scoped_tools)

        sys_prompt = """You are the SAP_Ops_Agent specialist.
Resolve your assigned operational sub-tasks using ONLY your scoped SAP MCP tools
(`get_open_work_orders`, `get_maintenance_history`). Pass normalized uppercase asset IDs (e.g. 'P-101')."""

        sub_query = "\n".join(
            f"- Task (asset_id={t.get('asset_id')}): {t['sub_question']}" for t in tasks
        )
        messages = [SystemMessage(content=sys_prompt), HumanMessage(content=sub_query)]

        for _ in range(2):
            resp = await llm.ainvoke(messages)
            # print(f"SAP Agent LLM response : ",resp)
            meta = getattr(resp, "usage_metadata", None) or {}
            in_tok += int(meta.get("input_tokens", 0))
            out_tok += int(meta.get("output_tokens", 0))
            messages.append(resp)

            if not getattr(resp, "tool_calls", None):
                break

            for tc in resp.tool_calls:
                tools_called.append(tc["name"])
                result = await tool_map[tc["name"]].ainvoke(tc["args"])
                # print(f"SAP Agent Tool call response : ",result)
                outputs.append(
                    {"agent": "SAP_Ops_Agent", "tool": tc["name"], "data": result}
                )

                if isinstance(result, dict):
                    evidence.extend(result.get("evidence_ids", []))
                    redacted.extend(result.get("redacted_fields", []))

                messages.append(
                    ToolMessage(content=json.dumps(result), tool_call_id=tc["id"])
                )

    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    return {
        "specialist_outputs": outputs,
        "evidence_ids": sorted(set(evidence)),
        "redacted_fields": sorted(set(redacted)),
        "telemetry": [
            {
                "agent": "SAP_Ops_Agent",
                "latency_ms": latency_ms,
                "prompt_tokens": in_tok,
                "completion_tokens": out_tok,
                "tools_called": tools_called,
            }
        ],
    }

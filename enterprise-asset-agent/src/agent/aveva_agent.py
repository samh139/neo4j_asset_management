import json
import time
from pathlib import Path
from typing import Any
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from src.agent.llm_factory import get_llm
from src.agent.state import AgentState
from src.mcp_server.client import get_scoped_mcp_tools, open_mcp_session

ONTOLOGY_PATH = Path(__file__).resolve().parents[2] / "data" / "ontology.json"
AVEVA_ALLOWED_TOOLS = {
    "get_plant_ontology",
    "get_asset_topology",
    "query_graph_with_cypher",
}

def _load_ontology() -> str:
    with ONTOLOGY_PATH.open("r", encoding="utf-8") as f:
        return json.dumps(json.load(f), indent=2)

async def aveva_graph_node(state: AgentState) -> dict[str, Any]:
    """[Step 4A] Connects to MCP Server with Graph-scoped tools and resolves topology tasks."""
    tasks = [t for t in state["plan"] if t["target_agent"] == "AVEVA_Graph_Agent"]
    if not tasks:
        return {}

    start = time.perf_counter()
    ontology = _load_ontology()
    tools_called: list[str] = []
    evidence: list[str] = []
    outputs: list[dict[str, Any]] = []
    in_tok, out_tok = 0, 0

    async with open_mcp_session() as session:
        scoped_tools = await get_scoped_mcp_tools(session, AVEVA_ALLOWED_TOOLS)
        tool_map = {t.name: t for t in scoped_tools}
        llm = get_llm(temperature=0.0).bind_tools(scoped_tools)

        sys_prompt = f"""You are the AVEVA_Graph_Agent specialist.
Resolve your assigned graph topology sub-tasks using ONLY your scoped MCP tools.
- Prefer `get_asset_topology` for direct single-asset location, component, and neighbor lookups.
- Use `query_graph_with_cypher` for multi-hop, filtered, or cross-asset queries. Always return node `.id` properties (e.g. `a.id, l.id`) for citation grounding.

Domain Ontology:
{ontology}
"""
        sub_query = "\n".join(
            f"- Task (asset_id={t.get('asset_id')}): {t['sub_question']}" for t in tasks
        )
        messages = [SystemMessage(content=sys_prompt), HumanMessage(content=sub_query)]

        for _ in range(3):
            resp = await llm.ainvoke(messages)
            # print(f"Aveva LLM response : ",resp)
            meta = getattr(resp, "usage_metadata", None) or {}
            in_tok += int(meta.get("input_tokens", 0))
            out_tok += int(meta.get("output_tokens", 0))
            messages.append(resp)

            if not getattr(resp, "tool_calls", None):
                break

            for tc in resp.tool_calls:
                tools_called.append(tc["name"])
                result = await tool_map[tc["name"]].ainvoke(tc["args"])
                # print(f"aveva tool call response: ",result)
                outputs.append(
                    {"agent": "AVEVA_Graph_Agent", "tool": tc["name"], "data": result}
                )

                if isinstance(result, dict):
                    evidence.extend(result.get("evidence_ids", []))
                    for rec in result.get("records", []):
                        for val in rec.values():
                            if isinstance(val, str) and "-" in val:
                                evidence.append(val)

                messages.append(
                    ToolMessage(content=json.dumps(result), tool_call_id=tc["id"])
                )

    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    return {
        "specialist_outputs": outputs,
        "evidence_ids": sorted(set(evidence)),
        "telemetry": [
            {
                "agent": "AVEVA_Graph_Agent",
                "latency_ms": latency_ms,
                "prompt_tokens": in_tok,
                "completion_tokens": out_tok,
                "tools_called": tools_called,
            }
        ],
    }

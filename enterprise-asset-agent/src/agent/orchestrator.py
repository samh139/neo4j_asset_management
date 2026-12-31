import json
import time
from pathlib import Path
from typing import Any
from langchain_core.messages import HumanMessage, SystemMessage
from src.agent.llm_factory import get_llm
from src.agent.state import AgentState, RoutingPlan

ONTOLOGY_PATH = Path(__file__).resolve().parents[2] / "data" / "ontology.json"

def _load_ontology() -> str:
    with ONTOLOGY_PATH.open("r", encoding="utf-8") as f:
        return json.dumps(json.load(f), indent=2)

async def orchestrator_node(state: AgentState) -> dict[str, Any]:
    """[Step 3] Decomposes the user query into strict Pydantic HandoffTasks."""
    start = time.perf_counter()
    llm = get_llm(temperature=0.0).with_structured_output(RoutingPlan)
    ontology = _load_ontology()

    sys_prompt = f"""You are the Enterprise Asset Intelligence Orchestrator (Supervisor).
Analyze the user's question against the Plant Domain Ontology and emit structured HandoffTasks.

Available Specialist Agents:
1. AVEVA_Graph_Agent: Owns physical equipment topology, locations, sub-components, upstream drivers, downstream process connections, and backup relationships in Neo4j.
2. SAP_Ops_Agent: Owns SAP work orders (OPEN status, priorities, safety notes) and maintenance history logs (repairs, downtime, costs).

Rules:
- Normalize asset IDs to uppercase hyphenated format (e.g., 'p 101' -> 'P-101', 'p102' -> 'P-102').
- Emit ONLY tasks for specialists needed to answer the question.

Domain Ontology:
{ontology}
"""
    plan: RoutingPlan = await llm.ainvoke(
        [SystemMessage(content=sys_prompt), HumanMessage(content=state["question"])]
    )
    print(f"Orchestrator Plan: ",plan)
    latency_ms = round((time.perf_counter() - start) * 1000, 2)

    return {
        "plan": [t.model_dump() for t in plan.tasks],
        "telemetry": [
            {
                "agent": "Orchestrator",
                "latency_ms": latency_ms,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "tools_called": [],
            }
        ],
    }

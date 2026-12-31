import asyncio
import json
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from src.agent.aveva_agent import aveva_graph_node
from src.agent.orchestrator import orchestrator_node
from src.agent.sap_agent import sap_ops_node
from src.agent.state import AgentState
from src.agent.synthesizer import synthesizer_node

def route_to_specialists(state: AgentState) -> list[Send] | str:
    """Conditional router: dispatches only required specialists based on Orchestrator's HandoffTasks."""
    targets = {task["target_agent"] for task in state.get("plan", [])}
    sends: list[Send] = []

    if "AVEVA_Graph_Agent" in targets:
        sends.append(Send("aveva_specialist", state))
    if "SAP_Ops_Agent" in targets:
        sends.append(Send("sap_specialist", state))

    return sends if sends else "synthesizer"

def build_asset_graph():
    workflow = StateGraph(AgentState)

    workflow.add_node("orchestrator", orchestrator_node)
    workflow.add_node("aveva_specialist", aveva_graph_node)
    workflow.add_node("sap_specialist", sap_ops_node)
    workflow.add_node("synthesizer", synthesizer_node)

    workflow.add_edge(START, "orchestrator")
    workflow.add_conditional_edges(
        "orchestrator",
        route_to_specialists,
        ["aveva_specialist", "sap_specialist", "synthesizer"],
    )
    workflow.add_edge("aveva_specialist", "synthesizer")
    workflow.add_edge("sap_specialist", "synthesizer")
    workflow.add_edge("synthesizer", END)

    return workflow.compile()

async def _demo() -> None:
    app = build_asset_graph()
    result = await app.ainvoke(
        {
            "question": "Where is Pump P-101 located, what drives it, and what are its open work orders and costs?",
            "user_id": "EMP-42",
            "user_role": "operator",
            "plan": [],
            "specialist_outputs": [],
            "evidence_ids": [],
            "redacted_fields": [],
            "telemetry": [],
            "final_answer": "",
        }
    )

    print("\n--- FINAL ANSWER ---")
    print(result["final_answer"])
    print("\n--- CITATIONS (EVIDENCE IDS) ---")
    print(sorted(set(result["evidence_ids"])))
    print("\n--- REDACTED FIELDS ---")
    print(sorted(set(result["redacted_fields"])))
    print("\n--- PER-AGENT TELEMETRY ---")
    print(json.dumps(result["telemetry"], indent=2))

# if __name__ == "__main__":
#     asyncio.run(_demo())

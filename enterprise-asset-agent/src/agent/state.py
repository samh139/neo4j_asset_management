import operator
from typing import Annotated, Any, Literal, TypedDict
from pydantic import BaseModel, Field

class HandoffTask(BaseModel):
    """Strict handoff contract emitted by the Orchestrator for a Specialist Agent."""
    target_agent: Literal["AVEVA_Graph_Agent", "SAP_Ops_Agent"]
    asset_id: str | None = Field(
        default=None,
        description="Normalized uppercase asset ID like 'P-101' or 'HX-401', if mentioned.",
    )
    sub_question: str = Field(
        description="Focused sub-task tailored strictly to the target specialist's domain."
    )

class RoutingPlan(BaseModel):
    """Structured decomposition output from the Orchestrator."""
    tasks: list[HandoffTask] = Field(
        description="List of specialist tasks required to answer the user's question."
    )

class AgentMetric(TypedDict):
    agent: str
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    tools_called: list[str]

class AgentState(TypedDict):
    question: str
    user_id: str
    user_role: str
    plan: list[dict[str, Any]]
    # Annotated with operator.add so parallel specialist outputs merge cleanly
    specialist_outputs: Annotated[list[dict[str, Any]], operator.add]
    evidence_ids: Annotated[list[str], operator.add]
    redacted_fields: Annotated[list[str], operator.add]
    telemetry: Annotated[list[AgentMetric], operator.add]
    final_answer: str

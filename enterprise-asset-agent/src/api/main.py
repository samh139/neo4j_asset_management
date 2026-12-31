import time
import uuid
from typing import Any
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from src.agent.graph import build_asset_graph
from src.security.guardrails import (
    SecurityGuardrailError,
    validate_request_security,
    write_audit_log,
)

app = FastAPI(
    title="Enterprise Asset Intelligence Agent",
    description="Multi-Agent Graph + SAP RAG with MCP Tool Server, RBAC Redaction & Observability",
    version="1.0.0",
)

# Compile LangGraph workflow once at startup
asset_graph = build_asset_graph()

class AskRequest(BaseModel):
    question: str = Field(..., examples=["Where is Pump P-101 located and what are its open work orders?"])

class AskResponse(BaseModel):
    trace_id: str
    user_id: str
    user_role: str
    answer: str
    citations: list[str]
    redacted_fields: list[str]
    total_tokens: dict[str, int]
    total_latency_ms: float
    agent_telemetry: list[dict[str, Any]]

@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "healthy", "service": "enterprise-asset-agent"}

@app.post("/ask", response_model=AskResponse)
async def ask_asset_agent(
    payload: AskRequest,
    x_user_id: str = Header(default="EMP-001", description="Authenticated Employee ID"),
    x_user_role: str = Header(default="operator", description="IAM Role: operator | maintenance_engineer | plant_manager"),
) -> AskResponse:
    trace_id = f"TRC-{uuid.uuid4().hex[:10].upper()}"
    req_start = time.perf_counter()

    # Step 2: Pre-Flight Security & OWASP LLM01 Guardrail
    try:
        verified_role = validate_request_security(
            question=payload.question,
            user_id=x_user_id,
            user_role=x_user_role,
        )
    except SecurityGuardrailError as sec_err:
        write_audit_log(
            {
                "trace_id": trace_id,
                "user_id": x_user_id,
                "user_role": x_user_role,
                "status": "BLOCKED",
                "reason": sec_err.message,
                "question": payload.question,
            }
        )
        raise HTTPException(status_code=sec_err.status_code, detail=sec_err.message) from sec_err

    # Steps 3 -> 8: Execute Multi-Agent LangGraph + MCP Pipeline
    try:
        final_state = await asset_graph.ainvoke(
            {
                "question": payload.question,
                "user_id": x_user_id.strip(),
                "user_role": verified_role,
                "plan": [],
                "specialist_outputs": [],
                "evidence_ids": [],
                "redacted_fields": [],
                "telemetry": [],
                "final_answer": "",
            }
        )
    except Exception as exc:
        write_audit_log(
            {
                "trace_id": trace_id,
                "user_id": x_user_id,
                "user_role": verified_role,
                "status": "ERROR",
                "error": str(exc),
            }
        )
        raise HTTPException(status_code=500, detail=f"Agent execution failed: {exc}") from exc

    telemetry = final_state.get("telemetry", [])
    total_prompt_tokens = sum(t.get("prompt_tokens", 0) for t in telemetry)
    total_completion_tokens = sum(t.get("completion_tokens", 0) for t in telemetry)
    citations = sorted(set(final_state.get("evidence_ids", [])))
    redacted = sorted(set(final_state.get("redacted_fields", [])))
    total_latency_ms = round((time.perf_counter() - req_start) * 1000, 2)

    # Step 9: Audit Log & Structured Response
    write_audit_log(
        {
            "trace_id": trace_id,
            "user_id": x_user_id,
            "user_role": verified_role,
            "status": "SUCCESS",
            "citations": citations,
            "redacted_fields": redacted,
            "total_tokens": total_prompt_tokens + total_completion_tokens,
            "total_latency_ms": total_latency_ms,
        }
    )

    return AskResponse(
        trace_id=trace_id,
        user_id=x_user_id.strip(),
        user_role=verified_role,
        answer=final_state["final_answer"],
        citations=citations,
        redacted_fields=redacted,
        total_tokens={
            "prompt_tokens": total_prompt_tokens,
            "completion_tokens": total_completion_tokens,
            "total": total_prompt_tokens + total_completion_tokens,
        },
        total_latency_ms=total_latency_ms,
        agent_telemetry=telemetry,
    )

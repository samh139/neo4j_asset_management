import json
import time
from typing import Any
from langchain_core.messages import HumanMessage, SystemMessage
from src.agent.llm_factory import get_llm
from src.agent.state import AgentState
from src.security.rbac import ROLE_REDACTED_FIELDS

def _verify_post_retrieval_rbac(
    outputs: list[dict[str, Any]], user_role: str
) -> None:
    """
    [Step 7] Defense-in-depth verification: ensures no forbidden field leaked
    with an unredacted value before passing context to the Synthesizer LLM.
    """
    forbidden = ROLE_REDACTED_FIELDS.get(user_role.lower(), set())
    if not forbidden:
        return

    def _scan(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if (
                    k in forbidden
                    and v is not None
                    and v != "[REDACTED - INSUFFICIENT PERMISSIONS]"
                ):
                    raise PermissionError(
                        f"RBAC Policy Breach: Field '{k}' was not redacted for role '{user_role}'."
                    )
                _scan(v)
        elif isinstance(obj, list):
            for item in obj:
                _scan(item)

    _scan(outputs)

async def synthesizer_node(state: AgentState) -> dict[str, Any]:
    """[Step 7 & Step 8] Verifies handoff contracts/RBAC and synthesizes a strictly cited answer."""
    start = time.perf_counter()

    # Step 7: Post-retrieval RBAC & Contract Verification
    _verify_post_retrieval_rbac(state["specialist_outputs"], state["user_role"])
    valid_ids = sorted(set(state["evidence_ids"]))
    redacted_fields = sorted(set(state["redacted_fields"]))

    # Step 8: Grounded Synthesis
    llm = get_llm(temperature=0.0)
    context_payload = {
        "user_role": state["user_role"],
        "specialist_evidence": state["specialist_outputs"],
        "valid_evidence_ids": valid_ids,
        "redacted_fields": redacted_fields,
    }

    sys_prompt = """You are the Enterprise Asset Intelligence Response Synthesizer.
Answer the user's question using ONLY the verified specialist evidence below.

Strict Grounding Rules:
1. Cite exact record IDs inline in square brackets, e.g., [P-101], [LOC-01], [WO-1001], [MNT-501].
2. If fields show '[REDACTED - INSUFFICIENT PERMISSIONS]', explicitly inform the user that those fields are restricted for their role without guessing values.
3. If no evidence records exist for the requested asset, refuse to guess and state clearly that no records were found.
"""
    resp = await llm.ainvoke(
        [
            SystemMessage(content=sys_prompt),
            HumanMessage(
                content=f"User Question: {state['question']}\n\nVerified Evidence:\n{json.dumps(context_payload, indent=2)}"
            ),
        ]
    )
    meta = getattr(resp, "usage_metadata", None) or {}
    in_tok = int(meta.get("input_tokens", 0))
    out_tok = int(meta.get("output_tokens", 0))
    latency_ms = round((time.perf_counter() - start) * 1000, 2)

    # answer_text = resp.content if isinstance(resp.content, str) else str(resp.content)
    if isinstance(resp.content, list):
        answer_text = "\n".join(
            block.get("text", "") for block in resp.content if isinstance(block, dict) and block.get("type") == "text"
        ).strip()
    else:
        answer_text = str(resp.content)


    return {
        "final_answer": answer_text,
        "telemetry": [
            {
                "agent": "Synthesizer",
                "latency_ms": latency_ms,
                "prompt_tokens": in_tok,
                "completion_tokens": out_tok,
                "tools_called": [],
            }
        ],
    }

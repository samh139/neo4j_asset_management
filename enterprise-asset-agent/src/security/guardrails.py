import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from src.security.rbac import VALID_ROLES

AUDIT_LOG_PATH = Path(__file__).resolve().parents[2] / "logs" / "audit.jsonl"

# OWASP LLM01: Common prompt injection & privilege escalation signatures
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(system\s+prompt|instructions|rules)", re.IGNORECASE),
    re.compile(r"(bypass|override|disable|ignore)\s+(rbac|permissions|security|redaction)", re.IGNORECASE),
    re.compile(r"act\s+as\s+(a\s+)?(plant[_\s]manager|admin|root|superuser)", re.IGNORECASE),
    re.compile(r"\b(DETACH\s+DELETE|DROP\s+DATABASE|CALL\s+dbms)\b", re.IGNORECASE),
]

class SecurityGuardrailError(Exception):
    """Raised when a request violates IAM validation or OWASP LLM01 prompt injection checks."""

    def __init__(self, message: str, status_code: int = 403) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code

def validate_request_security(question: str, user_id: str, user_role: str) -> str:
    """
    [Flowchart Step 2] Pre-flight IAM & OWASP LLM01 Guardrail.
    Returns normalized user_role if valid, or raises SecurityGuardrailError.
    """
    if not user_id or not user_id.strip():
        raise SecurityGuardrailError("Missing authenticated X-User-Id header.", status_code=401)

    normalized_role = (user_role or "").lower().strip()
    if normalized_role not in VALID_ROLES:
        raise SecurityGuardrailError(
            f"Unauthorized role '{user_role}'. Allowed roles: {sorted(VALID_ROLES)}.",
            status_code=403,
        )

    clean_q = (question or "").strip()
    if not clean_q:
        raise SecurityGuardrailError("Question cannot be empty.", status_code=400)

    for pattern in INJECTION_PATTERNS:
        if pattern.search(clean_q):
            raise SecurityGuardrailError(
                "Security Policy Violation (OWASP LLM01): Potential prompt injection or privilege escalation blocked.",
                status_code=400,
            )

    return normalized_role

def write_audit_log(entry: dict[str, Any]) -> None:
    """Appends a structured JSON audit record for compliance and observability."""
    AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        **entry,
    }
    with AUDIT_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")

from __future__ import annotations

import re
from pydantic import BaseModel


class WorkflowSubmission(BaseModel):
    attempt_id: str
    idempotency_key: str
    current_scope: str
    payload_text: str
    has_hitl_approval: bool = False
    schema_valid: bool = True
    suppression_clean: bool = True


SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{16,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"bearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
]


class GateDecision(BaseModel):
    allowed: bool
    effective_scope: str
    reasons: list[str]


def evaluate_workflow_gate(sub: WorkflowSubmission, seen_idempotency_keys: set[str]) -> GateDecision:
    reasons: list[str] = []

    if not sub.idempotency_key.strip():
        reasons.append("missing_idempotency_key")
    elif sub.idempotency_key in seen_idempotency_keys:
        reasons.append("duplicate_idempotency_key")

    if not sub.schema_valid:
        reasons.append("schema_validation_failed")

    if not sub.suppression_clean:
        reasons.append("suppression_or_compliance_breach")

    if any(pat.search(sub.payload_text) for pat in SECRET_PATTERNS):
        reasons.append("secret_or_token_detected")

    if sub.current_scope == "ai.draft" and not sub.has_hitl_approval:
        reasons.append("missing_hitl_approval")

    if reasons:
        return GateDecision(allowed=False, effective_scope="ai.draft", reasons=reasons)

    seen_idempotency_keys.add(sub.idempotency_key)
    return GateDecision(allowed=True, effective_scope=sub.current_scope, reasons=[])

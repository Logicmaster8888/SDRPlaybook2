from __future__ import annotations

from pydantic import BaseModel

from backend.arkp.packet import ArkpPacket, validate_arkp_alignment
from backend.audit.ledger import HashChainLedger
from backend.sla_engine.evaluator import RepTelemetry, evaluate_rep_sla
from backend.workflows.gate import WorkflowSubmission, evaluate_workflow_gate


class CertificationRecord(BaseModel):
    user_id: str
    ramp_day: int
    tier_code: str
    active_scope: str
    arkp_status: str
    certs: list[str]
    flags: list[str]
    breaches: list[str]


def month_cert_for_day(ramp_day: int) -> str:
    month = max(1, min(15, ((ramp_day - 1) // 30) + 1))
    return f"cert_m{month:02d}"


def run_readiness_cycle(
    *,
    user_id: str,
    policy: dict,
    telemetry: RepTelemetry,
    arkp: ArkpPacket,
    active_syllabus_version: str,
    submission: WorkflowSubmission,
    seen_idempotency_keys: set[str],
    ledger: HashChainLedger,
    delta_approved: bool = False,
) -> CertificationRecord:
    sla = evaluate_rep_sla(policy, telemetry)
    arkp_ok, arkp_status = validate_arkp_alignment(arkp, active_syllabus_version, delta_approved=delta_approved)

    scoped_sub = submission.model_copy(update={"current_scope": sla.effective_ai_scope})
    gate = evaluate_workflow_gate(scoped_sub, seen_idempotency_keys)

    breaches = list(sla.breaches)
    flags = list(sla.flags)
    effective_scope = gate.effective_scope

    if not arkp_ok:
        breaches.append(arkp_status)
        effective_scope = "ai.draft"

    if not gate.allowed:
        breaches.extend(gate.reasons)
        effective_scope = "ai.draft"

    certs: list[str] = []
    if not breaches and telemetry.rubric_avg >= policy["tiers"][0]["min_rubric"]:
        certs.append(month_cert_for_day(telemetry.ramp_day))

    event_type = "cert.downgraded" if breaches else "cert.evaluated"
    ledger.append(
        event_type=event_type,
        actor_id=user_id,
        payload={
            "ramp_day": telemetry.ramp_day,
            "tier_code": sla.tier_code,
            "effective_scope": effective_scope,
            "arkp_id": arkp.arkp_id,
            "arkp_status": arkp_status,
            "breaches": breaches,
            "flags": flags,
            "certs": certs,
        },
    )

    return CertificationRecord(
        user_id=user_id,
        ramp_day=telemetry.ramp_day,
        tier_code=sla.tier_code,
        active_scope=effective_scope,
        arkp_status=arkp_status,
        certs=certs,
        flags=flags,
        breaches=breaches,
    )

from pathlib import Path

from backend.arkp.packet import ArkpPacket
from backend.audit.ledger import HashChainLedger
from backend.sla_engine.evaluator import RepTelemetry, load_policy
from backend.state_machine.engine import run_readiness_cycle
from backend.workflows.gate import WorkflowSubmission


def test_readiness_cycle_promotes_and_chains_receipt() -> None:
    policy = load_policy(Path("config/playbook_policy.json"))
    seen: set[str] = set()
    ledger = HashChainLedger()

    rec = run_readiness_cycle(
        user_id="sdr_04",
        policy=policy,
        telemetry=RepTelemetry(
            ramp_day=72,
            calls_today=120,
            emails_today=250,
            linkedin_rolling_7d=190,
            meetings_this_week=4,
            show_rate=0.80,
            rubric_avg=4.1,
        ),
        arkp=ArkpPacket(
            arkp_id="arkp_us_tier1",
            version="1.0.0",
            syllabus_version="2026.12.4",
            regions=["US_CA"],
            allowed_ai_scope="workflow.autonomous_scoped",
        ),
        active_syllabus_version="2026.12.4",
        submission=WorkflowSubmission(
            attempt_id="att_100",
            idempotency_key="idem_100",
            current_scope="workflow.autonomous_scoped",
            payload_text="Clean outbound brief with verified trigger.",
            has_hitl_approval=True,
            schema_valid=True,
            suppression_clean=True,
        ),
        seen_idempotency_keys=seen,
        ledger=ledger,
    )

    assert rec.tier_code == "M3_FULL_RAMP"
    assert rec.active_scope == "workflow.autonomous_scoped"
    assert rec.certs == ["cert_m03"]
    assert rec.breaches == []
    assert ledger.verify_chain() == (True, None)


def test_readiness_cycle_downgrades_on_arkp_mismatch() -> None:
    policy = load_policy(Path("config/playbook_policy.json"))
    seen: set[str] = set()
    ledger = HashChainLedger()

    rec = run_readiness_cycle(
        user_id="sdr_05",
        policy=policy,
        telemetry=RepTelemetry(
            ramp_day=45,
            calls_today=60,
            emails_today=125,
            linkedin_rolling_7d=120,
            meetings_this_week=2,
            show_rate=0.78,
            rubric_avg=3.9,
        ),
        arkp=ArkpPacket(
            arkp_id="arkp_stale",
            version="0.9.0",
            syllabus_version="2026.11.0",
            allowed_ai_scope="workflow.semi_auto",
        ),
        active_syllabus_version="2026.12.4",
        submission=WorkflowSubmission(
            attempt_id="att_101",
            idempotency_key="idem_101",
            current_scope="workflow.semi_auto",
            payload_text="Clean draft.",
            has_hitl_approval=True,
        ),
        seen_idempotency_keys=seen,
        ledger=ledger,
    )

    assert rec.active_scope == "ai.draft"
    assert "arkp_syllabus_version_mismatch" in rec.breaches
    assert rec.certs == []

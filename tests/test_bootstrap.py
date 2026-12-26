from pathlib import Path
from backend.artifacts.verifier import PdfArtifact, compute_sha256, verify_pdf_artifact
from backend.sla_engine.evaluator import RepTelemetry, evaluate_rep_sla, load_policy
from backend.workflows.gate import WorkflowSubmission, evaluate_workflow_gate


def test_pdf_hash_and_checkpoints(tmp_path: Path) -> None:
    pdf = tmp_path / "ch01.pdf"
    pdf.write_bytes(b"%PDF-1.4 synthetic playbook chapter")
    digest = compute_sha256(pdf)

    art = PdfArtifact(
        artifact_id="ch01",
        syllabus_version="1.0.0",
        sha256=digest,
        acknowledged_checkpoints=["icp", "redaction"],
    )
    ok, reasons = verify_pdf_artifact(pdf, art, ["icp", "redaction"])
    assert ok is True
    assert reasons == []


def test_workflow_downgrades_on_secret_and_duplicate_key() -> None:
    seen: set[str] = set()
    sub = WorkflowSubmission(
        attempt_id="att_1",
        idempotency_key="idem_1",
        current_scope="workflow.semi_auto",
        payload_text="token sk-1234567890abcdef123456",
        schema_valid=True,
    )
    res = evaluate_workflow_gate(sub, seen)
    assert res.allowed is False
    assert res.effective_scope == "ai.draft"
    assert "secret_or_token_detected" in res.reasons


def test_sla_full_ramp_downgrade_on_compliance() -> None:
    policy = load_policy(Path("config/playbook_policy.json"))
    rep = RepTelemetry(
        ramp_day=75,
        calls_today=120,
        emails_today=250,
        linkedin_rolling_7d=200,
        meetings_this_week=4,
        show_rate=0.72,
        rubric_avg=3.9,
        compliance_breach=True,
    )
    res = evaluate_rep_sla(policy, rep)
    assert res.tier_code == "M3_FULL_RAMP"
    assert res.effective_ai_scope == "ai.draft"
    assert "handoff_hygiene_warning" in res.flags

from fastapi.testclient import TestClient
import pytest

from backend.api.main import app

SAMPLE_BODY = {
    "user_id": "sdr_test",
    "active_syllabus_version": "2026.12.4",
    "telemetry": {
        "ramp_day": 45,
        "calls_today": 60,
        "emails_today": 125,
        "linkedin_rolling_7d": 120,
        "meetings_this_week": 2,
        "show_rate": 0.78,
        "rubric_avg": 3.9,
    },
    "arkp": {
        "arkp_id": "arkp_test",
        "version": "1.0.0",
        "syllabus_version": "2026.12.4",
        "allowed_ai_scope": "workflow.autonomous_scoped",
    },
    "submission": {
        "attempt_id": "att_1",
        "idempotency_key": "idem_replay_1",
        "current_scope": "workflow.autonomous_scoped",
        "payload_text": "Clean outbound draft.",
        "has_hitl_approval": True,
        "schema_valid": True,
        "suppression_clean": True,
    },
}


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"X-API-Key": "wrong-key"},
    ],
)
def test_evaluate_rejects_missing_or_wrong_api_key(monkeypatch, tmp_path, headers):
    monkeypatch.setenv("SDR_API_KEY", "expected-key")
    monkeypatch.setenv("SDR_PLAYBOOK_DATA_DIR", str(tmp_path))
    client = TestClient(app)
    res = client.post("/evaluate", json=SAMPLE_BODY, headers=headers)
    assert res.status_code == 401


def test_evaluate_idempotent_replay_keeps_ledger_at_one_line(monkeypatch, tmp_path):
    monkeypatch.setenv("SDR_API_KEY", "expected-key")
    monkeypatch.setenv("SDR_PLAYBOOK_DATA_DIR", str(tmp_path))
    client = TestClient(app)
    headers = {"X-API-Key": "expected-key"}

    first = client.post("/evaluate", json=SAMPLE_BODY, headers=headers)
    assert first.status_code == 200
    assert first.headers.get("x-idempotent-replay") == "false"

    second = client.post("/evaluate", json=SAMPLE_BODY, headers=headers)
    assert second.status_code == 200
    assert second.headers.get("x-idempotent-replay") == "true"
    assert second.json() == first.json()

    ledger_lines = (tmp_path / "audit_ledger.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(ledger_lines) == 1

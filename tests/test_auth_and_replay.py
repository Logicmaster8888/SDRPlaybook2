from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app


def _evaluate_payload(idempotency_key: str = "idem_reg_1", attempt_id: str = "att_reg_1") -> dict:
    return {
        "user_id": "sdr_regression",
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
            "arkp_id": "arkp_reg_1",
            "version": "1.0.0",
            "syllabus_version": "2026.12.4",
            "allowed_ai_scope": "workflow.autonomous_scoped",
        },
        "submission": {
            "attempt_id": attempt_id,
            "idempotency_key": idempotency_key,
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
def test_evaluate_rejects_missing_or_wrong_api_key(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    headers: dict[str, str],
) -> None:
    monkeypatch.setenv("SDR_API_KEY", "expected-secret-key")
    monkeypatch.setenv("SDR_PLAYBOOK_DATA_DIR", str(tmp_path / "exports"))

    client = TestClient(app)
    res = client.post("/evaluate", json=_evaluate_payload(), headers=headers)

    assert res.status_code == 401
    assert not (tmp_path / "exports" / "audit_ledger.jsonl").exists()


def test_evaluate_idempotent_replay_keeps_ledger_at_one_line(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    api_key = "expected-secret-key"
    exports_dir = tmp_path / "exports"
    monkeypatch.setenv("SDR_API_KEY", api_key)
    monkeypatch.setenv("SDR_PLAYBOOK_DATA_DIR", str(exports_dir))

    client = TestClient(app)
    payload = _evaluate_payload(idempotency_key="idem_replay_check", attempt_id="att_replay_check")
    headers = {"X-API-Key": api_key}

    first = client.post("/evaluate", json=payload, headers=headers)
    assert first.status_code == 200
    assert first.headers.get("X-Idempotent-Replay") == "false"
    assert first.json()["chain_valid"] is True

    second = client.post("/evaluate", json=payload, headers=headers)
    assert second.status_code == 200
    assert second.headers.get("X-Idempotent-Replay") == "true"
    assert second.json() == first.json()

    ledger_lines = (exports_dir / "audit_ledger.jsonl").read_text(encoding="utf-8").splitlines()
    idem_lines = (exports_dir / "idempotency_keys.jsonl").read_text(encoding="utf-8").splitlines()

    assert len(ledger_lines) == 1
    assert len(idem_lines) == 1
    assert json.loads(idem_lines[0])["key"] == "idem_replay_check"

    verify = client.get("/ledger/verify")
    assert verify.status_code == 200
    assert verify.json() == {"valid": True, "bad_seq": None}

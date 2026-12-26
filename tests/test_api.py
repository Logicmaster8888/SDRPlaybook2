from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.main import app

client = TestClient(app)


def _payload(idem_key: str = "idem_api_1", arkp_syllabus: str = "2026.12.4") -> dict:
    return {
        "user_id": "sdr_01",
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
            "arkp_id": "arkp_01",
            "version": "1.0.0",
            "syllabus_version": arkp_syllabus,
            "allowed_ai_scope": "workflow.autonomous_scoped",
        },
        "submission": {
            "attempt_id": "att_1",
            "idempotency_key": idem_key,
            "current_scope": "workflow.autonomous_scoped",
            "payload_text": "Clean draft.",
            "has_hitl_approval": True,
            "schema_valid": True,
            "suppression_clean": True,
        },
    }


def test_health_and_ui_index() -> None:
    assert client.get("/health").status_code == 200
    ui = client.get("/")
    assert ui.status_code == 200
    assert "Operator Console" in ui.text


def test_evaluate_persists_and_verifies_chain(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("SDR_PLAYBOOK_DATA_DIR", str(tmp_path))

    r1 = client.post("/evaluate", json=_payload("idem_api_1"))
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["chain_valid"] is True

    # Replay same idempotency key
    r2 = client.post("/evaluate", json=_payload("idem_api_1"))
    assert r2.status_code == 200

    # Stale ARKP downgrade
    r3 = client.post("/evaluate", json=_payload("idem_api_2", arkp_syllabus="2026.11.0"))
    assert r3.status_code == 200
    assert r3.json()["active_scope"] == "ai.draft"
    assert "arkp_syllabus_version_mismatch" in r3.json()["breaches"]

    ver = client.get("/ledger/verify")
    assert ver.status_code == 200
    assert ver.json()["valid"] is True
    assert len(client.get("/ledger").json()["entries"]) >= 2

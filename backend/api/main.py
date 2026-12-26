from __future__ import annotations

import hmac
import os
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from backend.arkp.packet import ArkpPacket
from backend.audit.ledger import HashChainLedger
from backend.sla_engine.evaluator import load_policy
from backend.state_machine.engine import RepTelemetry, run_readiness_cycle
from backend.storage.store import FileBackedStore
from backend.workflows.gate import WorkflowSubmission

REPO_ROOT = Path(__file__).resolve().parents[2]
POLICY_PATH = REPO_ROOT / "config" / "playbook_policy.json"
FRONTEND_INDEX = REPO_ROOT / "frontend" / "index.html"

app = FastAPI(title="SDR Playbook LMS API", version="0.1.0")

_allowed_origins_raw = os.environ.get("SDR_ALLOWED_ORIGINS", "").strip()
if _allowed_origins_raw:
    _origins = [o.strip() for o in _allowed_origins_raw.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-API-Key"],
    )


def require_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    expected = os.environ.get("SDR_API_KEY", "").strip()
    if not expected:
        return
    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


def _get_store() -> FileBackedStore:
    data_dir = Path(os.environ.get("SDR_PLAYBOOK_DATA_DIR", REPO_ROOT / "exports"))
    return FileBackedStore(data_dir)


class EvaluateRequest(BaseModel):
    user_id: str
    active_syllabus_version: str = "2026.12.4"
    telemetry: RepTelemetry
    arkp: ArkpPacket
    submission: WorkflowSubmission


@app.get("/health")
def health() -> dict[str, Any]:
    policy = load_policy(POLICY_PATH)
    syllabus = os.environ.get("SDR_ACTIVE_SYLLABUS_VERSION", "2026.12.4")
    return {
        "status": "ok",
        "policy_version": getattr(policy, "version", "loaded"),
        "active_syllabus_version": syllabus,
    }


@app.post("/evaluate", dependencies=[Depends(require_api_key)])
def evaluate(req: EvaluateRequest, response: Response) -> dict[str, Any]:
    store = _get_store()
    key = (req.submission.idempotency_key or "").strip() or req.submission.attempt_id

    with store._locked():
        cached = store.load_idempotency_records().get(key)
        if cached is not None and cached.get("response") is not None:
            response.headers["X-Idempotent-Replay"] = "true"
            return dict(cached["response"])

        policy = load_policy(POLICY_PATH)
        seen = store.load_idempotency_keys()
        ledger: HashChainLedger = store.load_ledger()
        prev_len = len(ledger._entries)

        rec = run_readiness_cycle(
            user_id=req.user_id,
            policy=policy,
            telemetry=req.telemetry,
            arkp=req.arkp,
            active_syllabus_version=req.active_syllabus_version,
            submission=req.submission,
            seen_idempotency_keys=seen,
            ledger=ledger,
        )

        new_receipts = ledger._entries[prev_len:]
        for receipt in new_receipts:
            store._append_jsonl_synced(store.ledger_path, asdict(receipt))

        valid, bad_seq = ledger.verify_chain()
        payload = {
            "tier_code": rec.tier_code,
            "active_scope": rec.active_scope,
            "certs": rec.certs,
            "breaches": rec.breaches,
            "flags": getattr(rec, "flags", []),
            "chain_valid": valid,
            "bad_seq": bad_seq,
        }
        store._append_jsonl_synced(
            store.idempotency_path,
            {"key": key, "response": payload},
        )
        response.headers["X-Idempotent-Replay"] = "false"
        return payload


@app.get("/ledger", dependencies=[Depends(require_api_key)])
def get_ledger() -> dict[str, Any]:
    ledger = _get_store().load_ledger()
    return {"entries": [asdict(e) for e in ledger._entries]}


@app.get("/ledger/verify")
def verify_ledger() -> dict[str, Any]:
    valid, bad_seq = _get_store().load_ledger().verify_chain()
    return {"valid": valid, "bad_seq": bad_seq}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(FRONTEND_INDEX)

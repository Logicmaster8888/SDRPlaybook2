from dataclasses import asdict
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI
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
    return {
        "status": "ok",
        "policy_version": getattr(policy, "version", "loaded"),
        "active_syllabus_version": "2026.12.4",
    }


@app.post("/evaluate")
def evaluate(req: EvaluateRequest) -> dict[str, Any]:
    store = _get_store()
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

    for receipt in ledger._entries[prev_len:]:
        store.append_receipt(receipt)
    if req.submission.idempotency_key not in seen:
        store.save_idempotency_key(req.submission.idempotency_key)

    valid, bad_seq = ledger.verify_chain()
    return {
        "tier_code": rec.tier_code,
        "active_scope": rec.active_scope,
        "certs": rec.certs,
        "breaches": rec.breaches,
        "flags": getattr(rec, "flags", []),
        "chain_valid": valid,
        "bad_seq": bad_seq,
    }


@app.get("/ledger")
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

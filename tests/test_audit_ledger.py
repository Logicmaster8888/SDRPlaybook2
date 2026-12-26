from backend.audit.ledger import HashChainLedger


def test_ledger_chain_integrity_and_tamper_detection() -> None:
    ledger = HashChainLedger()
    r1 = ledger.append("sla.evaluated", "sdr_01", {"tier": "M2_HALF_QUOTA", "scope": "workflow.semi_auto"})
    r2 = ledger.append("cert.downgraded", "sdr_01", {"to_scope": "ai.draft", "reason": "compliance_breach"})

    assert r1.prev_hash == "GENESIS"
    assert r2.prev_hash == r1.event_hash

    ok, bad_seq = ledger.verify_chain()
    assert ok is True
    assert bad_seq is None

    # Simulate tampering on entry 1
    tampered = HashChainLedger()
    tampered._entries = [
        type(r1)(
            seq=r1.seq,
            timestamp_utc=r1.timestamp_utc,
            event_type=r1.event_type,
            actor_id=r1.actor_id,
            payload={"tier": "M3_FULL_RAMP", "scope": "workflow.autonomous_scoped"},
            prev_hash=r1.prev_hash,
            event_hash=r1.event_hash,
        ),
        r2,
    ]
    ok_tampered, bad_seq_tampered = tampered.verify_chain()
    assert ok_tampered is False
    assert bad_seq_tampered == 1

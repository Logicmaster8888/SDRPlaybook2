from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class AuditReceipt:
    seq: int
    timestamp_utc: str
    event_type: str
    actor_id: str
    payload: dict[str, Any]
    prev_hash: str
    event_hash: str


def _canonical_digest(prev_hash: str, record: dict[str, Any]) -> str:
    raw = json.dumps({"prev_hash": prev_hash, "record": record}, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class HashChainLedger:
    def __init__(self) -> None:
        self._entries: list[AuditReceipt] = []

    @property
    def head_hash(self) -> str:
        return self._entries[-1].event_hash if self._entries else "GENESIS"

    def append(self, event_type: str, actor_id: str, payload: dict[str, Any]) -> AuditReceipt:
        seq = len(self._entries) + 1
        ts = datetime.now(timezone.utc).isoformat()
        prev_hash = self.head_hash
        record = {
            "seq": seq,
            "timestamp_utc": ts,
            "event_type": event_type,
            "actor_id": actor_id,
            "payload": payload,
        }
        event_hash = _canonical_digest(prev_hash, record)
        receipt = AuditReceipt(
            seq=seq,
            timestamp_utc=ts,
            event_type=event_type,
            actor_id=actor_id,
            payload=payload,
            prev_hash=prev_hash,
            event_hash=event_hash,
        )
        self._entries.append(receipt)
        return receipt

    def verify_chain(self) -> tuple[bool, int | None]:
        expected_prev = "GENESIS"
        for entry in self._entries:
            if entry.prev_hash != expected_prev:
                return False, entry.seq
            record = {
                "seq": entry.seq,
                "timestamp_utc": entry.timestamp_utc,
                "event_type": entry.event_type,
                "actor_id": entry.actor_id,
                "payload": entry.payload,
            }
            if _canonical_digest(expected_prev, record) != entry.event_hash:
                return False, entry.seq
            expected_prev = entry.event_hash
        return True, None

    def entries(self) -> list[AuditReceipt]:
        return list(self._entries)

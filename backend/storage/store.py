from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from backend.audit.ledger import AuditReceipt, HashChainLedger


class FileBackedStore:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.ledger_path = self.base_dir / "audit_ledger.jsonl"
        self.idempotency_path = self.base_dir / "idempotency_keys.jsonl"

    def load_idempotency_keys(self) -> set[str]:
        if not self.idempotency_path.exists():
            return set()
        keys: set[str] = set()
        for line in self.idempotency_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                keys.add(json.loads(line)["key"])
        return keys

    def save_idempotency_key(self, key: str) -> None:
        with self.idempotency_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"key": key}) + "\n")

    def load_ledger(self) -> HashChainLedger:
        ledger = HashChainLedger()
        if not self.ledger_path.exists():
            return ledger
        entries: list[AuditReceipt] = []
        for line in self.ledger_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                entries.append(AuditReceipt(**json.loads(line)))
        ledger._entries = entries
        return ledger

    def append_receipt(self, receipt: AuditReceipt) -> None:
        with self.ledger_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(receipt)) + "\n")

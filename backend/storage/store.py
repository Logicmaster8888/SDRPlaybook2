from __future__ import annotations

import fcntl
import json
import os
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any, Iterator

from backend.audit.ledger import AuditReceipt, HashChainLedger


class FileBackedStore:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.ledger_path = self.base_dir / "audit_ledger.jsonl"
        self.idempotency_path = self.base_dir / "idempotency_keys.jsonl"
        self.lock_path = self.base_dir / ".store.lock"

    @contextmanager
    def _locked(self) -> Iterator[None]:
        with self.lock_path.open("a+", encoding="utf-8") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

    @staticmethod
    def _append_jsonl_synced(path: Path, payload: dict[str, Any]) -> None:
        line = json.dumps(payload, sort_keys=True) + "\n"
        with path.open("a", encoding="utf-8") as f:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())

    def load_idempotency_records(self) -> dict[str, dict[str, Any]]:
        if not self.idempotency_path.exists():
            return {}
        records: dict[str, dict[str, Any]] = {}
        for line in self.idempotency_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            key = row.get("key")
            if key:
                records[key] = row
        return records

    def load_idempotency_keys(self) -> set[str]:
        return set(self.load_idempotency_records().keys())

    def save_idempotency_key(self, key: str, response: dict[str, Any] | None = None) -> None:
        with self._locked():
            records = self.load_idempotency_records()
            if key in records:
                return
            self._append_jsonl_synced(
                self.idempotency_path,
                {"key": key, "response": response},
            )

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
        with self._locked():
            self._append_jsonl_synced(self.ledger_path, asdict(receipt))

    def append_idempotent_receipt(
        self,
        key: str,
        receipt: AuditReceipt,
        response: dict[str, Any],
    ) -> tuple[dict[str, Any], bool]:
        """Atomically append receipt + idempotency record, or return cached replay."""
        with self._locked():
            records = self.load_idempotency_records()
            existing = records.get(key)
            if existing is not None and existing.get("response") is not None:
                return existing["response"], True

            self._append_jsonl_synced(self.ledger_path, asdict(receipt))
            self._append_jsonl_synced(
                self.idempotency_path,
                {"key": key, "response": response},
            )
            return response, False

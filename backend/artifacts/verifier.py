from __future__ import annotations

import hashlib
from pathlib import Path
from pydantic import BaseModel


class PdfArtifact(BaseModel):
    artifact_id: str
    syllabus_version: str
    sha256: str
    acknowledged_checkpoints: list[str]


def compute_sha256(file_path: Path) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_pdf_artifact(
    file_path: Path,
    artifact: PdfArtifact,
    required_checkpoints: list[str],
) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if not file_path.exists():
        return False, ["pdf_missing"]

    actual_hash = compute_sha256(file_path)
    if actual_hash != artifact.sha256:
        reasons.append("sha256_mismatch")

    missing = [cp for cp in required_checkpoints if cp not in set(artifact.acknowledged_checkpoints)]
    if missing:
        reasons.append(f"missing_checkpoints:{','.join(missing)}")

    return len(reasons) == 0, reasons

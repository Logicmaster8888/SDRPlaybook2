from __future__ import annotations

from pydantic import BaseModel, Field


class ArkpPacket(BaseModel):
    arkp_id: str
    version: str
    syllabus_version: str
    regions: list[str] = Field(default_factory=list)
    allowed_ai_scope: str
    required_frameworks: list[str] = Field(default_factory=list)


def validate_arkp_alignment(packet: ArkpPacket, active_syllabus_version: str, delta_approved: bool = False) -> tuple[bool, str]:
    if packet.syllabus_version == active_syllabus_version:
        return True, "aligned"
    if delta_approved:
        return True, "delta_approved"
    return False, "arkp_syllabus_version_mismatch"

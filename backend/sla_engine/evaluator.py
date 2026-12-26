from __future__ import annotations

import json
from pathlib import Path
from pydantic import BaseModel


class RepTelemetry(BaseModel):
    ramp_day: int
    calls_today: int
    emails_today: int
    linkedin_rolling_7d: int
    meetings_this_week: int
    show_rate: float
    rubric_avg: float
    compliance_breach: bool = False


class EvaluationResult(BaseModel):
    tier_code: str
    effective_ai_scope: str
    flags: list[str]
    breaches: list[str]


def load_policy(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate_rep_sla(policy: dict, rep: RepTelemetry) -> EvaluationResult:
    selected_tier = policy["tiers"][-1]
    for tier in policy["tiers"]:
        low, high = tier["day_range"]
        if low <= rep.ramp_day <= high:
            selected_tier = tier
            break

    flags: list[str] = []
    breaches: list[str] = []
    scope = selected_tier["ai_scope"]

    if rep.compliance_breach:
        breaches.append("compliance_breach")
        scope = "ai.draft"

    if rep.calls_today > policy["full_ramp"]["calls_per_day"]:
        breaches.append("calls_per_day_exceeded")
    if rep.emails_today > policy["full_ramp"]["emails_per_day"]:
        breaches.append("emails_per_day_exceeded")
    if rep.linkedin_rolling_7d > policy["full_ramp"]["linkedin_touches_per_week"]:
        breaches.append("linkedin_rolling_7d_exceeded")
        scope = "ai.draft"

    if rep.rubric_avg < selected_tier["min_rubric"]:
        breaches.append("rubric_below_gate")
        scope = "ai.draft"

    if rep.ramp_day >= 61 and rep.show_rate < policy["full_ramp"]["target_show_rate"]:
        flags.append("handoff_hygiene_warning")

    return EvaluationResult(
        tier_code=selected_tier["code"],
        effective_ai_scope=scope,
        flags=flags,
        breaches=breaches,
    )

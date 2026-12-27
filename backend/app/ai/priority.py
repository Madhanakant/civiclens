"""Explainable priority score (0-100). Report count is capped so popularity cannot dominate urgency."""
import math
from datetime import datetime, timezone

HAZARD = {"water_leakage": 0.8, "drainage": 0.85, "pothole": 0.75, "road_damage": 0.65, "streetlight": 0.6, "garbage": 0.5, "other": 0.4}
WEIGHTS = {"severity": 55, "issue type": 15, "age": 12, "reports": 10, "confidence": 8}


def level_for(score: float) -> str:
    return "critical" if score >= 75 else "high" if score >= 55 else "medium" if score >= 35 else "low"


def score_priority(severity: int, category: str, reporters: int, created_at: datetime, confidence: float, now: datetime | None = None):
    now = now or datetime.now(timezone.utc)
    age_days = max(0.0, (now - created_at).total_seconds() / 86400)
    parts = [
        ("severity", severity / 100, f"Severity {severity}/100"),
        ("issue type", HAZARD[category], f"Hazard level of {category.replace('_', ' ')}"),
        ("age", min(1.0, age_days / 14), f"Open for {int(age_days)} day(s); maximum at 14"),
        ("reports", min(1.0, math.log2(max(1, reporters)) / 3), f"{reporters} citizen(s); maximum at 8"),
        ("confidence", confidence, f"Classification confidence {round(confidence * 100)}%"),
    ]
    breakdown = [{"factor": f, "points": round(v * WEIGHTS[f], 1), "max": WEIGHTS[f], "detail": d} for f, v, d in parts]
    score = round(sum(b["points"] for b in breakdown), 1)
    level = level_for(score)
    # Safety floor: a severe hazard is never ranked below "high" just because it is new and reported once.
    if severity >= 80 and score < 55:
        level = "high"
        breakdown.append({"factor": "safety floor", "points": 0, "max": 0, "detail": "Severity 80+ is ranked at least high"})
    return score, level, breakdown

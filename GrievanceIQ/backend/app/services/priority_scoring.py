from datetime import datetime, timezone
from typing import Iterable, Tuple

from app.schemas.schemas import PriorityFactor, PriorityScoreBreakdown

SEVERITY_SCORES = {
    "Critical": 100.0,
    "High": 75.0,
    "Medium": 45.0,
    "Low": 20.0,
}

CATEGORY_IMPACT_WEIGHTS = {
    "Water Supply": 88.0,
    "Drainage": 84.0,
    "Roads": 76.0,
    "Sanitation": 74.0,
    "Streetlights": 68.0,
    "Public Infrastructure": 70.0,
}


def calculate_cluster_priority(
    complaints: Iterable,
    category: str,
) -> PriorityScoreBreakdown:
    """
    Deterministic, transparent 0-100 priority score using four weighted factors:
      1. Recurrence Frequency (35%): Number of complaints & reopened tickets in cluster.
      2. Severity Profile (30%): Average + peak severity across complaints.
      3. Persistence Duration (20%): Days elapsed between first and latest report.
      4. Public & Infrastructure Impact (15%): Category criticality & spatial spread.
    """
    complaint_list = list(complaints)
    if not complaint_list:
        return PriorityScoreBreakdown(
            priority_score=20.0,
            priority_level="Low",
            factors=[
                PriorityFactor(
                    name="Recurrence Frequency",
                    weight=0.35,
                    raw_value="0 complaints",
                    score_contribution=0.0,
                    explanation="No complaints currently linked to this cluster.",
                )
            ],
        )

    count = len(complaint_list)
    reopened_count = sum(1 for c in complaint_list if getattr(c, "status", "") == "Reopened")

    # 1. Recurrence Frequency (0-100, weight 0.35)
    # 12+ complaints or multiple reopened complaints approaches 100
    freq_raw = min(100.0, (count / 12.0) * 80.0 + reopened_count * 10.0)
    freq_contrib = round(freq_raw * 0.35, 2)

    # 2. Severity Profile (0-100, weight 0.30)
    sev_values = [SEVERITY_SCORES.get(getattr(c, "severity", "Medium"), 45.0) for c in complaint_list]
    avg_sev = sum(sev_values) / len(sev_values)
    max_sev = max(sev_values)
    sev_raw = min(100.0, avg_sev * 0.65 + max_sev * 0.35)
    sev_contrib = round(sev_raw * 0.30, 2)

    # 3. Persistence Duration (0-100, weight 0.20)
    dates = []
    for c in complaint_list:
        dt = getattr(c, "submitted_at", None)
        if dt is not None:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dates.append(dt)
    if len(dates) >= 2:
        duration_days = max(0, (max(dates) - min(dates)).days)
    else:
        duration_days = 1
    dur_raw = min(100.0, (duration_days / 45.0) * 100.0)
    dur_contrib = round(dur_raw * 0.20, 2)

    # 4. Geographic & Public Impact (0-100, weight 0.15)
    base_cat_impact = CATEGORY_IMPACT_WEIGHTS.get(category, 65.0)
    open_ratio = sum(1 for c in complaint_list if getattr(c, "status", "") != "Resolved") / count
    impact_raw = min(100.0, base_cat_impact * 0.7 + open_ratio * 30.0)
    impact_contrib = round(impact_raw * 0.15, 2)

    total_score = round(min(100.0, max(0.0, freq_contrib + sev_contrib + dur_contrib + impact_contrib)), 1)
    level = score_to_level(total_score)

    factors = [
        PriorityFactor(
            name="Recurrence Frequency",
            weight=0.35,
            raw_value=f"{count} complaints ({reopened_count} reopened)",
            score_contribution=freq_contrib,
            explanation="Higher complaint volume and reopened tickets indicate persistent unresolved failure.",
        ),
        PriorityFactor(
            name="Severity Profile",
            weight=0.30,
            raw_value=f"Avg {round(avg_sev, 1)}/100, Peak {int(max_sev)}/100",
            score_contribution=sev_contrib,
            explanation="Combines average reported severity with peak hazard level.",
        ),
        PriorityFactor(
            name="Persistence Duration",
            weight=0.20,
            raw_value=f"{duration_days} days span",
            score_contribution=dur_contrib,
            explanation="Measures how long citizens have been reporting this recurring issue.",
        ),
        PriorityFactor(
            name="Public & Infrastructure Impact",
            weight=0.15,
            raw_value=f"{category} ({int(open_ratio * 100)}% unresolved)",
            score_contribution=impact_contrib,
            explanation="Accounts for civic service criticality and proportion of unresolved tickets.",
        ),
    ]

    return PriorityScoreBreakdown(
        priority_score=total_score,
        priority_level=level,
        factors=factors,
    )


def score_to_level(score: float) -> str:
    if score >= 78.0:
        return "Critical"
    if score >= 58.0:
        return "High"
    if score >= 36.0:
        return "Medium"
    return "Low"

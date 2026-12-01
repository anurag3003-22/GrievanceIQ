"""Deterministic early-warning / repeat-failure risk engine.

Every number here is computed from stored complaint and intervention records.
No AI call, no randomness, no fabricated impact. The same input always
produces the same risk score, which makes alerting auditable for administrators.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.models.models import Complaint, Intervention, IssueCluster

CATEGORY_ACTIONS: Dict[str, tuple] = {
    "Roads": (
        "Commission a joint PWD site inspection with sub-base compaction and drainage testing before "
        "another surface patch is applied; cold-mix repairs have repeatedly failed here.",
        "Public Works Department (PWD)",
    ),
    "Drainage": (
        "Run CCTV / physical inspection of the drain line and desilt the trunk route before the next "
        "rain spell; verify whether temporary clearing keeps failing at the same section.",
        "Stormwater & Drainage Engineering",
    ),
    "Water Supply": (
        "Pressure-test the feeder main and sample water quality at the reported taps; check whether the "
        "leak/contamination point sits near a sewer crossing.",
        "Water Supply & Jal Board",
    ),
    "Sanitation": (
        "Audit collection frequency and black-spot clearance timings, and inspect whether bulk generators "
        "are dumping waste at the reported point.",
        "Solid Waste Management (SWM)",
    ),
    "Streetlights": (
        "Megger the feeder cable and inspect the timer/contactor assembly; repeated lamp-level "
        "replacements will not fix a circuit-level fault.",
        "Electrical & Streetlight Division",
    ),
    "Public Infrastructure": (
        "Inspect the structure/footpath for underlying damage and confirm which agency owns the asset "
        "before scheduling repairs.",
        "Municipal Engineering Department",
    ),
}

SEVERITY_WEIGHTS = {"Critical": 1.0, "High": 0.7, "Medium": 0.4, "Low": 0.15}


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


@dataclass
class EarlyWarningAssessment:
    risk_score: float
    risk_level: str
    risk_status: str
    headline: str
    reasons: List[Dict[str, Any]] = field(default_factory=list)
    recommended_action: str = ""
    recommended_department: str = ""
    evidence_complaint_ids: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    post_intervention_recurrence: bool = False
    intervention_id: Optional[str] = None
    intervention_title: Optional[str] = None
    intervention_status: Optional[str] = None


def assess_cluster_risk(
    cluster: IssueCluster,
    complaints: List[Complaint],
    interventions: List[Intervention],
    now: Optional[datetime] = None,
) -> EarlyWarningAssessment:
    now = now or datetime.now(timezone.utc)
    comps = sorted(complaints, key=lambda c: _as_utc(c.submitted_at) or now)
    total = len(comps)

    action_text, department = CATEGORY_ACTIONS.get(
        cluster.category, CATEGORY_ACTIONS["Public Infrastructure"]
    )

    if total == 0:
        return EarlyWarningAssessment(
            risk_score=0.0,
            risk_level="Low",
            risk_status="Insufficient Data",
            headline="No complaints currently linked to this cluster.",
            reasons=[],
            recommended_action="Re-check cluster assignment before acting on this pattern.",
            recommended_department=department,
            metrics={"total_complaints": 0, "priority_score": 0.0},
        )

    if total < 2:
        return EarlyWarningAssessment(
            risk_score=0.0,
            risk_level="Low",
            risk_status="Insufficient Recurrence",
            headline="Only one complaint is linked; this is not yet evidence of a recurring failure.",
            reasons=[],
            recommended_action="Monitor for additional reports before raising a recurrence alert.",
            recommended_department=department,
            metrics={"total_complaints": total, "priority_score": 0.0},
        )

    dates = [d for d in (_as_utc(c.submitted_at) for c in comps) if d]
    first_date = min(dates) if dates else now
    last_date = max(dates) if dates else now
    persistence_days = max(0, (last_date - first_date).days)

    reopened = sum(1 for c in comps if c.status == "Reopened")
    resolved = sum(1 for c in comps if c.status == "Resolved")
    unresolved = total - resolved
    unresolved_rate = unresolved / total
    open_now = sum(1 for c in comps if c.status in ("Open", "In Review", "Action Planned", "Clustered"))
    critical = sum(1 for c in comps if c.severity == "Critical")
    high = sum(1 for c in comps if c.severity == "High")
    severity_avg = sum(SEVERITY_WEIGHTS.get(c.severity, 0.4) for c in comps) / total
    reopen_rate = reopened / total
    priority_score = max(0.0, min(100.0, float(getattr(cluster, "priority_score", 0.0) or 0.0)))

    window_start = now - timedelta(days=14)
    previous_start = now - timedelta(days=28)
    last_14 = sum(1 for d in dates if d >= window_start)
    prev_14 = sum(1 for d in dates if previous_start <= d < window_start)
    if prev_14 == 0:
        trend_ratio = float(last_14) if last_14 else 0.0
    else:
        trend_ratio = round(last_14 / prev_14, 2)

    # --- Transparent weighted components (sum of maxima = 100) ---
    # Every component is derived from stored records; this is an auditable
    # prioritisation heuristic, not a prediction of future complaints.
    volume_points = min(total / 22.0, 1.0) * 24.0
    severity_points = severity_avg * 18.0
    persistence_points = min(persistence_days / 75.0, 1.0) * 14.0
    reopen_points = min(reopen_rate / 0.5, 1.0) * 16.0
    unresolved_points = unresolved_rate * 10.0

    growth = max(0.0, trend_ratio - 1.0)
    velocity_points = min(growth / 1.5, 1.0) * 6.0
    if last_14 >= 5:
        velocity_points = max(velocity_points, 4.0)
    velocity_points = min(velocity_points, 6.0)

    priority_points = (priority_score / 100.0) * 6.0

    # Post-intervention recurrence: complaints arriving after a completed or
    # monitoring intervention are the strongest signal that a fix did not hold.
    post_recurrence = 0
    latest_interv: Optional[Intervention] = None
    if interventions:
        latest_interv = sorted(
            interventions,
            key=lambda i: _as_utc(i.completed_at or i.created_at) or now,
            reverse=True,
        )[0]
        marker = _as_utc(latest_interv.completed_at or latest_interv.created_at) or now
        if latest_interv.status in ("Completed", "Monitoring"):
            post_recurrence = sum(1 for d in dates if d > marker)

    post_points = min(post_recurrence / 4.0, 1.0) * 6.0
    score = min(
        100.0,
        volume_points
        + severity_points
        + persistence_points
        + reopen_points
        + unresolved_points
        + velocity_points
        + priority_points
        + post_points,
    )

    if score >= 68:
        level = "Critical"
    elif score >= 52:
        level = "High"
    elif score >= 32:
        level = "Medium"
    else:
        level = "Low"

    if post_recurrence > 0:
        status = "Recurrence After Intervention"
    elif trend_ratio >= 1.6 and last_14 >= 3:
        status = "Escalating"
    elif persistence_days >= 45 and total >= 10:
        status = "Persistent"
    else:
        status = "Recurring"

    reasons: List[Dict[str, Any]] = []

    def add_reason(label: str, detail: str, points: float) -> None:
        if points > 0:
            reasons.append({"label": label, "detail": detail, "points": round(points, 1)})

    add_reason(
        "Repeat volume",
        f"{total} linked complaints, {unresolved} unresolved, across {max(1, persistence_days)} days.",
        volume_points,
    )
    if critical or high:
        add_reason(
            "Severity profile",
            f"{critical} critical and {high} high-severity reports ({round(severity_avg * 100)}% weighted severity).",
            severity_points,
        )
    add_reason(
        "Persistence",
        f"Issue has stayed active for {persistence_days} days since first report.",
        persistence_points,
    )
    if reopened:
        add_reason(
            "Reopened / repeat reports",
            f"{reopened} of {total} complaints were reopened ({round(reopen_rate * 100)}%).",
            reopen_points,
        )
    if unresolved:
        add_reason(
            "Unresolved backlog",
            f"{unresolved} of {total} complaints are not marked Resolved ({round(unresolved_rate * 100)}%).",
            unresolved_points,
        )
    if velocity_points > 0:
        add_reason(
            "Recent acceleration",
            f"{last_14} complaints in the last 14 days vs {prev_14} in the prior 14 days.",
            velocity_points,
        )
    if priority_score > 0:
        add_reason(
            "Existing priority score",
            f"Four-factor priority score is {priority_score}/100 ({cluster.priority_level}); used as a prioritisation input, not a prediction.",
            priority_points,
        )
    if post_recurrence:
        add_reason(
            "Recurrence after intervention",
            f"{post_recurrence} new complaints arrived after '{latest_interv.title}' was marked {latest_interv.status}.",
            post_points,
        )

    reasons.sort(key=lambda r: r["points"], reverse=True)

    if post_recurrence and latest_interv:
        action_text = (
            f"The earlier intervention '{latest_interv.title}' did not stop recurrence. Re-open the "
            f"investigation with {department} and verify the original fix on site before repeating it."
        )
    elif status == "Escalating":
        action_text = (
            f"Complaint rate is accelerating. Schedule an on-site inspection with {department} this week "
            "and record a dated preventive action."
        )

    headline = (
        f"{total} complaints over {max(1, persistence_days)} days, {unresolved} unresolved, "
        f"{reopened} reopened"
        + (f", {post_recurrence} after the previous fix" if post_recurrence else "")
        + f" — {status.lower()}."
    )

    evidence_ids = [c.id for c in sorted(comps, key=lambda c: _as_utc(c.submitted_at) or now, reverse=True)[:5]]

    return EarlyWarningAssessment(
        risk_score=round(score, 1),
        risk_level=level,
        risk_status=status,
        headline=headline,
        reasons=reasons,
        recommended_action=action_text,
        recommended_department=department,
        evidence_complaint_ids=evidence_ids,
        metrics={
            "total_complaints": total,
            "unresolved_complaints": unresolved,
            "open_complaints": open_now,
            "reopened_complaints": reopened,
            "critical_complaints": critical,
            "high_complaints": high,
            "persistence_days": persistence_days,
            "complaints_last_14_days": last_14,
            "complaints_previous_14_days": prev_14,
            "recent_trend_ratio": trend_ratio,
            "post_intervention_complaints": post_recurrence,
            "priority_score": priority_score,
        },
        post_intervention_recurrence=post_recurrence > 0,
        intervention_id=latest_interv.id if latest_interv else None,
        intervention_title=latest_interv.title if latest_interv else None,
        intervention_status=latest_interv.status if latest_interv else None,
    )

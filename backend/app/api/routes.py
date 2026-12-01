import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy import or_, text
from sqlalchemy.orm import Session

from app.ai.groq_service import (
    analyze_complaint_text,
    analyze_issue_cluster,
    get_ai_status,
)
from app.config import settings
from app.database.db import get_db
from app.models.models import (
    Complaint,
    Intervention,
    InterventionEvent,
    IssueCluster,
    MonitoringRecord,
    RootCauseAnalysis,
)
from app.schemas.schemas import (
    ClusterDetailResponse,
    ClusterSummaryResponse,
    ComplaintCreate,
    ComplaintCreateResponse,
    ComplaintResponse,
    ComplaintStatusPatch,
    ComplaintUpdate,
    DashboardStatsResponse,
    EarlyWarningItem,
    EarlyWarningListResponse,
    EarlyWarningReason,
    EarlyWarningSummary,
    EvidenceItem,
    HealthResponse,
    InterventionCreate,
    InterventionEventResponse,
    InterventionResponse,
    InterventionUpdate,
    InterventionVerificationRequest,
    MonitoringClusterSummary,
    MonitoringTimelinePoint,
    PendingActionItem,
    PriorityFactor,
    RootCauseAnalysisResponse,
)
from app.services.early_warning import assess_cluster_risk
from app.services.priority_scoring import calculate_cluster_priority
from app.services.similarity_engine import (
    find_similar_complaints,
    get_similarity_engine_name,
)

router = APIRouter(prefix="/api")


def _parse_json(raw: Optional[str], default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


_ELLIPSIS_RE = re.compile(r"(?:\.{3,}|…)")


def _normalize_evidence_text(value: str) -> str:
    """Lowercase, strip punctuation/ellipses, and collapse whitespace.

    Used only for verbatim support checks; it never alters stored text.
    """
    value = _ELLIPSIS_RE.sub(" ", value or "")
    value = re.sub(r"[^a-z0-9]+", " ", value.lower())
    return re.sub(r"\s+", " ", value).strip()


def _grounded_excerpt(complaint: Complaint, limit: int = 160) -> str:
    """Return verbatim text from the complaint record (never invented content)."""
    text = re.sub(r"\s+", " ", (complaint.description or "").strip())
    if not text:
        text = re.sub(r"\s+", " ", (complaint.title or "").strip())
    return text[:limit] + ("..." if len(text) > limit else "")


def _excerpt_is_supported(excerpt: str, complaint: Complaint) -> bool:
    """Check whether an excerpt is a verbatim (normalized) slice of the record."""
    normalized = _normalize_evidence_text(excerpt)
    if len(normalized) < 15:
        return False
    haystack = _normalize_evidence_text(f"{complaint.title} {complaint.description}")
    return normalized in haystack


def _complaint_to_schema(c: Complaint) -> ComplaintResponse:
    return ComplaintResponse(
        id=c.id,
        title=c.title,
        description=c.description,
        category=c.category,
        severity=c.severity,
        status=c.status,
        ward=c.ward,
        latitude=c.latitude,
        longitude=c.longitude,
        submitted_at=c.submitted_at,
        cluster_id=c.cluster_id,
        is_recurring=c.is_recurring,
        ai_metadata=_parse_json(c.ai_metadata_json, {}),
        is_demo=c.is_demo,
    )


def _analysis_to_schema(
    a: RootCauseAnalysis, complaints: Optional[List[Complaint]] = None
) -> RootCauseAnalysisResponse:
    raw_evidence = _parse_json(a.evidence, [])
    by_id = {c.id: c for c in complaints} if complaints is not None else None

    evidence_items: List[EvidenceItem] = []
    seen_ids = set()
    for item in raw_evidence:
        cid = str(item.get("complaint_id", "")).strip()
        if not cid or cid in seen_ids:
            continue
        seen_ids.add(cid)
        try:
            entry = EvidenceItem(**item)
        except Exception:
            continue
        if by_id is not None:
            match = by_id.get(cid)
            entry.verified = match is not None
            if match:
                entry.excerpt_verified = _excerpt_is_supported(entry.excerpt, match)
                entry.complaint_status = match.status
                entry.reported_at = match.submitted_at
        evidence_items.append(entry)

    verified = sum(1 for e in evidence_items if e.verified)
    grounded = sum(1 for e in evidence_items if e.verified and e.excerpt_verified)
    if by_id is not None:
        if evidence_items and verified == 0:
            note = "No cited complaint IDs matched current cluster records; evidence is unverified."
        elif verified < len(evidence_items):
            note = f"{verified} of {len(evidence_items)} citations verified against cluster records."
        elif evidence_items:
            note = "All cited complaint IDs verified against actual cluster records."
        else:
            note = "No specific complaint citations were provided."
        if evidence_items and grounded < verified:
            note = (
                f"{note} {verified - grounded} cited excerpt(s) could not be matched verbatim to "
                "the complaint text and should be treated as unverified."
            )
    else:
        note = ""

    return RootCauseAnalysisResponse(
        id=a.id,
        cluster_id=a.cluster_id,
        summary=a.summary,
        probable_causes=_parse_json(a.probable_causes, []),
        evidence=evidence_items,
        confidence=a.confidence,
        contributing_factors=_parse_json(a.contributing_factors, []),
        recommended_investigations=_parse_json(a.recommended_investigations, []),
        recommendations=_parse_json(a.recommendations, []),
        urgency=a.urgency,
        analysis_limitations=a.analysis_limitations,
        analysis_mode=a.analysis_mode,
        model_name=a.model_name,
        created_at=a.created_at,
        evidence_total=len(evidence_items),
        evidence_verified_count=verified,
        evidence_validation_note=note,
    )


def _intervention_to_schema(i: Intervention, cluster_title: Optional[str] = None) -> InterventionResponse:
    return InterventionResponse(
        id=i.id,
        cluster_id=i.cluster_id,
        cluster_title=cluster_title or (i.cluster.title if i.cluster else None),
        title=i.title,
        description=i.description,
        department=i.department,
        responsible_officer=i.responsible_officer,
        priority=i.priority,
        due_date=i.due_date,
        status=i.status,
        expected_outcome=i.expected_outcome,
        monitoring_metric=i.monitoring_metric,
        created_at=i.created_at,
        completed_at=i.completed_at,
        is_demo=i.is_demo,
    )


def _cluster_to_summary(cluster: IssueCluster) -> ClusterSummaryResponse:
    comps = cluster.complaints or []
    dates = [c.submitted_at for c in comps if c.submitted_at]
    reopened = sum(1 for c in comps if c.status == "Reopened")
    recurrence_count = max(0, len(comps) - 1) + reopened
    factors_raw = _parse_json(cluster.priority_factors_json, [])
    factors = [PriorityFactor(**f) for f in factors_raw] if factors_raw else []
    return ClusterSummaryResponse(
        id=cluster.id,
        title=cluster.title,
        category=cluster.category,
        ward=cluster.ward,
        latitude=cluster.latitude,
        longitude=cluster.longitude,
        created_at=cluster.created_at,
        updated_at=cluster.updated_at,
        priority_score=cluster.priority_score,
        priority_level=cluster.priority_level,
        priority_factors=factors,
        status=cluster.status,
        total_complaints=len(comps),
        recurrence_count=recurrence_count,
        first_reported_date=min(dates) if dates else None,
        latest_reported_date=max(dates) if dates else None,
        has_analysis=bool(cluster.analyses),
        is_demo=cluster.is_demo,
    )


def _to_early_warning(cluster: IssueCluster, assessment) -> EarlyWarningItem:
    return EarlyWarningItem(
        cluster_id=cluster.id,
        cluster_title=cluster.title,
        category=cluster.category,
        ward=cluster.ward,
        priority_level=cluster.priority_level,
        risk_score=assessment.risk_score,
        risk_level=assessment.risk_level,
        risk_status=assessment.risk_status,
        headline=assessment.headline,
        reasons=[EarlyWarningReason(**r) for r in assessment.reasons],
        recommended_action=assessment.recommended_action,
        recommended_department=assessment.recommended_department,
        evidence_complaint_ids=assessment.evidence_complaint_ids,
        metrics=assessment.metrics,
        post_intervention_recurrence=assessment.post_intervention_recurrence,
        intervention_id=assessment.intervention_id,
        intervention_title=assessment.intervention_title,
        intervention_status=assessment.intervention_status,
        is_demo=cluster.is_demo,
    )


def _is_meaningful_warning(item: EarlyWarningItem) -> bool:
    """Suppress alerts that are not about an actual recurring pattern."""
    return item.metrics.get("total_complaints", 0) >= 2 and item.risk_status not in (
        "Insufficient Data",
        "Insufficient Recurrence",
    )


def _recompute_cluster_score(db: Session, cluster_id: str) -> None:
    cluster = db.query(IssueCluster).filter(IssueCluster.id == cluster_id).first()
    if not cluster:
        return
    comps = db.query(Complaint).filter(Complaint.cluster_id == cluster_id).all()
    breakdown = calculate_cluster_priority(comps, cluster.category)
    cluster.priority_score = breakdown.priority_score
    cluster.priority_level = breakdown.priority_level
    cluster.priority_factors_json = json.dumps([f.model_dump() for f in breakdown.factors])
    cluster.updated_at = datetime.now(timezone.utc)
    db.add(cluster)


def _sync_cluster_status(db: Session, interv: Intervention) -> None:
    """Keep the parent cluster lifecycle in step with its intervention stage."""
    cluster = interv.cluster
    if not cluster:
        return
    if interv.status in ("Planned", "In progress"):
        cluster.status = "Intervention Planned"
    elif interv.status in ("Completed", "Monitoring"):
        cluster.status = "Monitoring"
    cluster.updated_at = datetime.now(timezone.utc)
    db.add(cluster)


def _log_intervention_event(
    db: Session,
    interv: Intervention,
    event_type: str,
    note: str,
    from_status: Optional[str] = None,
    to_status: Optional[str] = None,
    actor: str = "System",
) -> None:
    db.add(
        InterventionEvent(
            intervention_id=interv.id,
            event_type=event_type,
            from_status=from_status,
            to_status=to_status,
            note=note,
            actor=actor,
        )
    )


def _sanitize_evidence(raw_evidence: List, complaints: List[Complaint]) -> tuple[List[dict], List[str], int]:
    """Keep only evidence grounded in real complaints from this cluster.

    - Invalid or duplicate IDs are dropped before persistence.
    - Excerpts that are not a verbatim slice of the cited complaint are replaced
      with text taken from that complaint record. Nothing is invented.
    - ``supports_hypothesis`` remains an AI interpretation and is labelled as
      such in the UI.

    Returns (kept_items, invalid_ids, rewritten_excerpt_count).
    """
    by_id = {c.id: c for c in complaints}
    kept: List[dict] = []
    invalid: List[str] = []
    rewritten = 0
    seen = set()

    for item in raw_evidence:
        if hasattr(item, "model_dump"):
            data = item.model_dump()
        else:
            data = dict(item)
        cid = str(data.get("complaint_id", "")).strip()
        if cid in seen:
            continue
        seen.add(cid)

        complaint = by_id.get(cid)
        if complaint is None:
            invalid.append(cid or "missing-id")
            continue

        excerpt = str(data.get("excerpt", "")).strip()
        if not _excerpt_is_supported(excerpt, complaint):
            excerpt = _grounded_excerpt(complaint)
            rewritten += 1

        kept.append(
            {
                "complaint_id": cid,
                "excerpt": excerpt[:400],
                "supports_hypothesis": str(data.get("supports_hypothesis", "")),
            }
        )
    return kept, invalid, rewritten


def _deterministic_evidence(complaints: List[Complaint], category: str) -> List[dict]:
    """Build truthful evidence extracts from the newest actual complaints."""
    ordered = sorted(complaints, key=lambda c: c.submitted_at or datetime.now(timezone.utc), reverse=True)[:5]
    evidence = []
    for c in ordered:
        evidence.append(
            {
                "complaint_id": c.id,
                "excerpt": _grounded_excerpt(c),
                "supports_hypothesis": (
                    f"Observed {c.severity.lower()}-severity {category.lower()} failure reported by a citizen "
                    f"in {c.ward}."
                ),
            }
        )
    return evidence


def _create_cluster_from_matches(
    db: Session,
    payload: ComplaintCreate,
    matches: List,
) -> IssueCluster:
    """Create a new recurring cluster from strongly similar standalone reports."""
    candidate_ids = [m.complaint_id for m in matches]
    candidates = db.query(Complaint).filter(Complaint.id.in_(candidate_ids)).all() if candidate_ids else []
    lats = [payload.latitude] + [c.latitude for c in candidates]
    lons = [payload.longitude] + [c.longitude for c in candidates]
    cluster = IssueCluster(
        id=_next_id(db, IssueCluster, "CLU", 3),
        title=f"Emerging {payload.category} Recurrence in {payload.ward}",
        category=payload.category,
        ward=payload.ward,
        latitude=round(sum(lats) / len(lats), 6),
        longitude=round(sum(lons) / len(lons), 6),
        status="Active",
        is_demo=False,
    )
    db.add(cluster)
    db.flush()
    for comp in candidates:
        comp.cluster_id = cluster.id
        comp.is_recurring = True
        if comp.status in ("Open", "In Review"):
            comp.status = "Clustered"
        db.add(comp)
    # Keep the API response consistent: these matches now belong to the new cluster.
    for match in matches:
        match.cluster_id = cluster.id
    return cluster


def _maybe_promote_new_pattern(
    db: Session,
    payload: ComplaintCreate,
    matches: List,
) -> Optional[IssueCluster]:
    """
    Promote a genuinely new recurring pattern into a cluster.

    Guardrails: only unclustered complaints, same category and ward, strong
    semantic/combined similarity, and at least two prior reports (three total)
    so a single duplicate cannot create a cluster.
    """
    candidates = [
        m
        for m in matches
        if m.cluster_id is None
        and m.category_compatible
        and m.similarity_score >= 0.55
        and m.semantic_score >= 0.30
        and m.distance_km <= 3.5
        and m.ward.strip().lower() == payload.ward.strip().lower()
    ]
    if len(candidates) < 2:
        return None
    return _create_cluster_from_matches(db, payload, candidates)


_SAFE_ID_PATTERN = r"^[A-Za-z0-9_-]+$"


def _next_id(db: Session, model_cls, prefix: str, width: int = 4) -> str:
    """Return the next human-readable ID without loading unrelated rows."""
    rows = db.query(model_cls.id).filter(model_cls.id.like(f"{prefix}-%")).all()
    max_num = 0
    for (rid,) in rows:
        if rid and rid.startswith(prefix + "-"):
            try:
                num = int(rid.split("-")[1])
                if num > max_num:
                    max_num = num
            except ValueError:
                pass
    return f"{prefix}-{max_num + 1:0{width}d}"


# --- Health ---


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)):
    """Liveness/readiness probe with database and AI capability status."""
    total_complaints = db.query(Complaint).count()
    total_clusters = db.query(IssueCluster).count()
    try:
        db.execute(text("SELECT 1"))
        database_connected = True
    except Exception:
        database_connected = False
    ai_status = get_ai_status()
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        ai_enabled=ai_status["ai_enabled"],
        ai_model=ai_status["model"],
        similarity_engine=get_similarity_engine_name(),
        database_connected=database_connected,
        total_complaints=total_complaints,
        total_clusters=total_clusters,
    )


# --- Complaints ---


@router.get("/complaints", response_model=List[ComplaintResponse])
def list_complaints(
    search: Optional[str] = Query(None, max_length=200),
    category: Optional[str] = Query(None, max_length=100),
    status: Optional[str] = Query(None, max_length=64),
    severity: Optional[str] = Query(None, max_length=32),
    cluster_id: Optional[str] = Query(None, max_length=32),
    recurring_only: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
):
    """List grievances with optional filters.

    Search is pushed down to SQL (with LIKE wildcards escaped) instead of
    loading every row into memory first.
    """
    q = db.query(Complaint)
    if category and category != "All":
        q = q.filter(Complaint.category == category)
    if status and status != "All":
        q = q.filter(Complaint.status == status)
    if severity and severity != "All":
        q = q.filter(Complaint.severity == severity)
    if cluster_id:
        q = q.filter(Complaint.cluster_id == cluster_id)
    if recurring_only is True:
        q = q.filter(Complaint.is_recurring.is_(True))
    elif recurring_only is False:
        q = q.filter(Complaint.is_recurring.is_(False))

    if search and search.strip():
        raw = search.strip()
        escaped = raw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        q = q.filter(
            or_(
                Complaint.id.ilike(pattern, escape="\\"),
                Complaint.title.ilike(pattern, escape="\\"),
                Complaint.description.ilike(pattern, escape="\\"),
                Complaint.ward.ilike(pattern, escape="\\"),
                Complaint.cluster_id.ilike(pattern, escape="\\"),
            )
        )

    items = q.order_by(Complaint.submitted_at.desc()).all()
    return [_complaint_to_schema(c) for c in items]


@router.post("/complaints", response_model=ComplaintCreateResponse, status_code=201)
def create_complaint(payload: ComplaintCreate, db: Session = Depends(get_db)):
    """Ingest a grievance: AI extraction, similarity match, cluster routing.

    Near-duplicates are recorded and flagged for review rather than dropped.
    """
    # 1. AI Extraction
    ai_extraction = analyze_complaint_text(
        title=payload.title,
        description=payload.description,
        category=payload.category,
        ward=payload.ward,
        severity=payload.severity,
    )

    # 2. Similarity Matching against existing complaints
    existing = db.query(Complaint).all()
    similar_matches, assigned_cluster_id, assignment_note = find_similar_complaints(
        title=payload.title,
        description=payload.description,
        category=payload.category,
        ward=payload.ward,
        latitude=payload.latitude,
        longitude=payload.longitude,
        existing_complaints=existing,
    )

    if not assigned_cluster_id:
        promoted = _maybe_promote_new_pattern(db, payload, similar_matches)
        if promoted:
            assigned_cluster_id = promoted.id
            assignment_note = (
                f"New recurring pattern detected: auto-created cluster {promoted.id} from strongly "
                f"similar standalone reports in {payload.ward}. Administrator review recommended."
            )

    # Soft duplicate check: warn and link, but never silently discard a citizen report.
    duplicate_suspected = False
    duplicate_of: Optional[str] = None
    duplicate_note = ""
    if similar_matches:
        top_match = max(similar_matches, key=lambda m: m.similarity_score)
        if top_match.similarity_score >= 0.9 and top_match.category == payload.category:
            duplicate_suspected = True
            duplicate_of = top_match.complaint_id
            duplicate_note = (
                f"{round(top_match.similarity_score * 100)}% similar to existing report {top_match.complaint_id}. "
                "Recorded and flagged for administrator review rather than rejected."
            )

    new_id = _next_id(db, Complaint, "GRV", 4)
    submitted_dt = payload.submitted_at or datetime.now(timezone.utc)
    if submitted_dt.tzinfo is None:
        submitted_dt = submitted_dt.replace(tzinfo=timezone.utc)

    comp = Complaint(
        id=new_id,
        title=payload.title,
        description=payload.description,
        category=payload.category,
        severity=payload.severity,
        status="Clustered" if assigned_cluster_id else "Open",
        ward=payload.ward,
        latitude=payload.latitude,
        longitude=payload.longitude,
        submitted_at=submitted_dt,
        cluster_id=assigned_cluster_id,
        is_recurring=bool(assigned_cluster_id or len(similar_matches) > 0),
        ai_metadata_json=json.dumps(ai_extraction.model_dump()),
        is_demo=False,
    )
    db.add(comp)
    db.flush()

    if assigned_cluster_id:
        _recompute_cluster_score(db, assigned_cluster_id)

    db.commit()
    db.refresh(comp)

    return ComplaintCreateResponse(
        complaint=_complaint_to_schema(comp),
        ai_extraction=ai_extraction,
        similar_matches=similar_matches,
        assigned_cluster_id=assigned_cluster_id,
        cluster_assignment_note=assignment_note,
        duplicate_suspected=duplicate_suspected,
        duplicate_of=duplicate_of,
        duplicate_note=duplicate_note,
    )


@router.get("/complaints/{complaint_id}", response_model=ComplaintResponse)
def get_complaint(
    complaint_id: str = Path(..., min_length=1, max_length=32, pattern=_SAFE_ID_PATTERN),
    db: Session = Depends(get_db),
):
    """Return one grievance by its ``GRV-`` identifier."""
    comp = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail=f"Complaint {complaint_id} not found")
    return _complaint_to_schema(comp)


@router.put("/complaints/{complaint_id}", response_model=ComplaintResponse)
def update_complaint(
    payload: ComplaintUpdate,
    complaint_id: str = Path(..., min_length=1, max_length=32, pattern=_SAFE_ID_PATTERN),
    db: Session = Depends(get_db),
):
    """Update editable grievance fields and keep cluster scores consistent."""
    comp = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail=f"Complaint {complaint_id} not found")

    old_cluster = comp.cluster_id
    update_data = payload.model_dump(exclude_unset=True)
    if "cluster_id" in update_data and update_data["cluster_id"]:
        exists = db.query(IssueCluster).filter(IssueCluster.id == update_data["cluster_id"]).first()
        if not exists:
            raise HTTPException(status_code=404, detail=f"Target cluster {update_data['cluster_id']} not found")

    for field, val in update_data.items():
        setattr(comp, field, val)

    if comp.cluster_id:
        comp.is_recurring = True
    elif comp.status == "Clustered":
        # Unassigned complaints should not remain in a cluster-only status.
        comp.status = "Open"

    db.add(comp)
    db.flush()

    if old_cluster:
        _recompute_cluster_score(db, old_cluster)
    if comp.cluster_id and comp.cluster_id != old_cluster:
        _recompute_cluster_score(db, comp.cluster_id)

    db.commit()
    db.refresh(comp)
    return _complaint_to_schema(comp)


@router.patch("/complaints/{complaint_id}/status", response_model=ComplaintResponse)
def patch_complaint_status(
    payload: ComplaintStatusPatch,
    complaint_id: str = Path(..., min_length=1, max_length=32, pattern=_SAFE_ID_PATTERN),
    db: Session = Depends(get_db),
):
    """Update only the workflow status (validated against known statuses)."""
    comp = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail=f"Complaint {complaint_id} not found")
    comp.status = payload.status
    if payload.status == "Reopened":
        comp.is_recurring = True
    db.add(comp)
    db.flush()
    if comp.cluster_id:
        _recompute_cluster_score(db, comp.cluster_id)
    db.commit()
    db.refresh(comp)
    return _complaint_to_schema(comp)


# --- Issue Clusters & Root-Cause Intelligence ---


@router.get("/clusters", response_model=List[ClusterSummaryResponse])
def list_clusters(
    category: Optional[str] = Query(None, max_length=100),
    priority_level: Optional[str] = Query(None, max_length=32),
    status: Optional[str] = Query(None, max_length=64),
    db: Session = Depends(get_db),
):
    """List recurring issue clusters ordered by priority score."""
    q = db.query(IssueCluster)
    if category and category != "All":
        q = q.filter(IssueCluster.category == category)
    if priority_level and priority_level != "All":
        q = q.filter(IssueCluster.priority_level == priority_level)
    if status and status != "All":
        q = q.filter(IssueCluster.status == status)
    clusters = q.order_by(IssueCluster.priority_score.desc()).all()
    return [_cluster_to_summary(c) for c in clusters]


@router.get("/clusters/{cluster_id}", response_model=ClusterDetailResponse)
def get_cluster_detail(
    cluster_id: str = Path(..., min_length=1, max_length=32, pattern=_SAFE_ID_PATTERN),
    db: Session = Depends(get_db),
):
    """Return a cluster with its complaints, latest analysis, and actions."""
    cluster = db.query(IssueCluster).filter(IssueCluster.id == cluster_id).first()
    if not cluster:
        raise HTTPException(status_code=404, detail=f"Cluster {cluster_id} not found")

    summary = _cluster_to_summary(cluster)
    comps = sorted(cluster.complaints, key=lambda x: x.submitted_at, reverse=True)
    latest_analysis = (
        db.query(RootCauseAnalysis)
        .filter(RootCauseAnalysis.cluster_id == cluster_id)
        .order_by(RootCauseAnalysis.created_at.desc())
        .first()
    )
    interventions = (
        db.query(Intervention)
        .filter(Intervention.cluster_id == cluster_id)
        .order_by(Intervention.created_at.desc())
        .all()
    )

    # Historical recurrence pattern grouped by week
    weekly_counts: Dict[str, int] = defaultdict(int)
    for c in comps:
        if c.submitted_at:
            week_key = c.submitted_at.strftime("%Y-W%W")
            weekly_counts[week_key] += 1
    historical_pattern = [{"week": k, "count": weekly_counts[k]} for k in sorted(weekly_counts.keys())]

    return ClusterDetailResponse(
        **summary.model_dump(),
        complaints=[_complaint_to_schema(c) for c in comps],
        latest_analysis=(_analysis_to_schema(latest_analysis, comps) if latest_analysis else None),
        interventions=[_intervention_to_schema(i, cluster.title) for i in interventions],
        historical_pattern=historical_pattern,
    )


@router.post("/clusters/{cluster_id}/analyze", response_model=RootCauseAnalysisResponse)
def trigger_cluster_analysis(
    cluster_id: str = Path(..., min_length=1, max_length=32, pattern=_SAFE_ID_PATTERN),
    db: Session = Depends(get_db),
):
    """Generate (and validate) a new evidence-grounded root-cause analysis."""
    cluster = db.query(IssueCluster).filter(IssueCluster.id == cluster_id).first()
    if not cluster:
        raise HTTPException(status_code=404, detail=f"Cluster {cluster_id} not found")

    comps = db.query(Complaint).filter(Complaint.cluster_id == cluster_id).order_by(Complaint.submitted_at.desc()).all()

    payload = analyze_issue_cluster(
        cluster_id=cluster.id,
        cluster_title=cluster.title,
        category=cluster.category,
        ward=cluster.ward,
        complaints=comps,
    )

    # Validate every AI/fallback citation against actual cluster records before
    # persisting it. Invalid IDs are removed, unsupported excerpts are replaced
    # with verbatim record text, and every adjustment is disclosed.
    kept_evidence, invalid_ids, rewritten_excerpts = _sanitize_evidence(payload.evidence, comps)
    rebuilt = False
    if not kept_evidence and comps:
        kept_evidence = _deterministic_evidence(comps, cluster.category)
        rebuilt = True

    limitation_parts = [payload.analysis_limitations.strip()]
    if invalid_ids:
        unique_invalid = sorted(set(invalid_ids))
        limitation_parts.append(
            f"Evidence validation removed {len(invalid_ids)} citation(s) that did not match any "
            f"complaint in this cluster: {', '.join(unique_invalid[:8])}."
        )
    if rewritten_excerpts:
        limitation_parts.append(
            f"Evidence validation replaced {rewritten_excerpts} excerpt(s) that could not be found "
            "verbatim in the cited complaint with text taken directly from that complaint record."
        )
    if rebuilt:
        limitation_parts.append(
            "No usable citation survived validation; evidence was rebuilt from the newest linked "
            "complaint records (deterministic, not AI-generated)."
        )
    if not comps:
        limitation_parts.append("No complaint records are linked to this cluster, so no evidence could be validated.")
    limitations = " ".join(part for part in limitation_parts if part).strip()

    rca = RootCauseAnalysis(
        cluster_id=cluster.id,
        summary=payload.cluster_summary,
        probable_causes=json.dumps([p.model_dump() for p in payload.probable_root_causes]),
        evidence=json.dumps(kept_evidence),
        confidence=payload.confidence,
        contributing_factors=json.dumps(payload.contributing_factors),
        recommended_investigations=json.dumps(payload.recommended_investigations),
        recommendations=json.dumps([r.model_dump() for r in payload.preventive_actions]),
        urgency=payload.urgency,
        analysis_limitations=limitations,
        analysis_mode=payload.analysis_mode,
        model_name=payload.model_name,
    )
    db.add(rca)
    _recompute_cluster_score(db, cluster.id)
    db.commit()
    db.refresh(rca)
    return _analysis_to_schema(rca, comps)


@router.get("/clusters/{cluster_id}/analysis", response_model=RootCauseAnalysisResponse)
def get_cluster_analysis(
    cluster_id: str = Path(..., min_length=1, max_length=32, pattern=_SAFE_ID_PATTERN),
    db: Session = Depends(get_db),
):
    """Return the most recent stored analysis for a cluster."""
    rca = (
        db.query(RootCauseAnalysis)
        .filter(RootCauseAnalysis.cluster_id == cluster_id)
        .order_by(RootCauseAnalysis.created_at.desc())
        .first()
    )
    if not rca:
        raise HTTPException(status_code=404, detail=f"No analysis found for cluster {cluster_id}")
    comps = db.query(Complaint).filter(Complaint.cluster_id == cluster_id).all()
    return _analysis_to_schema(rca, comps)


# --- Early Warning Intelligence ---


@router.get("/early-warnings", response_model=EarlyWarningListResponse)
def list_early_warnings(
    limit: int = Query(20, ge=1, le=100),
    risk_level: Optional[str] = Query(None, max_length=32),
    db: Session = Depends(get_db),
):
    """Deterministic repeat-failure risk ranking with human-readable explanations."""
    now = datetime.now(timezone.utc)
    clusters = db.query(IssueCluster).all()
    warnings: List[EarlyWarningItem] = []

    for cluster in clusters:
        comps = db.query(Complaint).filter(Complaint.cluster_id == cluster.id).all()
        interventions = db.query(Intervention).filter(Intervention.cluster_id == cluster.id).all()
        assessment = assess_cluster_risk(cluster, comps, interventions, now=now)
        warning = _to_early_warning(cluster, assessment)
        if _is_meaningful_warning(warning):
            warnings.append(warning)

    if risk_level and risk_level != "All":
        warnings = [w for w in warnings if w.risk_level == risk_level]

    warnings.sort(key=lambda w: (-w.risk_score, w.cluster_id))
    summary = EarlyWarningSummary(
        total=len(warnings),
        critical=sum(1 for w in warnings if w.risk_level == "Critical"),
        high=sum(1 for w in warnings if w.risk_level == "High"),
        medium=sum(1 for w in warnings if w.risk_level == "Medium"),
        low=sum(1 for w in warnings if w.risk_level == "Low"),
    )
    return EarlyWarningListResponse(generated_at=now, summary=summary, warnings=warnings[:limit])


# --- Interventions ---


@router.post("/clusters/{cluster_id}/interventions", response_model=InterventionResponse, status_code=201)
def create_intervention(
    payload: InterventionCreate,
    cluster_id: str = Path(..., min_length=1, max_length=32, pattern=_SAFE_ID_PATTERN),
    db: Session = Depends(get_db),
):
    """Create a preventive action and record an actual measured baseline."""
    cluster = db.query(IssueCluster).filter(IssueCluster.id == cluster_id).first()
    if not cluster:
        raise HTTPException(status_code=404, detail=f"Cluster {cluster_id} not found")

    new_id = _next_id(db, Intervention, "INT", 3)
    due_dt = payload.due_date
    if due_dt.tzinfo is None:
        due_dt = due_dt.replace(tzinfo=timezone.utc)

    completed_dt = datetime.now(timezone.utc) if payload.status in ("Completed", "Monitoring") else None
    interv = Intervention(
        id=new_id,
        cluster_id=cluster.id,
        cluster=cluster,
        title=payload.title,
        description=payload.description,
        department=payload.department,
        responsible_officer=payload.responsible_officer,
        priority=payload.priority,
        due_date=due_dt,
        status=payload.status,
        expected_outcome=payload.expected_outcome,
        monitoring_metric=payload.monitoring_metric,
        completed_at=completed_dt,
        is_demo=False,
    )
    db.add(interv)

    _sync_cluster_status(db, interv)
    _log_intervention_event(
        db,
        interv,
        event_type="created",
        note=(
            f"Preventive action assigned to {payload.department} "
            f"({payload.responsible_officer}); due {due_dt.strftime('%Y-%m-%d')}."
        ),
        to_status=payload.status,
    )

    # Record an actual (non-simulated) baseline monitoring entry
    actual_count = db.query(Complaint).filter(Complaint.cluster_id == cluster.id).count()
    db.add(
        MonitoringRecord(
            cluster_id=cluster.id,
            intervention_id=new_id,
            monitoring_date=datetime.now(timezone.utc),
            complaint_count=actual_count,
            period_type="before_intervention",
            notes=f"Actual measured baseline at intervention creation ({new_id})",
            is_simulated=False,
        )
    )

    db.commit()
    db.refresh(interv)
    return _intervention_to_schema(interv, cluster.title)


@router.get("/interventions", response_model=List[InterventionResponse])
def list_interventions(
    status: Optional[str] = Query(None, max_length=64),
    cluster_id: Optional[str] = Query(None, max_length=32),
    db: Session = Depends(get_db),
):
    """List preventive actions, optionally filtered by status or cluster."""
    q = db.query(Intervention)
    if status and status != "All":
        q = q.filter(Intervention.status == status)
    if cluster_id:
        q = q.filter(Intervention.cluster_id == cluster_id)
    items = q.order_by(Intervention.created_at.desc()).all()
    return [_intervention_to_schema(i) for i in items]


@router.put("/interventions/{intervention_id}", response_model=InterventionResponse)
def update_intervention(
    payload: InterventionUpdate,
    intervention_id: str = Path(..., min_length=1, max_length=32, pattern=_SAFE_ID_PATTERN),
    db: Session = Depends(get_db),
):
    """Update an action and append a human-readable audit event."""
    interv = db.query(Intervention).filter(Intervention.id == intervention_id).first()
    if not interv:
        raise HTTPException(status_code=404, detail=f"Intervention {intervention_id} not found")

    update_data = payload.model_dump(exclude_unset=True)
    old_status = interv.status
    old_department = interv.department
    old_officer = interv.responsible_officer

    for field, val in update_data.items():
        setattr(interv, field, val)

    if "status" in update_data:
        if interv.status in ("Completed", "Monitoring"):
            if interv.completed_at is None:
                interv.completed_at = datetime.now(timezone.utc)
        else:
            interv.completed_at = None
        _sync_cluster_status(db, interv)

    if interv.status != old_status:
        _log_intervention_event(
            db,
            interv,
            event_type="status_changed",
            note=f"Status moved from {old_status} to {interv.status}.",
            from_status=old_status,
            to_status=interv.status,
        )
    if interv.department != old_department or interv.responsible_officer != old_officer:
        _log_intervention_event(
            db,
            interv,
            event_type="reassigned",
            note=(f"Assignment changed to {interv.department} ({interv.responsible_officer})."),
            from_status=interv.status,
            to_status=interv.status,
        )
    other_fields = {f for f in update_data if f not in ("status", "department", "responsible_officer")}
    if other_fields:
        _log_intervention_event(
            db,
            interv,
            event_type="updated",
            note=f"Updated fields: {', '.join(sorted(other_fields))}.",
            from_status=interv.status,
            to_status=interv.status,
        )

    db.add(interv)
    db.commit()
    db.refresh(interv)
    return _intervention_to_schema(interv)


@router.get(
    "/interventions/{intervention_id}/history",
    response_model=List[InterventionEventResponse],
)
def get_intervention_history(
    intervention_id: str = Path(..., min_length=1, max_length=32, pattern=_SAFE_ID_PATTERN),
    db: Session = Depends(get_db),
):
    """Return the append-only audit trail for one preventive action."""
    interv = db.query(Intervention).filter(Intervention.id == intervention_id).first()
    if not interv:
        raise HTTPException(status_code=404, detail=f"Intervention {intervention_id} not found")
    events = (
        db.query(InterventionEvent)
        .filter(InterventionEvent.intervention_id == intervention_id)
        .order_by(InterventionEvent.created_at.asc(), InterventionEvent.id.asc())
        .all()
    )
    return [InterventionEventResponse.model_validate(e) for e in events]


@router.post(
    "/interventions/{intervention_id}/verify",
    response_model=List[InterventionEventResponse],
    status_code=201,
)
def record_intervention_verification(
    payload: InterventionVerificationRequest,
    intervention_id: str = Path(..., min_length=1, max_length=32, pattern=_SAFE_ID_PATTERN),
    db: Session = Depends(get_db),
):
    """Record a field-verification outcome instead of assuming an action worked."""
    interv = db.query(Intervention).filter(Intervention.id == intervention_id).first()
    if not interv:
        raise HTTPException(status_code=404, detail=f"Intervention {intervention_id} not found")

    note = f"Field verification by {payload.verified_by}: {payload.outcome}."
    if payload.note:
        note = f"{note} {payload.note.strip()}"
    _log_intervention_event(
        db,
        interv,
        event_type="verification",
        note=note,
        to_status=interv.status,
        actor=payload.verified_by,
    )
    db.commit()

    events = (
        db.query(InterventionEvent)
        .filter(InterventionEvent.intervention_id == intervention_id)
        .order_by(InterventionEvent.created_at.asc(), InterventionEvent.id.asc())
        .all()
    )
    return [InterventionEventResponse.model_validate(e) for e in events]


# --- Recurrence Monitoring ---


@router.get("/monitoring", response_model=List[MonitoringClusterSummary])
def get_monitoring_summary(db: Session = Depends(get_db)):
    """Pre/post intervention recurrence trends, scoped per intervention."""
    interventions = db.query(Intervention).order_by(Intervention.created_at.desc()).all()
    summaries: List[MonitoringClusterSummary] = []

    for interv in interventions:
        cluster = interv.cluster
        if not cluster:
            continue
        # Scope records to this specific intervention. Earlier versions summed
        # every record in the cluster, which inflated before/after totals once a
        # second intervention existed on the same cluster.
        records = (
            db.query(MonitoringRecord)
            .filter(
                MonitoringRecord.cluster_id == cluster.id,
                MonitoringRecord.intervention_id == interv.id,
            )
            .order_by(MonitoringRecord.monitoring_date.asc())
            .all()
        )
        if not records:
            # Backward compatibility for legacy cluster-level records with no
            # intervention id.
            records = (
                db.query(MonitoringRecord)
                .filter(
                    MonitoringRecord.cluster_id == cluster.id,
                    MonitoringRecord.intervention_id.is_(None),
                )
                .order_by(MonitoringRecord.monitoring_date.asc())
                .all()
            )
        before_pts = [r for r in records if r.period_type == "before_intervention"]
        after_pts = [r for r in records if r.period_type == "after_intervention"]

        before_total = sum(r.complaint_count for r in before_pts)
        after_total = sum(r.complaint_count for r in after_pts)
        before_avg = before_total / len(before_pts) if before_pts else 0.0
        after_avg = after_total / len(after_pts) if after_pts else 0.0

        if before_avg > 0 and after_pts:
            change_pct = round(((after_avg - before_avg) / before_avg) * 100.0, 1)
            if change_pct <= -20.0:
                trend = "Decreasing"
            elif change_pct >= 15.0:
                trend = "Increasing"
            else:
                trend = "Stable"
        else:
            change_pct = 0.0
            trend = "Insufficient Data"

        contains_sim = any(r.is_simulated for r in records)
        if contains_sim:
            evidence_note = (
                "Includes simulated demonstration time-series data. Observed correlation is not proof "
                "of causality without sustained field verification."
            )
        else:
            evidence_note = (
                "Based on actual measured complaint records. Continued post-intervention monitoring is "
                "required before concluding effectiveness."
            )

        timeline = [
            MonitoringTimelinePoint(
                date=r.monitoring_date.strftime("%Y-%m-%d"),
                complaint_count=r.complaint_count,
                period_type=r.period_type,
                notes=r.notes,
                is_simulated=r.is_simulated,
            )
            for r in records
        ]

        if records:
            period_str = (
                f"{records[0].monitoring_date.strftime('%b %d')} – {records[-1].monitoring_date.strftime('%b %d, %Y')}"
            )
        else:
            period_str = "Baseline recorded"

        summaries.append(
            MonitoringClusterSummary(
                cluster_id=cluster.id,
                cluster_title=cluster.title,
                category=cluster.category,
                ward=cluster.ward,
                intervention_id=interv.id,
                intervention_title=interv.title,
                intervention_status=interv.status,
                intervention_date=interv.completed_at or interv.created_at,
                complaints_before=before_total,
                complaints_after=after_total,
                estimated_change_pct=change_pct,
                recurrence_trend=trend,
                monitoring_period=period_str,
                contains_simulated_data=contains_sim,
                evidence_note=evidence_note,
                timeline=timeline,
            )
        )

    return summaries


# --- Dashboard Stats ---


@router.get("/dashboard/stats", response_model=DashboardStatsResponse)
def get_dashboard_stats(db: Session = Depends(get_db)):
    """Aggregate KPIs, alerts, and pending actions for the executive view."""
    complaints = db.query(Complaint).order_by(Complaint.submitted_at.desc()).all()
    clusters = db.query(IssueCluster).order_by(IssueCluster.priority_score.desc()).all()
    interventions = db.query(Intervention).all()

    total = len(complaints)
    recurring = sum(1 for c in complaints if c.is_recurring)
    resolved = sum(1 for c in complaints if c.status == "Resolved")
    reopened = sum(1 for c in complaints if c.status == "Reopened")
    active_clusters = sum(1 for cl in clusters if cl.status != "Resolved")
    high_prio = sum(1 for cl in clusters if cl.priority_level in ("Critical", "High"))

    # Over time (grouped by date)
    daily_map: Dict[str, Dict[str, int]] = defaultdict(lambda: {"total": 0, "recurring": 0})
    for c in complaints:
        if c.submitted_at:
            d = c.submitted_at.strftime("%Y-%m-%d")
            daily_map[d]["total"] += 1
            if c.is_recurring:
                daily_map[d]["recurring"] += 1
    complaints_over_time = [
        {"date": d, "total": daily_map[d]["total"], "recurring": daily_map[d]["recurring"]}
        for d in sorted(daily_map.keys())
    ]

    # By category
    cat_counts = Counter(c.category for c in complaints)
    complaints_by_category = [{"category": cat, "count": cnt} for cat, cnt in cat_counts.most_common()]

    # Recurring vs non-recurring
    non_recurring = total - recurring
    recurring_vs_non_recurring = [
        {"name": "Recurring (Clustered / Repeat)", "value": recurring},
        {"name": "Non-Recurring (Isolated)", "value": non_recurring},
    ]

    # Priority distribution
    prio_counts = Counter(cl.priority_level for cl in clusters)
    priority_distribution = [
        {"level": lvl, "count": prio_counts.get(lvl, 0)} for lvl in ["Critical", "High", "Medium", "Low"]
    ]

    # Intervention effectiveness summary
    int_status_counts = Counter(i.status for i in interventions)
    intervention_effectiveness = [
        {"status": st, "count": int_status_counts.get(st, 0)}
        for st in ["Planned", "In progress", "Completed", "Monitoring"]
    ]

    # Early-warning intelligence (deterministic, derived from stored records)
    now = datetime.now(timezone.utc)
    warning_items = [
        _to_early_warning(cl, assess_cluster_risk(cl, cl.complaints or [], cl.interventions or [], now=now))
        for cl in clusters
    ]
    warning_items = [w for w in warning_items if _is_meaningful_warning(w)]
    warning_items.sort(key=lambda w: (-w.risk_score, w.cluster_id))
    warning_summary = EarlyWarningSummary(
        total=len(warning_items),
        critical=sum(1 for w in warning_items if w.risk_level == "Critical"),
        high=sum(1 for w in warning_items if w.risk_level == "High"),
        medium=sum(1 for w in warning_items if w.risk_level == "Medium"),
        low=sum(1 for w in warning_items if w.risk_level == "Low"),
    )

    # Preventive actions needing attention (overdue first, then nearest due date)
    pending_actions: List[PendingActionItem] = []
    for i in interventions:
        if i.status not in ("Planned", "In progress"):
            continue
        due = i.due_date if i.due_date.tzinfo else i.due_date.replace(tzinfo=timezone.utc)
        pending_actions.append(
            PendingActionItem(
                id=i.id,
                cluster_id=i.cluster_id,
                cluster_title=i.cluster.title if i.cluster else None,
                title=i.title,
                department=i.department,
                responsible_officer=i.responsible_officer,
                due_date=due,
                status=i.status,
                days_until_due=(due - now).days,
                overdue=due < now,
            )
        )
    pending_actions.sort(key=lambda p: (not p.overdue, p.due_date))
    pending_summary = {
        "total_pending": len(pending_actions),
        "overdue": sum(1 for p in pending_actions if p.overdue),
        "due_this_week": sum(1 for p in pending_actions if not p.overdue and p.days_until_due <= 7),
        "in_progress": sum(1 for p in pending_actions if p.status == "In progress"),
        "planned": sum(1 for p in pending_actions if p.status == "Planned"),
    }

    return DashboardStatsResponse(
        total_grievances=total,
        recurring_complaints=recurring,
        recurring_percentage=round((recurring / total) * 100.0, 1) if total else 0.0,
        active_clusters=active_clusters,
        high_priority_issues=high_prio,
        resolved_complaints=resolved,
        resolution_rate=round((resolved / total) * 100.0, 1) if total else 0.0,
        reopened_complaints=reopened,
        recurrence_rate=round((reopened / total) * 100.0, 1) if total else 0.0,
        complaints_over_time=complaints_over_time,
        complaints_by_category=complaints_by_category,
        recurring_vs_non_recurring=recurring_vs_non_recurring,
        priority_distribution=priority_distribution,
        intervention_effectiveness=intervention_effectiveness,
        recent_complaints=[_complaint_to_schema(c) for c in complaints[:8]],
        top_priority_clusters=[_cluster_to_summary(cl) for cl in clusters[:6]],
        ai_status={
            **get_ai_status(),
            "similarity_engine": get_similarity_engine_name(),
        },
        early_warning_summary=warning_summary,
        early_warnings=warning_items[:4],
        pending_actions=pending_actions[:5],
        pending_action_summary=pending_summary,
    )

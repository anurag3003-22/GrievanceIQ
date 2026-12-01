import re
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

# --- Shared validation helpers ---

# ASCII / C0 control characters (except tab/newline) and DEL. These are never
# legitimate in civic free-text fields and can be used to smuggle terminal
# escape sequences or pollute logs.
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

ComplaintStatus = Literal[
    "Open",
    "In Review",
    "Clustered",
    "Action Planned",
    "Resolved",
    "Reopened",
]


def _clean_text(value: str) -> str:
    """Trim surrounding whitespace and reject control characters."""
    cleaned = value.strip()
    if _CONTROL_CHARS_RE.search(cleaned):
        raise ValueError("must not contain control characters")
    return cleaned


def _clean_optional_text(value: Optional[str]) -> Optional[str]:
    return None if value is None else _clean_text(value)


# --- AI Structured Output Schemas ---


class ComplaintAIExtraction(BaseModel):
    category: str
    issue_type: str
    severity: str
    short_summary: str
    relevant_infrastructure: str
    relevant_keywords: List[str] = Field(default_factory=list)
    location_context: str = ""
    possible_urgency: str = "Medium"
    analysis_mode: str = "fallback_rule_based"
    model_name: str = "deterministic-fallback"


class ProbableCauseHypothesis(BaseModel):
    hypothesis: str
    likelihood: str  # High, Medium, Low
    explanation: str
    requires_field_verification: bool = True


class EvidenceItem(BaseModel):
    complaint_id: str
    excerpt: str
    supports_hypothesis: str
    # Populated at read time by validating the cited ID against real cluster records.
    verified: bool = False
    # True only when the excerpt text is found in the cited complaint's title/description.
    excerpt_verified: bool = False
    complaint_status: Optional[str] = None
    reported_at: Optional[datetime] = None


class PreventiveActionSuggestion(BaseModel):
    action_title: str
    action_description: str
    suggested_department: str
    priority: str
    estimated_effort: str
    expected_observable_outcome: str
    monitoring_metric: str


class ClusterAIAnalysisPayload(BaseModel):
    cluster_summary: str
    probable_root_causes: List[ProbableCauseHypothesis]
    evidence: List[EvidenceItem]
    confidence: str  # High, Medium, Low
    contributing_factors: List[str]
    recommended_investigations: List[str]
    preventive_actions: List[PreventiveActionSuggestion]
    urgency: str
    analysis_limitations: str
    analysis_mode: str = "fallback_rule_based"
    model_name: str = "deterministic-fallback"


# --- Priority Scoring Schemas ---


class PriorityFactor(BaseModel):
    name: str
    weight: float
    raw_value: str
    score_contribution: float
    explanation: str


class PriorityScoreBreakdown(BaseModel):
    priority_score: float
    priority_level: str
    factors: List[PriorityFactor]
    disclaimer: str = (
        "Transparent heuristic priority score calculated from recurrence, severity, duration, and impact; "
        "not an official municipal or government assessment."
    )


# --- Complaint Schemas ---


class ComplaintCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=10, max_length=5000)
    category: str = Field(..., min_length=2, max_length=100)
    ward: str = Field(..., min_length=2, max_length=120)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    severity: str = Field(..., pattern="^(Critical|High|Medium|Low)$")
    submitted_at: Optional[datetime] = None

    @field_validator("title", "description", "category", "ward")
    @classmethod
    def _validate_required_text(cls, value: str) -> str:
        return _clean_text(value)


class ComplaintUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=255)
    description: Optional[str] = Field(None, min_length=10, max_length=5000)
    category: Optional[str] = Field(None, min_length=2, max_length=100)
    ward: Optional[str] = Field(None, min_length=2, max_length=120)
    latitude: Optional[float] = Field(None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(None, ge=-180.0, le=180.0)
    severity: Optional[str] = Field(None, pattern="^(Critical|High|Medium|Low)$")
    status: Optional[ComplaintStatus] = None
    cluster_id: Optional[str] = Field(None, min_length=1, max_length=32, pattern=_SAFE_ID_RE.pattern)

    @field_validator("title", "description", "category", "ward", "cluster_id")
    @classmethod
    def _validate_optional_text(cls, value: Optional[str]) -> Optional[str]:
        return _clean_optional_text(value)


class ComplaintStatusPatch(BaseModel):
    status: ComplaintStatus = Field(..., description="Validated complaint workflow status")


class SimilarComplaintMatch(BaseModel):
    complaint_id: str
    title: str
    ward: str
    category: str
    cluster_id: Optional[str]
    similarity_score: float
    semantic_score: float
    geo_score: float
    category_compatible: bool
    distance_km: float
    reason: str


class ComplaintResponse(BaseModel):
    id: str
    title: str
    description: str
    category: str
    severity: str
    status: str
    ward: str
    latitude: float
    longitude: float
    submitted_at: datetime
    cluster_id: Optional[str] = None
    is_recurring: bool
    ai_metadata: Dict[str, Any] = Field(default_factory=dict)
    is_demo: bool

    model_config = ConfigDict(from_attributes=True)


class ComplaintCreateResponse(BaseModel):
    complaint: ComplaintResponse
    ai_extraction: ComplaintAIExtraction
    similar_matches: List[SimilarComplaintMatch] = Field(default_factory=list)
    assigned_cluster_id: Optional[str] = None
    cluster_assignment_note: str
    duplicate_suspected: bool = False
    duplicate_of: Optional[str] = None
    duplicate_note: str = ""


# --- Cluster & Root Cause Analysis Schemas ---


class RootCauseAnalysisResponse(BaseModel):
    id: int
    cluster_id: str
    summary: str
    probable_causes: List[ProbableCauseHypothesis]
    evidence: List[EvidenceItem]
    confidence: str
    contributing_factors: List[str]
    recommended_investigations: List[str]
    recommendations: List[PreventiveActionSuggestion]
    urgency: str
    analysis_limitations: str
    analysis_mode: str
    model_name: str
    created_at: datetime
    evidence_total: int = 0
    evidence_verified_count: int = 0
    evidence_validation_note: str = ""


class ClusterSummaryResponse(BaseModel):
    id: str
    title: str
    category: str
    ward: str
    latitude: float
    longitude: float
    created_at: datetime
    updated_at: datetime
    priority_score: float
    priority_level: str
    priority_factors: List[PriorityFactor] = Field(default_factory=list)
    status: str
    total_complaints: int
    recurrence_count: int
    first_reported_date: Optional[datetime] = None
    latest_reported_date: Optional[datetime] = None
    has_analysis: bool = False
    is_demo: bool


class ClusterDetailResponse(ClusterSummaryResponse):
    complaints: List[ComplaintResponse] = Field(default_factory=list)
    latest_analysis: Optional[RootCauseAnalysisResponse] = None
    interventions: List["InterventionResponse"] = Field(default_factory=list)
    historical_pattern: List[Dict[str, Any]] = Field(default_factory=list)


# --- Intervention Schemas ---


class InterventionCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=5, max_length=5000)
    department: str = Field(..., min_length=2, max_length=150)
    responsible_officer: str = Field(..., min_length=2, max_length=150)
    priority: str = Field(..., pattern="^(Critical|High|Medium|Low)$")
    due_date: datetime
    status: str = Field(default="Planned", pattern="^(Planned|In progress|Completed|Monitoring)$")
    expected_outcome: str = Field(default="", max_length=2000)
    monitoring_metric: str = Field(default="", max_length=255)

    @field_validator("title", "description", "department", "responsible_officer")
    @classmethod
    def _validate_required_text(cls, value: str) -> str:
        return _clean_text(value)

    @field_validator("expected_outcome", "monitoring_metric")
    @classmethod
    def _validate_optional_free_text(cls, value: str) -> str:
        return _clean_text(value)


class InterventionUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=255)
    description: Optional[str] = Field(None, min_length=5, max_length=5000)
    department: Optional[str] = Field(None, min_length=2, max_length=150)
    responsible_officer: Optional[str] = Field(None, min_length=2, max_length=150)
    priority: Optional[str] = Field(None, pattern="^(Critical|High|Medium|Low)$")
    due_date: Optional[datetime] = None
    status: Optional[str] = Field(None, pattern="^(Planned|In progress|Completed|Monitoring)$")
    expected_outcome: Optional[str] = Field(None, max_length=2000)
    monitoring_metric: Optional[str] = Field(None, max_length=255)

    @field_validator(
        "title",
        "description",
        "department",
        "responsible_officer",
        "expected_outcome",
        "monitoring_metric",
    )
    @classmethod
    def _validate_optional_text(cls, value: Optional[str]) -> Optional[str]:
        return _clean_optional_text(value)


class InterventionResponse(BaseModel):
    id: str
    cluster_id: str
    cluster_title: Optional[str] = None
    title: str
    description: str
    department: str
    responsible_officer: str
    priority: str
    due_date: datetime
    status: str
    expected_outcome: str
    monitoring_metric: str
    created_at: datetime
    completed_at: Optional[datetime] = None
    is_demo: bool

    model_config = ConfigDict(from_attributes=True)


class InterventionEventResponse(BaseModel):
    id: int
    intervention_id: str
    event_type: str
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    note: str
    actor: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InterventionVerificationRequest(BaseModel):
    verified_by: str = Field(..., min_length=2, max_length=150)
    outcome: str = Field(..., pattern="^(Effective|Partially effective|Not effective|Inconclusive)$")
    note: str = Field(default="", max_length=1000)

    @field_validator("verified_by", "note")
    @classmethod
    def _validate_text(cls, value: str) -> str:
        return _clean_text(value)


# --- Monitoring Schemas ---


class MonitoringTimelinePoint(BaseModel):
    date: str
    complaint_count: int
    period_type: str
    notes: str
    is_simulated: bool


class MonitoringClusterSummary(BaseModel):
    cluster_id: str
    cluster_title: str
    category: str
    ward: str
    intervention_id: Optional[str] = None
    intervention_title: Optional[str] = None
    intervention_status: Optional[str] = None
    intervention_date: Optional[datetime] = None
    complaints_before: int
    complaints_after: int
    estimated_change_pct: float
    recurrence_trend: str  # Decreasing, Stable, Increasing, Insufficient Data
    monitoring_period: str
    contains_simulated_data: bool
    evidence_note: str
    timeline: List[MonitoringTimelinePoint] = Field(default_factory=list)


# --- Early Warning Schemas ---


class EarlyWarningReason(BaseModel):
    label: str
    detail: str
    points: float


class EarlyWarningItem(BaseModel):
    cluster_id: str
    cluster_title: str
    category: str
    ward: str
    priority_level: str
    risk_score: float
    risk_level: str
    risk_status: str
    headline: str
    reasons: List[EarlyWarningReason] = Field(default_factory=list)
    recommended_action: str
    recommended_department: str
    evidence_complaint_ids: List[str] = Field(default_factory=list)
    metrics: Dict[str, Any] = Field(default_factory=dict)
    post_intervention_recurrence: bool = False
    intervention_id: Optional[str] = None
    intervention_title: Optional[str] = None
    intervention_status: Optional[str] = None
    is_demo: bool = False


class EarlyWarningSummary(BaseModel):
    total: int = 0
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0


class EarlyWarningListResponse(BaseModel):
    generated_at: datetime
    summary: EarlyWarningSummary
    warnings: List[EarlyWarningItem] = Field(default_factory=list)


# --- Dashboard & Health Schemas ---


class PendingActionItem(BaseModel):
    id: str
    cluster_id: str
    cluster_title: Optional[str] = None
    title: str
    department: str
    responsible_officer: str
    due_date: datetime
    status: str
    days_until_due: int
    overdue: bool


class DashboardStatsResponse(BaseModel):
    total_grievances: int
    recurring_complaints: int
    recurring_percentage: float
    active_clusters: int
    high_priority_issues: int
    resolved_complaints: int
    resolution_rate: float
    reopened_complaints: int
    recurrence_rate: float
    complaints_over_time: List[Dict[str, Any]]
    complaints_by_category: List[Dict[str, Any]]
    recurring_vs_non_recurring: List[Dict[str, Any]]
    priority_distribution: List[Dict[str, Any]]
    intervention_effectiveness: List[Dict[str, Any]]
    recent_complaints: List[ComplaintResponse]
    top_priority_clusters: List[ClusterSummaryResponse]
    ai_status: Dict[str, Any]
    early_warning_summary: EarlyWarningSummary = Field(default_factory=EarlyWarningSummary)
    early_warnings: List[EarlyWarningItem] = Field(default_factory=list)
    pending_actions: List[PendingActionItem] = Field(default_factory=list)
    pending_action_summary: Dict[str, Any] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    ai_enabled: bool
    ai_model: str
    similarity_engine: str
    database_connected: bool
    total_complaints: int
    total_clusters: int

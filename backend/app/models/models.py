from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.database.db import Base


def utcnow():
    return datetime.now(timezone.utc)


class IssueCluster(Base):
    __tablename__ = "issue_clusters"

    id = Column(String(32), primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    category = Column(String(100), nullable=False, index=True)
    ward = Column(String(120), nullable=False, index=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    priority_score = Column(Float, default=50.0, nullable=False)
    priority_level = Column(String(32), default="Medium", nullable=False)
    priority_factors_json = Column(Text, default="{}", nullable=False)
    status = Column(String(64), default="Active", nullable=False)
    is_demo = Column(Boolean, default=False, nullable=False)

    complaints = relationship("Complaint", back_populates="cluster", cascade="all, delete-orphan")
    analyses = relationship("RootCauseAnalysis", back_populates="cluster", cascade="all, delete-orphan")
    interventions = relationship("Intervention", back_populates="cluster", cascade="all, delete-orphan")
    monitoring_records = relationship("MonitoringRecord", back_populates="cluster", cascade="all, delete-orphan")


class Complaint(Base):
    __tablename__ = "complaints"

    id = Column(String(32), primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String(100), nullable=False, index=True)
    severity = Column(String(32), nullable=False, index=True)
    status = Column(String(64), default="Open", nullable=False, index=True)
    ward = Column(String(120), nullable=False, index=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    submitted_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    cluster_id = Column(String(32), ForeignKey("issue_clusters.id", ondelete="SET NULL"), nullable=True, index=True)
    is_recurring = Column(Boolean, default=False, nullable=False)
    ai_metadata_json = Column(Text, default="{}", nullable=False)
    is_demo = Column(Boolean, default=False, nullable=False)

    cluster = relationship("IssueCluster", back_populates="complaints")


class RootCauseAnalysis(Base):
    __tablename__ = "root_cause_analyses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    cluster_id = Column(String(32), ForeignKey("issue_clusters.id", ondelete="CASCADE"), nullable=False, index=True)
    summary = Column(Text, nullable=False)
    probable_causes = Column(Text, nullable=False)  # JSON
    evidence = Column(Text, nullable=False)  # JSON
    confidence = Column(String(32), nullable=False)
    contributing_factors = Column(Text, nullable=False)  # JSON
    recommended_investigations = Column(Text, default="[]", nullable=False)  # JSON
    recommendations = Column(Text, nullable=False)  # JSON
    urgency = Column(String(64), default="Medium", nullable=False)
    analysis_limitations = Column(Text, default="", nullable=False)
    analysis_mode = Column(String(64), default="fallback_rule_based", nullable=False)
    model_name = Column(String(128), default="deterministic-fallback", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    cluster = relationship("IssueCluster", back_populates="analyses")


class Intervention(Base):
    __tablename__ = "interventions"

    id = Column(String(32), primary_key=True, index=True)
    cluster_id = Column(String(32), ForeignKey("issue_clusters.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    department = Column(String(150), nullable=False)
    responsible_officer = Column(String(150), nullable=False)
    priority = Column(String(32), nullable=False)
    due_date = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(64), default="Planned", nullable=False)
    expected_outcome = Column(Text, default="", nullable=False)
    monitoring_metric = Column(String(255), default="", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    is_demo = Column(Boolean, default=False, nullable=False)

    cluster = relationship("IssueCluster", back_populates="interventions")
    monitoring_records = relationship("MonitoringRecord", back_populates="intervention")
    events = relationship(
        "InterventionEvent",
        back_populates="intervention",
        cascade="all, delete-orphan",
        order_by="InterventionEvent.created_at",
    )


class InterventionEvent(Base):
    """Append-only audit trail for a preventive action (assignment, status, verification)."""

    __tablename__ = "intervention_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    intervention_id = Column(String(32), ForeignKey("interventions.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String(64), nullable=False)
    from_status = Column(String(64), nullable=True)
    to_status = Column(String(64), nullable=True)
    note = Column(Text, default="", nullable=False)
    actor = Column(String(150), default="System", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    intervention = relationship("Intervention", back_populates="events")


class MonitoringRecord(Base):
    __tablename__ = "monitoring_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    cluster_id = Column(String(32), ForeignKey("issue_clusters.id", ondelete="CASCADE"), nullable=False, index=True)
    intervention_id = Column(String(32), ForeignKey("interventions.id", ondelete="SET NULL"), nullable=True)
    monitoring_date = Column(DateTime(timezone=True), nullable=False)
    complaint_count = Column(Integer, nullable=False)
    period_type = Column(String(64), default="before_intervention", nullable=False)
    notes = Column(Text, default="", nullable=False)
    is_simulated = Column(Boolean, default=True, nullable=False)

    cluster = relationship("IssueCluster", back_populates="monitoring_records")
    intervention = relationship("Intervention", back_populates="monitoring_records")

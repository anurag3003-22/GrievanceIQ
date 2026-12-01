import json
import logging
import re
import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from groq import Groq

from app.config import settings
from app.schemas.schemas import (
    ClusterAIAnalysisPayload,
    ComplaintAIExtraction,
    EvidenceItem,
    PreventiveActionSuggestion,
    ProbableCauseHypothesis,
)

logger = logging.getLogger(__name__)

# Groq retires model IDs over time (e.g. llama-3.3-70b-versatile was removed).
# Cache the model catalogue so every request does not pay an extra round-trip.
_MODEL_CACHE_TTL_SECONDS = 300.0
_MODEL_CACHE: Dict[str, Any] = {"checked_at": 0.0, "models": None, "error": None}
_AI_STATUS_TTL_SECONDS = 60.0
_AI_STATUS: Dict[str, Any] = {"checked_at": 0.0, "value": None}
_CACHE_LOCK = threading.Lock()
_LAST_USED_MODEL: Optional[str] = None


CATEGORY_INFRA_MAP = {
    "Roads": ("Roadway & Pavement", "Public Works Department (PWD)", "pothole, asphalt, carriageway, resurfacing"),
    "Water Supply": (
        "Potable Water Distribution Pipeline",
        "Water Supply & Jal Board",
        "pipeline, pressure, valve, contamination",
    ),
    "Drainage": (
        "Stormwater & Sewer Drainage Network",
        "Stormwater & Drainage Engineering",
        "culvert, silt, waterlogging, backflow",
    ),
    "Sanitation": (
        "Solid Waste Collection & Transfer",
        "Solid Waste Management (SWM)",
        "garbage, bin, collection, leachate",
    ),
    "Streetlights": (
        "Public Street Lighting Grid",
        "Electrical & Streetlight Division",
        "LED, pole, feeder, timer, dark",
    ),
    "Public Infrastructure": (
        "Civic Public Assets & Amenities",
        "Municipal Engineering Cell",
        "footpath, park, boundary, signage",
    ),
}


def _extract_json_block(text: str) -> Dict[str, Any]:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise


def _available_model_ids(client: Groq) -> Optional[Set[str]]:
    """Return the set of model IDs this key can use, or None if the probe fails."""
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _MODEL_CACHE["models"]
        if cached is not None and now - _MODEL_CACHE["checked_at"] < _MODEL_CACHE_TTL_SECONDS:
            return cached
    try:
        model_ids = {m.id for m in client.models.list().data}
        with _CACHE_LOCK:
            _MODEL_CACHE.update(checked_at=now, models=model_ids, error=None)
        return model_ids
    except Exception as exc:  # network/permission failure: keep trying configured models
        logger.warning("Could not list Groq models: %s", exc)
        with _CACHE_LOCK:
            _MODEL_CACHE.update(checked_at=now, models=None, error=exc)
        return None


def _ordered_model_candidates(client: Groq) -> List[str]:
    candidates = settings.groq_model_candidates
    available = _available_model_ids(client)
    if not available:
        return candidates
    ordered = [model for model in candidates if model in available]
    # If enumeration works but none are listed, still attempt the configured
    # models (some keys can use a model without it appearing in the catalogue).
    return ordered or candidates


def _chat_json(prompt: str, temperature: float) -> Tuple[Dict[str, Any], str]:
    """Call Groq with JSON mode, falling back across configured model IDs."""
    global _LAST_USED_MODEL
    client = Groq(
        api_key=settings.groq_api_key,
        timeout=settings.groq_timeout_seconds,
        max_retries=1,
    )
    candidates = _ordered_model_candidates(client)
    last_error: Optional[Exception] = None
    for model in candidates:
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature,
                response_format={"type": "json_object"},
            )
            raw = resp.choices[0].message.content or "{}"
            data = _extract_json_block(raw)
            _LAST_USED_MODEL = model
            return data, model
        except Exception as exc:
            last_error = exc
            logger.warning("Groq model %s failed: %s", model, exc)
    raise RuntimeError(f"All Groq model attempts failed. Last error: {last_error}")


def get_ai_status(force: bool = False) -> Dict[str, Any]:
    """Truthful AI status for the UI badge: verifies the key and model availability."""
    if not settings.ai_enabled:
        return {
            "ai_enabled": False,
            "model": "deterministic-fallback",
            "message": ("Demo/Fallback Mode: Set GROQ_API_KEY in .env to enable live Groq LLM analysis."),
        }

    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _AI_STATUS["value"]
        if not force and cached and now - _AI_STATUS["checked_at"] < _AI_STATUS_TTL_SECONDS:
            return cached

    client = Groq(api_key=settings.groq_api_key, timeout=8.0, max_retries=0)
    available = _available_model_ids(client)
    if available:
        chosen = next((m for m in settings.groq_model_candidates if m in available), None)
        if chosen:
            status = {
                "ai_enabled": True,
                "model": chosen,
                "message": f"Live Groq AI connected ({chosen})",
            }
        else:
            status = {
                "ai_enabled": False,
                "model": "deterministic-fallback",
                "message": (
                    "Groq key is present, but none of the configured models are available. "
                    f"Configured: {', '.join(settings.groq_model_candidates)}. Using deterministic fallback."
                ),
            }
    else:
        status = {
            "ai_enabled": False,
            "model": "deterministic-fallback",
            "message": (
                "Groq key is present, but model availability could not be verified. "
                "Requests fall back safely to deterministic analysis if the API call fails."
            ),
        }

    with _CACHE_LOCK:
        _AI_STATUS.update(checked_at=now, value=status)
    return status


def analyze_complaint_text(
    title: str,
    description: str,
    category: str,
    ward: str,
    severity: str,
) -> ComplaintAIExtraction:
    """
    Extract structured complaint intelligence via Groq API.
    Falls back transparently to deterministic extraction if GROQ_API_KEY is missing or fails.
    """
    if settings.ai_enabled:
        try:
            prompt = (
                "You are a municipal civic-intelligence analyst. Extract structured JSON from this citizen grievance.\n"
                f"Title: {title}\n"
                f"Description: {description}\n"
                f"Reported Category: {category}\n"
                f"Ward: {ward}\n"
                f"Reported Severity: {severity}\n\n"
                "Return ONLY valid JSON with keys:\n"
                "category (string), issue_type (string), severity (Critical|High|Medium|Low), "
                "short_summary (string, max 25 words), relevant_infrastructure (string), "
                "relevant_keywords (array of 3-6 strings), location_context (string), "
                "possible_urgency (Critical|High|Medium|Low)."
            )
            data, used_model = _chat_json(prompt, temperature=0.2)
            data["analysis_mode"] = "groq_ai"
            data["model_name"] = used_model
            return ComplaintAIExtraction(**data)
        except Exception as exc:
            logger.warning("Complaint AI extraction failed; using deterministic fallback: %s", exc)

    # Deterministic fallback (clearly labeled)
    infra, _, default_kw = CATEGORY_INFRA_MAP.get(
        category, ("Municipal Infrastructure", "Municipal Corporation", "civic, maintenance, ward")
    )
    words = [w.strip(".,!?()").lower() for w in f"{title} {description}".split() if len(w) > 4]
    keywords = list(dict.fromkeys(words[:5])) or [k.strip() for k in default_kw.split(",")]
    return ComplaintAIExtraction(
        category=category,
        issue_type=f"Recurring {category} Defect",
        severity=severity,
        short_summary=(description[:115] + "...") if len(description) > 118 else description,
        relevant_infrastructure=infra,
        relevant_keywords=keywords[:6],
        location_context=f"{ward} civic zone",
        possible_urgency=severity,
        analysis_mode="fallback_rule_based",
        model_name="deterministic-fallback (GROQ_API_KEY not configured or unavailable)",
    )


def analyze_issue_cluster(
    cluster_id: str,
    cluster_title: str,
    category: str,
    ward: str,
    complaints: List,
    force_fallback: bool = False,
) -> ClusterAIAnalysisPayload:
    """
    Generate root-cause hypotheses, evidence grounded strictly in cluster complaints,
    contributing factors, and preventive action plans using Groq API with transparent fallback.

    `force_fallback` keeps demo seeding fast and offline even when a Groq key is
    configured; live analysis is still available from the "Run AI Analysis" button.
    """
    if not complaints:
        return ClusterAIAnalysisPayload(
            cluster_summary="Insufficient complaint records in this cluster to perform root-cause analysis.",
            probable_root_causes=[
                ProbableCauseHypothesis(
                    hypothesis="Insufficient data to determine probable root cause.",
                    likelihood="Low",
                    explanation="No linked complaints are available in this cluster yet.",
                    requires_field_verification=True,
                )
            ],
            evidence=[],
            confidence="Low",
            contributing_factors=["No complaint descriptions available"],
            recommended_investigations=["Verify whether complaints were misassigned or archived."],
            preventive_actions=[],
            urgency="Low",
            analysis_limitations="Insufficient evidence: 0 complaints in cluster.",
            analysis_mode="fallback_rule_based",
            model_name="deterministic-fallback",
        )

    complaint_lines = []
    for c in complaints[:25]:
        dt_str = c.submitted_at.strftime("%Y-%m-%d") if c.submitted_at else "unknown-date"
        complaint_lines.append(
            f"- [{c.id}] ({dt_str}, Severity: {c.severity}, Status: {c.status}, Ward: {c.ward}): "
            f"{c.title} — {c.description}"
        )
    complaints_block = "\n".join(complaint_lines)

    if settings.ai_enabled and not force_fallback:
        try:
            prompt = (
                "You are a senior municipal root-cause intelligence analyst. Analyze the following recurring civic "
                "complaint cluster. IMPORTANT RULES:\n"
                "1. Present root causes strictly as HYPOTHESES requiring physical field verification, never as verified facts.\n"
                "2. Cite ONLY complaint IDs and facts actually present in the complaint list below. Never fabricate evidence.\n"
                "3. Do NOT invent precise financial costs or guaranteed outcomes.\n\n"
                f"Cluster ID: {cluster_id}\n"
                f"Cluster Title: {cluster_title}\n"
                f"Category: {category}\n"
                f"Ward: {ward}\n"
                f"Total Complaints: {len(complaints)}\n\n"
                f"Complaints:\n{complaints_block}\n\n"
                "Return ONLY valid JSON matching this schema:\n"
                "{\n"
                '  "cluster_summary": "concise 2-3 sentence executive summary",\n'
                '  "probable_root_causes": [{"hypothesis": "...", "likelihood": "High|Medium|Low", "explanation": "...", "requires_field_verification": true}],\n'
                '  "evidence": [{"complaint_id": "GRV-...", "excerpt": "direct fact from complaint", "supports_hypothesis": "..."}],\n'
                '  "confidence": "High|Medium|Low",\n'
                '  "contributing_factors": ["..."],\n'
                '  "recommended_investigations": ["..."],\n'
                '  "preventive_actions": [{"action_title": "...", "action_description": "...", "suggested_department": "...", "priority": "Critical|High|Medium|Low", "estimated_effort": "Short-term (1-2 weeks)|Medium-term (1-2 months)|Long-term (3+ months)", "expected_observable_outcome": "...", "monitoring_metric": "..."}],\n'
                '  "urgency": "Critical|High|Medium|Low",\n'
                '  "analysis_limitations": "explicit note on uncertainty and need for physical inspection"\n'
                "}"
            )
            data, used_model = _chat_json(prompt, temperature=0.25)
            data["analysis_mode"] = "groq_ai"
            data["model_name"] = used_model
            return ClusterAIAnalysisPayload(**data)
        except Exception as exc:
            logger.warning("Cluster AI analysis failed; using deterministic fallback: %s", exc)

    # Honest, evidence-grounded deterministic fallback when Groq API key is missing/unavailable
    infra, dept, _ = CATEGORY_INFRA_MAP.get(
        category, ("Municipal Infrastructure", "Municipal Engineering Department", "")
    )
    reopened = sum(1 for c in complaints if c.status == "Reopened")
    high_crit = sum(1 for c in complaints if c.severity in ("Critical", "High"))
    confidence = "Medium" if len(complaints) >= 5 else "Low"

    evidence_items = []
    for c in complaints[:5]:
        excerpt = (c.description[:140] + "...") if len(c.description) > 143 else c.description
        evidence_items.append(
            EvidenceItem(
                complaint_id=c.id,
                excerpt=excerpt,
                supports_hypothesis=f"Hypothesis 1: Localized failure in {infra.lower()} within {ward}",
            )
        )

    hypotheses = _build_fallback_hypotheses(category, ward, len(complaints), reopened)
    actions = _build_fallback_actions(category, ward, dept, high_crit)

    return ClusterAIAnalysisPayload(
        cluster_summary=(
            f"Cluster {cluster_id} aggregates {len(complaints)} grievances in {ward} under {category} "
            f"({high_crit} High/Critical severity, {reopened} reopened). Pattern indicates a localized "
            f"recurring failure in {infra.lower()} rather than isolated incidents."
        ),
        probable_root_causes=hypotheses,
        evidence=evidence_items,
        confidence=confidence,
        contributing_factors=[
            f"Spatial concentration of {len(complaints)} reports in {ward}",
            f"{reopened} previously closed ticket(s) were reopened, suggesting symptomatic rather than root-cause fixes"
            if reopened > 0
            else "Repeated citizen reports across multiple dates indicating persistent asset degradation",
            "Potential deferred preventive maintenance cycle",
        ],
        recommended_investigations=[
            f"Conduct on-site engineering inspection of {infra.lower()} in {ward}.",
            "Review last 6 months of work orders and contractor repair logs for this ward.",
            "Cross-check utility excavation or monsoon/load stress records in the affected corridor.",
        ],
        preventive_actions=actions,
        urgency="Critical" if high_crit >= 4 or reopened >= 2 else "High",
        analysis_limitations=(
            "Generated using deterministic rule-based fallback because GROQ_API_KEY is not configured or unreachable. "
            "Root causes are preliminary hypotheses based solely on complaint text and metadata; physical field "
            "verification by municipal engineers is required before capital expenditure."
        ),
        analysis_mode="fallback_rule_based",
        model_name="deterministic-fallback",
    )


def _build_fallback_hypotheses(category: str, ward: str, count: int, reopened: int) -> List[ProbableCauseHypothesis]:
    templates = {
        "Roads": [
            (
                f"Sub-base failure or inadequate drainage beneath carriageway in {ward}",
                "High",
                f"Multiple ({count}) surface damage reports in the same corridor suggest water seepage or weak sub-base rather than isolated surface wear.",
            ),
            (
                "Temporary cold-mix patching degrading under heavy vehicle load",
                "Medium",
                f"{reopened} reopened report(s) point toward short-lived patch repairs failing under traffic.",
            ),
        ],
        "Water Supply": [
            (
                f"Aging distribution joints or pressure-surge leaks in {ward} feeder line",
                "High",
                f"Recurring ({count}) complaints of low pressure or contamination indicate a localized main/valve defect.",
            ),
            (
                "Cross-contamination risk near parallel drainage lines during low-pressure hours",
                "Medium",
                "Intermittent supply cycles can draw surrounding groundwater into damaged pipe joints.",
            ),
        ],
        "Drainage": [
            (
                f"Silt accumulation or bottlenecked culvert capacity in {ward}",
                "High",
                f"Repeated ({count}) waterlogging/overflow reports suggest downstream flow obstruction.",
            ),
            (
                "Solid waste dumping into open stormwater grates",
                "Medium",
                "Surface litter and construction debris frequently block inlet chambers.",
            ),
        ],
        "Sanitation": [
            (
                f"Collection route frequency mismatch or bin capacity deficit in {ward}",
                "High",
                f"Recurring ({count}) overflow reports indicate waste generation exceeds current pickup schedule.",
            ),
            (
                "Irregular secondary transfer vehicle turnaround",
                "Medium",
                "Delays at transfer stations cause local collection points to spill over.",
            ),
        ],
        "Streetlights": [
            (
                f"Faulty feeder pillar / timer relay or underground cable fault in {ward}",
                "High",
                f"Multiple ({count}) outage reports along nearby stretches suggest a shared circuit or feeder fault.",
            ),
            (
                "Substandard luminaire driver failures after voltage fluctuations",
                "Medium",
                "Repeated lamp failures in the same ward often trace to grid surge exposure.",
            ),
        ],
    }
    selected = templates.get(
        category,
        [
            (
                f"Chronic asset maintenance gap in {ward} {category.lower()} infrastructure",
                "High",
                f"{count} recurring complaints point to an underlying structural or operational bottleneck.",
            ),
            (
                "Reactive ticket-by-ticket closure without preventive audit",
                "Medium",
                "Lack of post-repair verification allows defects to resurface.",
            ),
        ],
    )
    return [
        ProbableCauseHypothesis(
            hypothesis=h,
            likelihood=lik,
            explanation=exp,
            requires_field_verification=True,
        )
        for h, lik, exp in selected
    ]


def _build_fallback_actions(category: str, ward: str, dept: str, high_crit: int) -> List[PreventiveActionSuggestion]:
    prio = "Critical" if high_crit >= 4 else "High"
    return [
        PreventiveActionSuggestion(
            action_title=f"Root-Cause Field Audit & Preventive Rehabilitation in {ward}",
            action_description=(
                f"Deploy {dept} inspection team to pinpoint structural/network failure across the {ward} hotspot "
                f"and execute permanent rehabilitation rather than temporary patching."
            ),
            suggested_department=dept,
            priority=prio,
            estimated_effort="Short-term (1-2 weeks)",
            expected_observable_outcome=f"Reduction in repeat {category.lower()} grievances in {ward} over subsequent 30-day cycle.",
            monitoring_metric="Weekly complaint count & reopened ticket ratio in cluster",
        ),
        PreventiveActionSuggestion(
            action_title=f"Scheduled Preventive Maintenance Protocol for {ward}",
            action_description=(
                f"Establish a recurring fortnightly inspection and preventive maintenance checklist for {category.lower()} "
                f"assets in {ward} with mandatory photographic closure verification."
            ),
            suggested_department=dept,
            priority="Medium",
            estimated_effort="Medium-term (1-2 months)",
            expected_observable_outcome="Early defect detection before citizen escalation.",
            monitoring_metric="30-day post-intervention recurrence rate",
        ),
    ]

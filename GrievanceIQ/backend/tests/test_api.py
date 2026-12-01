from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient

import app.api.routes as routes
from app.main import app
from app.schemas.schemas import (
    ClusterAIAnalysisPayload,
    EvidenceItem,
    ProbableCauseHypothesis,
)
from app.services.priority_scoring import calculate_cluster_priority

client = TestClient(app)


def _fake_analysis_payload(evidence):
    return ClusterAIAnalysisPayload(
        cluster_summary="Test summary for evidence validation.",
        probable_root_causes=[
            ProbableCauseHypothesis(
                hypothesis="Test hypothesis",
                likelihood="Medium",
                explanation="Test explanation",
                requires_field_verification=True,
            )
        ],
        evidence=evidence,
        confidence="Medium",
        contributing_factors=["test factor"],
        recommended_investigations=["test investigation"],
        preventive_actions=[],
        urgency="Medium",
        analysis_limitations="AI output is a hypothesis requiring field verification.",
        analysis_mode="groq_ai",
        model_name="test-model",
    )


def test_health_and_seeded_data():
    with TestClient(app) as c:
        resp = c.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["database_connected"] is True
        assert data["total_complaints"] >= 190
        assert data["total_clusters"] >= 10
        # No API key in the test environment: status must be truthful.
        assert data["ai_enabled"] is False
        assert "fallback" in data["ai_model"].lower()


def test_dashboard_stats():
    with TestClient(app) as c:
        resp = c.get("/api/dashboard/stats")
        assert resp.status_code == 200
        stats = resp.json()
        assert stats["total_grievances"] >= 190
        assert stats["active_clusters"] >= 8
        assert len(stats["complaints_by_category"]) >= 5
        assert stats["ai_status"]["ai_enabled"] is False
        assert stats["ai_status"]["model"] == "deterministic-fallback"
        assert len(stats["top_priority_clusters"]) == 6
        assert sum(p["count"] for p in stats["priority_distribution"]) == 12


def test_complaint_filters_and_search():
    with TestClient(app) as c:
        roads = c.get("/api/complaints?category=Roads").json()
        assert roads and all(c["category"] == "Roads" for c in roads)

        critical = c.get("/api/complaints?severity=Critical").json()
        assert critical and all(c["severity"] == "Critical" for c in critical)

        clustered = c.get("/api/complaints?cluster_id=CLU-001").json()
        assert clustered and all(c["cluster_id"] == "CLU-001" for c in clustered)

        search = c.get("/api/complaints?search=Indiranagar").json()
        assert search and all(
            "indiranagar" in (c["ward"] + c["title"] + c["description"] + c["id"]).lower()
            for c in search
        )


def test_create_complaint_and_similarity_matching():
    with TestClient(app) as c:
        payload = {
            "title": "Deep pothole near CMH Road Indiranagar junction",
            "description": "Large crater on 100 Feet Road near Indiranagar metro causing two-wheeler skids.",
            "category": "Roads",
            "ward": "Indiranagar Ward 80",
            "latitude": 12.9785,
            "longitude": 77.6409,
            "severity": "High",
        }
        resp = c.post("/api/complaints", json=payload)
        assert resp.status_code == 201
        body = resp.json()
        assert body["complaint"]["id"].startswith("GRV-")
        assert body["assigned_cluster_id"] == "CLU-001"
        assert len(body["similar_matches"]) >= 1
        assert body["ai_extraction"]["analysis_mode"] == "fallback_rule_based"
        assert body["complaint"]["is_recurring"] is True

        # Invalid payloads are rejected.
        invalid = dict(payload, severity="Catastrophic")
        assert c.post("/api/complaints", json=invalid).status_code == 422
        assert c.get("/api/complaints/GRV-9999").status_code == 404


def test_standalone_complaint_is_not_auto_clustered():
    with TestClient(app) as c:
        resp = c.post(
            "/api/complaints",
            json={
                "title": "Broken park bench slat",
                "description": "Two wooden slats on the neighbourhood park bench need replacement.",
                "category": "Public Infrastructure",
                "ward": "Yelahanka Ward 4",
                "latitude": 13.1007,
                "longitude": 77.5963,
                "severity": "Low",
            },
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["assigned_cluster_id"] is None
        assert body["complaint"]["is_recurring"] is bool(body["similar_matches"])


def test_cluster_analysis_and_intervention_flow():
    with TestClient(app) as c:
        resp = c.post("/api/clusters/CLU-001/analyze")
        assert resp.status_code == 200
        analysis = resp.json()
        assert analysis["cluster_id"] == "CLU-001"
        assert len(analysis["probable_causes"]) >= 1
        assert len(analysis["evidence"]) >= 1
        assert analysis["analysis_mode"] == "fallback_rule_based"
        assert "verification" in analysis["analysis_limitations"].lower()

        int_resp = c.post(
            "/api/clusters/CLU-001/interventions",
            json={
                "title": "Test Preventive Resurfacing",
                "description": "Mill and relay 200m asphalt sub-base.",
                "department": "Public Works Department (PWD)",
                "responsible_officer": "Test Engineer",
                "priority": "High",
                "due_date": "2026-12-15T00:00:00Z",
                "status": "Planned",
            },
        )
        assert int_resp.status_code == 201
        assert int_resp.json()["cluster_id"] == "CLU-001"

        # Creating a planned intervention moves the cluster into planning.
        cluster = c.get("/api/clusters/CLU-001").json()
        assert cluster["status"] == "Intervention Planned"

        mon_resp = c.get("/api/monitoring")
        assert mon_resp.status_code == 200
        assert len(mon_resp.json()) >= 1


def test_monitoring_records_are_scoped_per_intervention():
    with TestClient(app) as c:
        before = c.get("/api/clusters/CLU-001").json()
        baseline = before["total_complaints"]

        created = c.post(
            "/api/clusters/CLU-001/interventions",
            json={
                "title": "Scoped Baseline Test",
                "description": "Verifies monitoring records are not aggregated across interventions.",
                "department": "Public Works Department (PWD)",
                "responsible_officer": "Scoped Engineer",
                "priority": "Medium",
                "due_date": "2026-12-20T00:00:00Z",
                "status": "Planned",
            },
        ).json()
        new_id = created["id"]

        monitoring = c.get("/api/monitoring").json()
        seeded = next(m for m in monitoring if m["intervention_id"] == "INT-001")
        # Seeded INT-001 has 4 before weeks (4+5+6+4=19) and 3 after weeks (3+3+2=8).
        assert seeded["complaints_before"] == 19
        assert seeded["complaints_after"] == 8

        scoped = next(m for m in monitoring if m["intervention_id"] == new_id)
        assert scoped["complaints_before"] == baseline
        assert scoped["complaints_after"] == 0
        assert scoped["recurrence_trend"] == "Insufficient Data"
        assert scoped["contains_simulated_data"] is False
        assert len(scoped["timeline"]) == 1

        # Completing an intervention advances the cluster lifecycle.
        updated = c.put(f"/api/interventions/{new_id}", json={"status": "Completed"}).json()
        assert updated["completed_at"] is not None
        assert c.get("/api/clusters/CLU-001").json()["status"] == "Monitoring"

        # Reopening the intervention clears completion state.
        updated = c.put(f"/api/interventions/{new_id}", json={"status": "In progress"}).json()
        assert updated["completed_at"] is None
        assert c.get("/api/clusters/CLU-001").json()["status"] == "Intervention Planned"


def test_new_recurring_pattern_creates_cluster():
    with TestClient(app) as c:
        before_ids = {cl["id"] for cl in c.get("/api/clusters").json()}

        base = {
            "title": "Railway gate signal failure near Yelahanka station",
            "description": "The level-crossing boom gate and warning signal fail repeatedly during evening peak, leaving pedestrians to cross active tracks.",
            "category": "Public Infrastructure",
            "ward": "Yelahanka Ward 4",
            "latitude": 13.1007,
            "longitude": 77.5963,
            "severity": "High",
        }
        responses = [
            c.post("/api/complaints", json=dict(base, title=f"{base['title']} ({i + 1})")).json()
            for i in range(3)
        ]

        # A single duplicate does not create a cluster; three reports do.
        assert responses[0]["assigned_cluster_id"] is None
        assert responses[1]["assigned_cluster_id"] is None
        new_id = responses[2]["assigned_cluster_id"]
        assert new_id and new_id.startswith("CLU-")
        assert new_id not in before_ids

        detail = c.get(f"/api/clusters/{new_id}").json()
        assert detail["is_demo"] is False
        assert detail["total_complaints"] == 3
        assert {c["id"] for c in detail["complaints"]} >= {
            r["complaint"]["id"] for r in responses
        }
        assert detail["priority_score"] > 0
        assert len(c.get("/api/clusters").json()) == len(before_ids) + 1


def test_early_warnings_are_explained_and_grounded():
    with TestClient(app) as c:
        resp = c.get("/api/early-warnings")
        assert resp.status_code == 200
        body = resp.json()
        warnings = body["warnings"]
        assert len(warnings) >= 10
        assert [w["risk_score"] for w in warnings] == sorted(
            [w["risk_score"] for w in warnings], reverse=True
        )
        summary = body["summary"]
        assert summary["total"] == len(warnings)
        assert summary["critical"] + summary["high"] + summary["medium"] + summary["low"] == len(
            warnings
        )

        top = warnings[0]
        assert 0 <= top["risk_score"] <= 100
        assert top["reasons"], "Every warning must explain why it was flagged"
        assert all(reason["detail"] for reason in top["reasons"])
        assert top["recommended_action"]
        assert 1 <= len(top["evidence_complaint_ids"]) <= 5

        # Evidence IDs must be real complaints belonging to that cluster.
        cluster_complaints = c.get(f"/api/complaints?cluster_id={top['cluster_id']}").json()
        valid_ids = {comp["id"] for comp in cluster_complaints}
        assert set(top["evidence_complaint_ids"]) <= valid_ids

        # Dashboard embeds the same deterministic alerts and pending actions.
        stats = c.get("/api/dashboard/stats").json()
        assert stats["early_warning_summary"]["total"] >= 10
        assert len(stats["early_warnings"]) <= 4
        assert "total_pending" in stats["pending_action_summary"]


def test_evidence_is_validated_against_real_complaints():
    with TestClient(app) as c:
        analysis = c.post("/api/clusters/CLU-001/analyze").json()
        assert analysis["evidence_total"] >= 1
        assert analysis["evidence_verified_count"] == analysis["evidence_total"]
        assert "verified" in analysis["evidence_validation_note"].lower()

        cluster = c.get("/api/clusters/CLU-001").json()
        valid_ids = {comp["id"] for comp in cluster["complaints"]}
        for item in analysis["evidence"]:
            assert item["complaint_id"] in valid_ids
            assert item["verified"] is True
            assert item["complaint_status"]


def test_intervention_audit_trail_and_verification():
    with TestClient(app) as c:
        created = c.post(
            "/api/clusters/CLU-002/interventions",
            json={
                "title": "Audit Trail Test Action",
                "description": "Verify the append-only action history.",
                "department": "Stormwater & Drainage Engineering",
                "responsible_officer": "Audit Engineer",
                "priority": "High",
                "due_date": "2026-12-20T00:00:00Z",
            },
        ).json()
        iid = created["id"]

        history = c.get(f"/api/interventions/{iid}/history").json()
        assert len(history) == 1
        assert history[0]["event_type"] == "created"
        assert history[0]["to_status"] == "Planned"

        c.put(f"/api/interventions/{iid}", json={"status": "Completed"})
        history = c.get(f"/api/interventions/{iid}/history").json()
        assert [h["event_type"] for h in history] == ["created", "status_changed"]
        assert history[-1]["from_status"] == "Planned"
        assert history[-1]["to_status"] == "Completed"

        verify = c.post(
            f"/api/interventions/{iid}/verify",
            json={
                "verified_by": "Field Auditor",
                "outcome": "Partially effective",
                "note": "Two repeat reports after completion.",
            },
        )
        assert verify.status_code == 201
        events = verify.json()
        assert events[-1]["event_type"] == "verification"
        assert events[-1]["actor"] == "Field Auditor"
        assert "Partially effective" in events[-1]["note"]

        bad = c.post(
            f"/api/interventions/{iid}/verify",
            json={"verified_by": "Field Auditor", "outcome": "Definitely fixed"},
        )
        assert bad.status_code == 422
        assert c.get("/api/interventions/INT-999/history").status_code == 404


def test_duplicate_submission_is_flagged_not_silently_dropped():
    with TestClient(app) as c:
        payload = {
            "title": "Deep pothole near CMH Road junction causing two-wheeler skids",
            "description": "Large crater near the bus stop; gravel fill washed out again within 48 hours.",
            "category": "Roads",
            "ward": "Indiranagar Ward 80",
            "latitude": 12.9785,
            "longitude": 77.6409,
            "severity": "High",
        }
        c.post("/api/complaints", json=payload)
        second = c.post("/api/complaints", json=payload).json()
        assert second["complaint"]["id"].startswith("GRV-")
        assert second["duplicate_suspected"] is True
        assert second["duplicate_of"]
        assert "recorded" in second["duplicate_note"].lower()


def test_invalid_ai_evidence_is_filtered_and_disclosed(monkeypatch):
    with TestClient(app) as c:
        cluster = c.get("/api/clusters/CLU-002").json()
        comps = cluster["complaints"][:2]
        valid_excerpt = comps[0]["description"][:90]
        fabricated_claim = "AI asserts sewage is mixing with drinking water at this exact location."

        payload = _fake_analysis_payload(
            [
                EvidenceItem(
                    complaint_id=comps[0]["id"],
                    excerpt=valid_excerpt,
                    supports_hypothesis="Hypothesis 1",
                ),
                EvidenceItem(
                    complaint_id="GRV-99999",
                    excerpt="Fabricated evidence text.",
                    supports_hypothesis="Hypothesis 1",
                ),
                EvidenceItem(
                    complaint_id=comps[1]["id"],
                    excerpt=fabricated_claim,
                    supports_hypothesis="Hypothesis 2",
                ),
                EvidenceItem(
                    complaint_id=comps[0]["id"],
                    excerpt=valid_excerpt,
                    supports_hypothesis="Duplicate citation",
                ),
            ]
        )
        monkeypatch.setattr(routes, "analyze_issue_cluster", lambda **kwargs: payload)

        resp = c.post("/api/clusters/CLU-002/analyze")
        assert resp.status_code == 200
        analysis = resp.json()

        ids = [item["complaint_id"] for item in analysis["evidence"]]
        assert "GRV-99999" not in ids
        assert len(ids) == len(set(ids)) == 2
        assert set(ids) == {comps[0]["id"], comps[1]["id"]}
        assert analysis["evidence_verified_count"] == analysis["evidence_total"] == 2
        assert all(item["verified"] and item["excerpt_verified"] for item in analysis["evidence"])

        # The unsupported paraphrase must not survive as evidence text.
        joined = " ".join(item["excerpt"] for item in analysis["evidence"])
        assert fabricated_claim not in joined
        assert comps[1]["description"][:40] in analysis["evidence"][1]["excerpt"]

        limitations = analysis["analysis_limitations"].lower()
        assert "grv-99999" in limitations
        assert "removed" in limitations
        assert "verbatim" in limitations


def test_valid_ai_evidence_is_preserved(monkeypatch):
    with TestClient(app) as c:
        cluster = c.get("/api/clusters/CLU-005").json()
        comp = cluster["complaints"][0]
        excerpt = comp["description"][:120]

        payload = _fake_analysis_payload(
            [
                EvidenceItem(
                    complaint_id=comp["id"],
                    excerpt=excerpt,
                    supports_hypothesis="Hypothesis 1",
                )
            ]
        )
        monkeypatch.setattr(routes, "analyze_issue_cluster", lambda **kwargs: payload)

        analysis = c.post("/api/clusters/CLU-005/analyze").json()
        assert analysis["evidence_total"] == 1
        assert analysis["evidence_verified_count"] == 1
        assert analysis["evidence"][0]["complaint_id"] == comp["id"]
        assert analysis["evidence"][0]["excerpt"] == excerpt
        assert analysis["evidence"][0]["excerpt_verified"] is True
        assert analysis["evidence_validation_note"].startswith(
            "All cited complaint IDs verified"
        )
        assert "replaced" not in analysis["analysis_limitations"].lower()


def test_all_invalid_ai_evidence_is_rebuilt_from_real_records(monkeypatch):
    with TestClient(app) as c:
        cluster = c.get("/api/clusters/CLU-007").json()
        valid_ids = {item["id"] for item in cluster["complaints"]}
        assert valid_ids

        payload = _fake_analysis_payload(
            [
                EvidenceItem(
                    complaint_id="GRV-99998",
                    excerpt="Invented evidence.",
                    supports_hypothesis="Hypothesis 1",
                )
            ]
        )
        monkeypatch.setattr(routes, "analyze_issue_cluster", lambda **kwargs: payload)

        analysis = c.post("/api/clusters/CLU-007/analyze").json()
        assert analysis["evidence_total"] >= 1
        assert all(item["complaint_id"] in valid_ids for item in analysis["evidence"])
        assert all(item["verified"] for item in analysis["evidence"])
        assert all(item["excerpt_verified"] for item in analysis["evidence"])

        limitations = analysis["analysis_limitations"].lower()
        assert "grv-99998" in limitations
        assert "rebuilt" in limitations
        assert "not ai-generated" in limitations


def test_early_warning_rules_are_deterministic_and_transparent():
    with TestClient(app) as c:
        first = c.get("/api/early-warnings?limit=50").json()["warnings"]
        second = c.get("/api/early-warnings?limit=50").json()["warnings"]

        assert [(w["cluster_id"], w["risk_score"]) for w in first] == [
            (w["cluster_id"], w["risk_score"]) for w in second
        ], "The same records must always produce the same alerts"

        ids = [w["cluster_id"] for w in first]
        assert len(ids) == len(set(ids)), "No duplicate cluster alerts"
        assert all(w["metrics"]["total_complaints"] >= 2 for w in first)
        assert all(w["risk_status"] != "Insufficient Recurrence" for w in first)

        for warning in first:
            metrics = warning["metrics"]
            assert 0 <= metrics["priority_score"] <= 100
            assert metrics["unresolved_complaints"] <= metrics["total_complaints"]
            labels = {reason["label"] for reason in warning["reasons"]}
            assert "Repeat volume" in labels
            if metrics["persistence_days"] > 0:
                assert "Persistence" in labels
            if metrics["unresolved_complaints"] > 0:
                assert "Unresolved backlog" in labels
            # The score is exactly the sum of its disclosed components.
            assert abs(
                sum(reason["points"] for reason in warning["reasons"])
                - warning["risk_score"]
            ) <= 1.0

        top = first[0]
        top_labels = {reason["label"] for reason in top["reasons"]}
        assert "Existing priority score" in top_labels
        priority_reason = next(
            reason for reason in top["reasons"] if reason["label"] == "Existing priority score"
        )
        assert "not a prediction" in priority_reason["detail"].lower()


def test_priority_scoring_is_transparent_and_deterministic():
    now = datetime.now(timezone.utc)
    complaints = [
        SimpleNamespace(
            severity="High",
            status="Open",
            submitted_at=now - timedelta(days=offset * 5),
        )
        for offset in range(6)
    ]
    first = calculate_cluster_priority(complaints, "Roads")
    second = calculate_cluster_priority(complaints, "Roads")

    assert first.priority_score == second.priority_score
    assert 0.0 <= first.priority_score <= 100.0
    assert len(first.factors) == 4
    assert abs(sum(f.weight for f in first.factors) - 1.0) < 1e-9
    assert [f.name for f in first.factors] == [
        "Recurrence Frequency",
        "Severity Profile",
        "Persistence Duration",
        "Public & Infrastructure Impact",
    ]

    low = [SimpleNamespace(severity="Low", status="Resolved", submitted_at=now - timedelta(days=1))]
    assert calculate_cluster_priority(low, "Roads").priority_score < first.priority_score

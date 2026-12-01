"""
Seed script for GrievanceIQ demonstration dataset.
Generates ~200 realistic synthetic grievances across Bengaluru municipal wards,
12 recurring issue clusters, sample interventions, and clearly labeled simulated
monitoring records.

Usage:
    python seed.py          # Seeds only if database is empty
    python seed.py --reset  # Clears existing data and re-seeds
"""

import argparse
import json
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.ai.groq_service import analyze_issue_cluster
from app.database.db import SessionLocal, init_db
from app.models.models import (
    Complaint,
    Intervention,
    InterventionEvent,
    IssueCluster,
    MonitoringRecord,
    RootCauseAnalysis,
)
from app.services.priority_scoring import calculate_cluster_priority

RNG = random.Random(42)

CLUSTER_BLUEPRINTS = [
    {
        "id": "CLU-001",
        "title": "Chronic Potholes & Sub-base Collapse on 100 Feet Road",
        "category": "Roads",
        "ward": "Indiranagar Ward 80",
        "lat": 12.9784,
        "lon": 77.6408,
        "status": "Intervention Planned",
        "count": 18,
        "severities": ["Critical", "High", "High", "Medium"],
        "templates": [
            (
                "Deep pothole near CMH Road junction causing two-wheeler skids",
                "A 3-foot wide crater has formed near the bus stop; temporary gravel fill washed out within 48 hours.",
            ),
            (
                "Repeated asphalt peeling along 100 Feet Road service lane",
                "Resurfaced patch from last month has broken apart again, exposing loose aggregate and rebar.",
            ),
            (
                "Severe road cave-in near Indiranagar Metro pillar 14",
                "Heavy vehicles are forced to swerve into oncoming lane due to sunken carriageway patch.",
            ),
            (
                "Water-filled craters outside 12th Main commercial stretch",
                "Commuters cannot judge depth of potholes after light rain; two minor accidents reported this week.",
            ),
            (
                "Reopened: Patchwork failed again near 100 Feet Road signal",
                "Previously marked resolved two weeks ago, but the cold-mix patch disintegrated after BMTC bus movement.",
            ),
        ],
        "intervention": {
            "id": "INT-001",
            "title": "Sub-base Excavation & Hot-Mix Resurfacing on 100 Feet Road",
            "description": "Mill damaged 400m stretch, compact wet-mix macadam sub-base, and relay hot-mix asphalt with side shoulder drainage.",
            "department": "Public Works Department (PWD)",
            "responsible_officer": "R. Venkatesh (Exec. Engineer)",
            "priority": "Critical",
            "status": "In progress",
            "days_ago_created": 12,
            "due_in_days": 10,
            "expected_outcome": "Eliminate repeat surface failure for at least 12 months.",
            "monitoring_metric": "Weekly pothole complaints on 100 Ft Rd corridor",
        },
    },
    {
        "id": "CLU-002",
        "title": "Recurring Monsoon Waterlogging at Silk Board / BTM Feeder",
        "category": "Drainage",
        "ward": "BTM Layout Ward 176",
        "lat": 12.9166,
        "lon": 77.6101,
        "status": "Active",
        "count": 16,
        "severities": ["Critical", "Critical", "High", "High"],
        "templates": [
            (
                "Knee-deep waterlogging blocking BTM 2nd Stage main cross",
                "Even 20 minutes of rain floods the entire intersection; stormwater inlets appear completely choked.",
            ),
            (
                "Stormwater drain backflow flooding residential basements",
                "Dirty drain water is backing up into ground-floor parking along 16th Main BTM Layout.",
            ),
            (
                "Blocked culvert near Udupi Garden signal causing traffic gridlock",
                "Silt and plastic debris have clogged the box drain mouth, leaving stagnant water for 3 days.",
            ),
            (
                "Overflowing roadside drain emitting foul stench",
                "Desilting was reportedly done last quarter but drain overflows during peak evening discharge.",
            ),
        ],
        "intervention": {
            "id": "INT-002",
            "title": "Mechanical Desilting & Culvert Grate Upgrade at BTM Junction",
            "description": "Deploy jetting-cum-suction machine to clear 1.2km stormwater trunk line and install hinged silt-trap grates.",
            "department": "Stormwater & Drainage Engineering",
            "responsible_officer": "Meenakshi Iyer (Asst. Engineer)",
            "priority": "Critical",
            "status": "Planned",
            "days_ago_created": 5,
            "due_in_days": 14,
            "expected_outcome": "Restore full hydraulic flow capacity before peak rain spells.",
            "monitoring_metric": "Waterlogging incident count post-rainfall",
        },
    },
    {
        "id": "CLU-003",
        "title": "Contaminated & Low-Pressure Water Supply in Koramangala 4th Block",
        "category": "Water Supply",
        "ward": "Koramangala Ward 151",
        "lat": 12.9352,
        "lon": 77.6245,
        "status": "Investigating",
        "count": 15,
        "severities": ["Critical", "High", "High", "Medium"],
        "templates": [
            (
                "Turbid foul-smelling tap water supplied in 4th Block",
                "Morning water supply has a yellowish tint and sewage-like odor for the past 4 supply cycles.",
            ),
            (
                "Severely low water pressure in 8th Main Koramangala",
                "Overhead sumps are not filling even after 3 hours of scheduled municipal supply.",
            ),
            (
                "Suspected pipeline leak mixing with adjacent sewer line",
                "Residents report gastrointestinal discomfort; water turns cloudy immediately when supply starts.",
            ),
            (
                "Reopened: Water contamination returned after valve flushing",
                "Issue subsided for 5 days after previous complaint closure but murky water resumed this morning.",
            ),
        ],
        "intervention": {
            "id": "INT-003",
            "title": "Acoustic Leak Detection & Mainline Joint Replacement",
            "description": "Isolate 4th Block feeder sub-zone, pressure-test 150mm CI pipeline, and replace corroded rubber gaskets near sewer crossing.",
            "department": "Water Supply & Jal Board",
            "responsible_officer": "Suresh Kulkarni (AEE Water)",
            "priority": "Critical",
            "status": "Monitoring",
            "days_ago_created": 20,
            "due_in_days": -2,
            "expected_outcome": "Zero turbidity complaints and restored 1.5 bar line pressure.",
            "monitoring_metric": "Daily water quality & pressure complaints in 4th Block",
        },
    },
    {
        "id": "CLU-004",
        "title": "Chronic Garbage Overflow at Whitefield ITPL Backgate",
        "category": "Sanitation",
        "ward": "Whitefield Ward 84",
        "lat": 12.9850,
        "lon": 77.7366,
        "status": "Monitoring",
        "count": 14,
        "severities": ["High", "High", "Medium", "Medium"],
        "templates": [
            (
                "Overflowing community waste dump near ITPL backgate",
                "Garbage spills onto half the carriageway; stray dogs and cattle scatter waste every morning.",
            ),
            (
                "Missed door-to-door auto-tipper collection for 4 days",
                "Commercial eateries and apartments are dumping mixed waste at the corner secondary point.",
            ),
            (
                "Leachate runoff and unbearable odor near Pattandur Agrahara",
                "Rotting organic waste pile has not been cleared since Tuesday; pedestrians forced onto road.",
            ),
        ],
        "intervention": {
            "id": "INT-004",
            "title": "Twin-Shift Compactor Route & Commercial Bulk-Generator Audit",
            "description": "Add evening secondary compactor clearance at 7 PM and enforce on-site composting for adjacent bulk waste generators.",
            "department": "Solid Waste Management (SWM)",
            "responsible_officer": "Kavita Nair (Sanitation Inspector)",
            "priority": "High",
            "status": "Completed",
            "days_ago_created": 28,
            "due_in_days": -10,
            "expected_outcome": "No black-spot accumulation beyond 12 hours.",
            "monitoring_metric": "Weekly black-spot & missed-pickup complaints in Ward 84",
        },
    },
    {
        "id": "CLU-005",
        "title": "Feeder Outage Causing Dark Stretch Along HSR 27th Main",
        "category": "Streetlights",
        "ward": "HSR Layout Ward 174",
        "lat": 12.9121,
        "lon": 77.6446,
        "status": "Active",
        "count": 14,
        "severities": ["High", "High", "Medium", "Low"],
        "templates": [
            (
                "12 consecutive LED streetlights non-functional on 27th Main",
                "Entire 500m stretch from 19th Cross to Agara side is pitch dark after 6:30 PM.",
            ),
            (
                "Streetlight poles flickering and tripping every evening",
                "Timer box near sector 2 park sparks during drizzle and shuts off the entire row.",
            ),
            (
                "Safety hazard for pedestrians due to dark bus bay",
                "Women commuters and evening walkers face safety risks; individual lamp replacements didn't hold.",
            ),
        ],
        "intervention": {
            "id": "INT-005",
            "title": "Feeder Pillar Relay Replacement & Underground Cable Meggering",
            "description": "Replace corroded contactor/timer assembly in Sector 2 feeder pillar and test underground armoured cable insulation.",
            "department": "Electrical & Streetlight Division",
            "responsible_officer": "Arjun Deshmukh (Jr. Electrical Eng.)",
            "priority": "High",
            "status": "In progress",
            "days_ago_created": 8,
            "due_in_days": 6,
            "expected_outcome": "100% uptime on 27th Main lighting circuit.",
            "monitoring_metric": "Nightly outage reports on HSR 27th Main feeder",
        },
    },
    {
        "id": "CLU-006",
        "title": "Broken Footpaths & Uncovered Utility Ducts in Jayanagar 4th Block",
        "category": "Public Infrastructure",
        "ward": "Jayanagar Ward 168",
        "lat": 12.9299,
        "lon": 77.5838,
        "status": "Active",
        "count": 12,
        "severities": ["High", "Medium", "Medium", "Low"],
        "templates": [
            (
                "Missing concrete slabs over pedestrian drain near shopping complex",
                "Elderly shoppers risk falling into 3-foot open utility trench on 11th Main.",
            ),
            (
                "Uneven uprooted paver blocks forcing pedestrians onto main road",
                "Recent telecom trenching left footpath slabs broken and stacked on the curb.",
            ),
            (
                "Damaged pedestrian railing and collapsed curb stone",
                "Two-wheelers are riding onto the broken sidewalk to bypass signal traffic.",
            ),
        ],
    },
    {
        "id": "CLU-007",
        "title": "Repeated Sewer Line Choke & Manhole Overflow in Malleswaram 8th Cross",
        "category": "Drainage",
        "ward": "Malleswaram Ward 45",
        "lat": 13.0031,
        "lon": 77.5643,
        "status": "Intervention Planned",
        "count": 13,
        "severities": ["Critical", "High", "High", "Medium"],
        "templates": [
            (
                "Manhole overflowing with raw sewage near 8th Cross market",
                "Sewage has been spilling onto the vegetable market lane every morning between 7 AM and 10 AM.",
            ),
            (
                "Blocked underground sanitary line causing household backflow",
                "Multiple ground-floor homes report bathroom drains backing up simultaneously.",
            ),
            (
                "Reopened: Sewer cleared last week but overflowed again today",
                "Temporary rod clearing did not remove root intrusion; manhole lid is dislodged again.",
            ),
        ],
        "intervention": {
            "id": "INT-006",
            "title": "CCTV Sewer Inspection & Root-Cut Rehabilitation",
            "description": "Run sewer camera through 8th Cross lateral line to locate tree-root/collapsed pipe section and replace damaged stoneware pipe.",
            "department": "Stormwater & Drainage Engineering",
            "responsible_officer": "Prakash Gowda (Asst. Exec. Eng.)",
            "priority": "Critical",
            "status": "Planned",
            "days_ago_created": 4,
            "due_in_days": 12,
            "expected_outcome": "Eliminate morning peak-hour manhole surcharging.",
            "monitoring_metric": "Sewer overflow complaints in Ward 45",
        },
    },
    {
        "id": "CLU-008",
        "title": "Severe Road Rutting & Dust Hazard near Marathahalli Bridge",
        "category": "Roads",
        "ward": "Marathahalli Ward 85",
        "lat": 12.9592,
        "lon": 77.6974,
        "status": "Active",
        "count": 15,
        "severities": ["Critical", "High", "High", "Medium"],
        "templates": [
            (
                "Deep wheel ruts and loose gravel near Marathahalli bridge ramp",
                "Heavy IT corridor buses and trucks have created 6-inch ruts causing severe braking skids.",
            ),
            (
                "Unrepaired pipeline trench cut across Outer Ring Road service lane",
                "Utility agency dug a 2-foot trench 3 weeks ago and left loose mud uncompacted.",
            ),
            (
                "Heavy PM10 dust cloud from broken road edges",
                "Shopkeepers and school children report breathing distress due to pulverized asphalt dust.",
            ),
        ],
    },
    {
        "id": "CLU-009",
        "title": "Irregular Borewell & Cauvery Valve Supply in Yelahanka New Town",
        "category": "Water Supply",
        "ward": "Yelahanka Ward 4",
        "lat": 13.1007,
        "lon": 77.5963,
        "status": "Monitoring",
        "count": 12,
        "severities": ["High", "Medium", "Medium", "Low"],
        "templates": [
            (
                "Water supply skipped for third consecutive scheduled day in Sector A",
                "Residents forced to order private water tankers at high cost without prior notice.",
            ),
            (
                "Leaking sluice valve wasting thousands of liters near Mother Dairy",
                "Valve chamber floods the street while tail-end houses receive zero pressure.",
            ),
            (
                "Air-lock and erratic timing in morning municipal water release",
                "Water arrives for barely 20 minutes at unpredictable hours.",
            ),
        ],
        "intervention": {
            "id": "INT-007",
            "title": "Sluice Valve Overhaul & Telemetry Pressure Scheduling",
            "description": "Replace leaking 200mm sluice valve at Sector A manifold and publish fixed 2-hour zone release schedule.",
            "department": "Water Supply & Jal Board",
            "responsible_officer": "N. Srinivas (Zone Water Officer)",
            "priority": "High",
            "status": "Completed",
            "days_ago_created": 25,
            "due_in_days": -7,
            "expected_outcome": "Consistent 2-hour tail-end supply pressure.",
            "monitoring_metric": "Tail-end no-water complaints in Yelahanka Sector A",
        },
    },
    {
        "id": "CLU-010",
        "title": "Non-Functional Park & Junction Lights in Rajajinagar 2nd Block",
        "category": "Streetlights",
        "ward": "Rajajinagar Ward 99",
        "lat": 12.9982,
        "lon": 77.5530,
        "status": "Active",
        "count": 11,
        "severities": ["Medium", "Medium", "High", "Low"],
        "templates": [
            (
                "High-mast junction light out at Navrang Circle approach",
                "Pedestrian crosswalk is barely visible to turning traffic after dusk.",
            ),
            (
                "Park perimeter streetlights dead for 3 weeks",
                "Senior citizens unable to use walking track after 6 PM due to complete darkness.",
            ),
            (
                "Exposed junction box wires on bent streetlight pole",
                "Pole base cover is missing with live taped wires accessible at child height.",
            ),
        ],
    },
    {
        "id": "CLU-011",
        "title": "Unattended Construction Debris & Bin Overflow in Banashankari 3rd Stage",
        "category": "Sanitation",
        "ward": "Banashankari Ward 162",
        "lat": 12.9255,
        "lon": 77.5468,
        "status": "Active",
        "count": 12,
        "severities": ["High", "Medium", "Medium", "Low"],
        "templates": [
            (
                "Dumped C&D debris blocking stormwater shoulder on 80 Ft Road",
                "Night-time tippers are unloading rubble beside the park wall every weekend.",
            ),
            (
                "Rotting market waste uncollected near Katriguppe corner",
                "Foul smell and flies affecting nearby clinic and residences.",
            ),
            (
                "Broken public twin-bins never replaced after damage",
                "Waste is piled directly on the pavement around the rusted bin stand.",
            ),
        ],
    },
    {
        "id": "CLU-012",
        "title": "Damaged Bus Shelter & Missing Traffic Signage on Bannerghatta Road",
        "category": "Public Infrastructure",
        "ward": "Arekere Ward 193",
        "lat": 12.8892,
        "lon": 77.5970,
        "status": "Active",
        "count": 11,
        "severities": ["Medium", "High", "Low", "Medium"],
        "templates": [
            (
                "Collapsed tin roof on bus shelter risking commuter injury",
                "Rusted shelter roof sheet hangs loose over waiting passengers during wind gusts.",
            ),
            (
                "Faded zebra crossing and missing school-zone warning board",
                "Vehicles speed past school gate without slowing; painted markings completely worn off.",
            ),
            (
                "Broken seating bench and flooded shelter floor",
                "Commuters have nowhere to stand dry during evening rain.",
            ),
        ],
    },
]

STANDALONE_TEMPLATES = [
    (
        "Roads",
        "Single pothole near residential gate",
        "Small isolated pothole formed after cable repair; needs cold-mix patch.",
        "Medium",
    ),
    ("Water Supply", "Broken household meter box cover", "Cast-iron meter box lid cracked outside house #42.", "Low"),
    (
        "Drainage",
        "Single roadside grate bent by truck",
        "Metal drain cover bent and rattling when cars pass.",
        "Medium",
    ),
    (
        "Sanitation",
        "Fallen tree branches uncollected after storm",
        "Dry branches piled near park gate need tractor pickup.",
        "Low",
    ),
    (
        "Streetlights",
        "One streetlight bulb fused at dead-end lane",
        "Single pole lamp #14B stopped working yesterday.",
        "Low",
    ),
    (
        "Public Infrastructure",
        "Park bench wooden slats broken",
        "Two slats on neighborhood park bench need replacement.",
        "Low",
    ),
]

WARDS_POOL = [
    ("Indiranagar Ward 80", 12.9784, 77.6408),
    ("BTM Layout Ward 176", 12.9166, 77.6101),
    ("Koramangala Ward 151", 12.9352, 77.6245),
    ("Whitefield Ward 84", 12.9850, 77.7366),
    ("HSR Layout Ward 174", 12.9121, 77.6446),
    ("Jayanagar Ward 168", 12.9299, 77.5838),
    ("Malleswaram Ward 45", 13.0031, 77.5643),
    ("Marathahalli Ward 85", 12.9592, 77.6974),
    ("Yelahanka Ward 4", 13.1007, 77.5963),
    ("Rajajinagar Ward 99", 12.9982, 77.5530),
]


def _jitter(val: float, spread: float = 0.0045) -> float:
    return round(val + RNG.uniform(-spread, spread), 6)


def seed_database(db: Session, reset: bool = False) -> dict:
    existing_count = db.query(Complaint).count()
    if existing_count > 0 and not reset:
        return {
            "seeded": False,
            "message": f"Database already contains {existing_count} complaints.",
            "complaints": existing_count,
            "clusters": db.query(IssueCluster).count(),
        }

    if reset:
        db.query(MonitoringRecord).delete()
        db.query(InterventionEvent).delete()
        db.query(Intervention).delete()
        db.query(RootCauseAnalysis).delete()
        db.query(Complaint).delete()
        db.query(IssueCluster).delete()
        db.commit()

    now = datetime.now(timezone.utc)
    complaint_counter = 1
    total_clusters = 0

    for bp in CLUSTER_BLUEPRINTS:
        cluster = IssueCluster(
            id=bp["id"],
            title=bp["title"],
            category=bp["category"],
            ward=bp["ward"],
            latitude=bp["lat"],
            longitude=bp["lon"],
            created_at=now - timedelta(days=52),
            updated_at=now - timedelta(days=RNG.randint(0, 3)),
            status=bp["status"],
            is_demo=True,
        )
        db.add(cluster)
        db.flush()
        total_clusters += 1

        cluster_complaints = []
        for idx in range(bp["count"]):
            tmpl_title, tmpl_desc = bp["templates"][idx % len(bp["templates"])]
            severity = bp["severities"][idx % len(bp["severities"])]
            days_ago = RNG.randint(1, 50)
            submitted_at = now - timedelta(days=days_ago, hours=RNG.randint(0, 23))

            if "Reopened:" in tmpl_title:
                status = "Reopened"
            elif bp["status"] == "Monitoring" and days_ago > 18:
                status = "Resolved"
            elif days_ago > 30 and RNG.random() < 0.25:
                status = "Resolved"
            elif bp["status"] == "Intervention Planned":
                status = "Action Planned"
            else:
                status = RNG.choice(["Clustered", "In Review", "Open"])

            comp = Complaint(
                id=f"GRV-{complaint_counter:04d}",
                title=f"{tmpl_title} (#{idx + 1})" if idx >= len(bp["templates"]) else tmpl_title,
                description=f"{tmpl_desc} [Demo Record - {bp['ward']}]",
                category=bp["category"],
                severity=severity,
                status=status,
                ward=bp["ward"],
                latitude=_jitter(bp["lat"], 0.0032),
                longitude=_jitter(bp["lon"], 0.0032),
                submitted_at=submitted_at,
                cluster_id=cluster.id,
                is_recurring=True,
                ai_metadata_json=json.dumps(
                    {
                        "issue_type": f"Recurring {bp['category']} Defect",
                        "relevant_infrastructure": bp["title"],
                        "relevant_keywords": [bp["category"].lower(), bp["ward"].split()[0].lower(), "recurring"],
                        "analysis_mode": "demo_seeded",
                    }
                ),
                is_demo=True,
            )
            db.add(comp)
            cluster_complaints.append(comp)
            complaint_counter += 1

        # Compute transparent priority score
        breakdown = calculate_cluster_priority(cluster_complaints, cluster.category)
        cluster.priority_score = breakdown.priority_score
        cluster.priority_level = breakdown.priority_level
        cluster.priority_factors_json = json.dumps([f.model_dump() for f in breakdown.factors])

        # Generate initial fallback root-cause analysis for each cluster
        analysis_payload = analyze_issue_cluster(
            cluster_id=cluster.id,
            cluster_title=cluster.title,
            category=cluster.category,
            ward=cluster.ward,
            complaints=cluster_complaints,
            force_fallback=True,
        )
        rca = RootCauseAnalysis(
            cluster_id=cluster.id,
            summary=analysis_payload.cluster_summary,
            probable_causes=json.dumps([p.model_dump() for p in analysis_payload.probable_root_causes]),
            evidence=json.dumps([e.model_dump() for e in analysis_payload.evidence]),
            confidence=analysis_payload.confidence,
            contributing_factors=json.dumps(analysis_payload.contributing_factors),
            recommended_investigations=json.dumps(analysis_payload.recommended_investigations),
            recommendations=json.dumps([r.model_dump() for r in analysis_payload.preventive_actions]),
            urgency=analysis_payload.urgency,
            analysis_limitations=analysis_payload.analysis_limitations,
            analysis_mode=analysis_payload.analysis_mode,
            model_name=analysis_payload.model_name,
        )
        db.add(rca)

        # Optional pre-seeded intervention + simulated monitoring records
        int_cfg = bp.get("intervention")
        if int_cfg:
            created_dt = now - timedelta(days=int_cfg["days_ago_created"])
            due_dt = now + timedelta(days=int_cfg["due_in_days"])
            completed_dt = (now - timedelta(days=8)) if int_cfg["status"] in ("Completed", "Monitoring") else None
            interv = Intervention(
                id=int_cfg["id"],
                cluster_id=cluster.id,
                title=int_cfg["title"],
                description=int_cfg["description"],
                department=int_cfg["department"],
                responsible_officer=int_cfg["responsible_officer"],
                priority=int_cfg["priority"],
                due_date=due_dt,
                status=int_cfg["status"],
                expected_outcome=int_cfg["expected_outcome"],
                monitoring_metric=int_cfg["monitoring_metric"],
                created_at=created_dt,
                completed_at=completed_dt,
                is_demo=True,
            )
            db.add(interv)
            db.flush()

            # Audit trail so the demo shows assignment + lifecycle history
            db.add(
                InterventionEvent(
                    intervention_id=interv.id,
                    event_type="created",
                    to_status="Planned",
                    note=(
                        f"Preventive action assigned to {interv.department} "
                        f"({interv.responsible_officer}); due {due_dt.strftime('%Y-%m-%d')}."
                    ),
                    actor="Municipal Command",
                    created_at=created_dt,
                )
            )
            if int_cfg["status"] != "Planned":
                db.add(
                    InterventionEvent(
                        intervention_id=interv.id,
                        event_type="status_changed",
                        from_status="Planned",
                        to_status=int_cfg["status"],
                        note=f"Status progressed to {int_cfg['status']}.",
                        actor="Municipal Command",
                        created_at=created_dt + timedelta(days=2),
                    )
                )
            if completed_dt:
                db.add(
                    InterventionEvent(
                        intervention_id=interv.id,
                        event_type="verification",
                        to_status=int_cfg["status"],
                        note=("Demo record: completion logged, but on-site effectiveness verification is pending."),
                        actor="Demo Data",
                        created_at=completed_dt,
                    )
                )

            # Simulated before/after weekly monitoring points (clearly labeled is_simulated=True)
            before_counts = [4, 5, 6, 4]
            for w_idx, cnt in enumerate(before_counts):
                db.add(
                    MonitoringRecord(
                        cluster_id=cluster.id,
                        intervention_id=interv.id,
                        monitoring_date=created_dt - timedelta(weeks=4 - w_idx),
                        complaint_count=cnt,
                        period_type="before_intervention",
                        notes="Pre-intervention baseline week (Simulated Demo Data)",
                        is_simulated=True,
                    )
                )

            if int_cfg["status"] in ("Completed", "Monitoring"):
                after_counts = [2, 1, 1, 0]
            elif int_cfg["status"] == "In progress":
                after_counts = [3, 3, 2]
            else:
                after_counts = [4, 4]

            for w_idx, cnt in enumerate(after_counts):
                db.add(
                    MonitoringRecord(
                        cluster_id=cluster.id,
                        intervention_id=interv.id,
                        monitoring_date=created_dt + timedelta(weeks=w_idx + 1),
                        complaint_count=cnt,
                        period_type="after_intervention",
                        notes="Post-intervention monitoring week (Simulated Demo Data)",
                        is_simulated=True,
                    )
                )

    # Add ~37 standalone / non-recurring complaints to reach ~200 total complaints
    standalone_target = 200 - (complaint_counter - 1)
    for i in range(max(30, standalone_target)):
        cat, st_title, st_desc, st_sev = STANDALONE_TEMPLATES[i % len(STANDALONE_TEMPLATES)]
        ward_name, w_lat, w_lon = WARDS_POOL[i % len(WARDS_POOL)]
        days_ago = RNG.randint(1, 55)
        status = RNG.choice(["Open", "In Review", "Resolved", "Resolved"])
        comp = Complaint(
            id=f"GRV-{complaint_counter:04d}",
            title=f"{st_title} — {ward_name.split()[0]}",
            description=f"{st_desc} [Standalone Demo Record]",
            category=cat,
            severity=st_sev,
            status=status,
            ward=ward_name,
            latitude=_jitter(w_lat, 0.008),
            longitude=_jitter(w_lon, 0.008),
            submitted_at=now - timedelta(days=days_ago, hours=RNG.randint(0, 23)),
            cluster_id=None,
            is_recurring=False,
            ai_metadata_json=json.dumps(
                {
                    "issue_type": f"Isolated {cat} Request",
                    "relevant_infrastructure": cat,
                    "relevant_keywords": [cat.lower(), "isolated"],
                    "analysis_mode": "demo_seeded",
                }
            ),
            is_demo=True,
        )
        db.add(comp)
        complaint_counter += 1

    db.commit()
    return {
        "seeded": True,
        "message": f"Seeded {complaint_counter - 1} synthetic complaints across {total_clusters} recurring clusters.",
        "complaints": complaint_counter - 1,
        "clusters": total_clusters,
    }


def main():
    parser = argparse.ArgumentParser(description="Seed GrievanceIQ SQLite database.")
    parser.add_argument("--reset", action="store_true", help="Clear existing data and re-seed.")
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    try:
        result = seed_database(db, reset=args.reset)
        print(result["message"])
    finally:
        db.close()


if __name__ == "__main__":
    main()

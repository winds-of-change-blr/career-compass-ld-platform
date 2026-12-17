"""End-to-end assertions against one full DAG run."""

import json
import re

from ldp.common import LAKE, OUT, ROOT, read_json
from ldp.stage2_quality.pii import pseudonymous_id


def test_gate_outcomes_match_labelled_test_set(pipeline_run):
    labels = read_json(ROOT / "data" / "labels" / "expected_gate_outcomes.json")
    report = read_json(OUT / "quality" / "quality_report.json")
    assert {e: lab["expected"] for e, lab in labels.items()} == report["status"]
    reasons = {t["employee_pid"]: set(t["reasons"]) for t in report["tickets"]}
    for emp, lab in labels.items():
        if lab["expected"] == "QUARANTINED":
            assert set(lab["reasons"]) <= reasons[pseudonymous_id(emp)], emp
    assert len(list((LAKE / "quarantine").glob("*.json"))) == 7


def test_quarantined_employee_never_reaches_silver_or_plans(pipeline_run):
    employees = {e["employee_id"] for e in read_json(LAKE / "silver" / "tables" / "dim_employee.json")}
    assert "EMP1004" not in employees
    assert not (OUT / "plans" / "EMP1004_v1.json").exists()


def test_no_raw_pii_in_silver_or_outputs(pipeline_run):
    pattern = re.compile(r"\b[2-9]\d{3}\s\d{4}\s\d{4}\b|\b[A-Z]{5}\d{4}[A-Z]\b|@gmail\.com|surgery")
    files = [p for p in LAKE.rglob("*.json") if "restricted_pii_vault" not in p.parts] + [
        p for p in (OUT / "plans").rglob("*") if p.is_file()
    ]
    assert files
    offenders = [f.name for f in files if pattern.search(f.read_text())]
    assert offenders == []


def test_offline_and_online_features_agree(pipeline_run):
    entities = pipeline_run["feature_store"]["entities"]
    assert len(entities) == 3
    assert all(e["skew_check"].startswith("PASS") for e in entities.values())


def test_post_cutoff_appraisal_is_excluded_for_promotion_case(pipeline_run):
    evidence = read_json(LAKE / "silver" / "tables" / "skill_evidence.json")
    assert not [e for e in evidence if e["source"] == "appraisal" and e["event_time"] > "2026-12-01"]


def test_every_plan_respects_prerequisites_and_has_complete_evaluation(pipeline_run):
    for plan in pipeline_run["plan_and_evaluation_generation"]["plans"].values():
        ends = {}
        for item in plan["items"]:
            for pre in item["prerequisites"]:
                assert pre not in ends or ends[pre] <= item["start_date"]
            ends[item["module_id"]] = item["end_date"]
            ev = item["evaluation"]
            assert ev["task"] and ev["pass_threshold_pct"] and ev["reviewer"]
            assert abs(sum(c["weight"] for c in ev["criteria"]) - 1) < 1e-9


def test_event_listener_outcomes(pipeline_run):
    outcomes = {(r["event_id"], r["status"]) for r in pipeline_run["schedule_event_listener"]}
    assert ("EVT-9003", "DUPLICATE_IGNORED") in outcomes
    assert ("EVT-9004", "DEAD_LETTER") in outcomes
    assert ("EVT-9005", "DEAD_LETTER") in outcomes
    processed = [r for r in pipeline_run["schedule_event_listener"] if r["status"] == "PROCESSED"]
    assert len(processed) == 4 and max(r["latency_ms"] for r in processed) < 2000


def test_bronze_never_holds_government_ids_or_health_data(pipeline_run):
    pattern = re.compile(r"\b[2-9]\d{3}\s\d{4}\s\d{4}\b|\b[A-Z]{5}\d{4}[A-Z]\b|surgery|DOB: 14")
    assert not [p.name for p in (LAKE / "bronze").rglob("*.json") if pattern.search(p.read_text())]
    resume = next(json.loads(p.read_text()) for p in (LAKE / "bronze").rglob("EMP1004_resume*.json"))
    assert {"AADHAAR", "PAN", "DOB"} <= {r["type"] for r in resume["pre_landing_redactions"]}


def test_recalculation_freezes_completed_work(pipeline_run):
    diff = read_json(next((OUT / "diffs").glob("DIFF-PLAN-EMP1001-v1-v2.json")))
    frozen = [r for r in diff["modules"] if r["change"].startswith("FROZEN")]
    assert frozen and all(
        r["old_checkpoint"] == r["new_checkpoint"] for r in frozen if r["change"] == "FROZEN_COMPLETED"
    )


def test_pass_first_policy_holds_in_every_plan_version(pipeline_run):
    for path in (OUT / "plans").glob("EMP*_v*.json"):
        plan = read_json(path)
        evaluated = {i["module_id"]: i["checkpoint_date"] for i in plan["items"]}
        for item in plan["items"]:
            if item.get("frozen"):
                continue
            for pre in item["prerequisites"]:
                assert pre not in evaluated or evaluated[pre] < item["start_date"], (path.name, item["module_id"])


def test_erasure_worked_example_is_verified(pipeline_run):
    cert = read_json(next((OUT / "governance").glob("erasure_worked_example_*.json")))
    assert cert["verified"] and cert["verification_scan_residual_locations"] == []
    assert cert["locations_holding_subject_before"] > 0
    assert (OUT / "plans" / "EMP1002_v1.json").exists()  # sandbox: real outputs untouched


def test_poc_escalation_then_manager_decision_restores_feasibility(pipeline_run):
    v2 = read_json(OUT / "plans" / "EMP1003_v2.json")
    v3 = read_json(OUT / "plans" / "EMP1003_v3.json")
    assert v2["deadline_risk"] and [b["module_id"] for b in v2["backlog"]] == ["M-GA-460"]
    recommended = v2["escalation"]["recommended_weekly_hours"]
    approved = next(
        json.loads(e)
        for e in (ROOT / "data" / "sources" / "events" / "schedule_events.jsonl").read_text().splitlines()
        if json.loads(e)["event_id"] == "EVT-9006"
    )
    assert approved["weekly_learning_hours"] == recommended
    assert not v3["deadline_risk"] and v3["projected_completion"] <= v3["deadline"]


def test_run_manifest_records_versions(pipeline_run):
    manifest = json.loads(next((OUT / "versions").glob("run_manifest_*.json")).read_text())
    assert {"raw_sources", "silver_tables"} <= set(manifest["dataset"])
    assert manifest["versions"]["feature_set_version"].startswith("fr-")

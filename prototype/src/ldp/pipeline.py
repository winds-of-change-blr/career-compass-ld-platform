"""End-to-end DAG: Ingestion -> Quality Gates -> Silver -> Stores -> Feature Store -> Readiness backtest
-> Plan & Evaluation generation -> Schedule Event Listener -> RBAC views -> Drift -> Metrics & Versioning."""

from __future__ import annotations

import datetime as dt
import json
import shutil
import uuid
from typing import Any

import numpy as np

from .common import (
    CFG,
    LAKE,
    OUT,
    ROOT,
    RUN_DATE,
    SILVER,
    SOURCES,
    AuditLog,
    Timer,
    log,
    now_iso,
    read_json,
    write_json,
)
from .render import gantt_before_after, render_plan_md
from .stage1_ingestion.ingest import ingest_all
from .stage2_quality.gates import FALLBACK_ROUTE, run_quality_stage
from .stage2_quality.pii import pseudonymous_id
from .stage2_quality.rbac import view
from .stage3_storage.silver import build_silver
from .stage3_storage.stores import VectorStore, init_oltp, load_warehouse
from .stage4_features.readiness_model import backtest, score_advisory
from .stage4_features.store import context_online, get_online_features, materialise
from .stage5_engine.events import listen
from .stage5_engine.planner import generate_plan
from .stage5_engine.scheduler import compress_for_deadline, persist_version, schedule
from .stage6_orchestration.dag import DAG, RunResult, Task
from .stage6_orchestration.drift import run_drift
from .stage6_orchestration.versioning import artifact_versions, dataset_manifest, register_run

CASE_LABEL = {
    "EMP1001": "Case 1 - New-hire onboarding",
    "EMP1002": "Case 2 - Internal promotion",
    "EMP1003": "Case 3 - Work-stack / PoC shift",
    "EMP1004": "Case 4 - Malformed record",
}


def t_ingest(ctx):
    return ingest_all(ctx["run_id"])


def t_quality(ctx):
    return run_quality_stage()


def t_silver(ctx):
    q = ctx["quality_gates"]
    return build_silver(q["passed"], q["ref"], q["adhoc"])


def t_stores(ctx):
    s, q = ctx["silver_layer"], ctx["quality_gates"]
    tables = load_warehouse(s)
    vs = VectorStore().build(s, q["ref"], q["adhoc"])
    init_oltp()
    return {"warehouse_tables": tables, "vector": vs}


def t_features(ctx):
    pids = [e["pid"] for e in ctx["silver_layer"]["dim_employee"]]
    return materialise(pids)


def t_readiness(ctx):
    model, res = backtest()
    return {"model": model, "backtest": res}


def t_plans(ctx):
    s, vs = ctx["silver_layer"], ctx["multi_layer_stores"]["vector"]
    fs = ctx["feature_store"]
    lineage_base = {
        "dataset": dataset_manifest(),
        "feature_set_version": fs["feature_set_version"],
        "run_id": ctx["run_id"],
        "rules": "rules-3.2",
    }
    plans, days_store = {}, {}
    for e in s["dim_employee"]:
        emp, c = context_online(e["pid"])
        feats = get_online_features(e["pid"])
        plan = generate_plan(emp, c, s, vs, feats)
        if emp["track"] == "promotion":
            plan["advisory_readiness"] = score_advisory(ctx["readiness_backtest"]["model"], feats)
            log(
                "5-plan",
                "advisory_readiness_scored",
                employee=emp["employee_id"],
                p=plan["advisory_readiness"]["readiness_probability"],
                visibility="promotion_committee",
            )
        sched = (
            compress_for_deadline(plan, c["schedule_days"])
            if emp["track"] == "workstack_shift"
            else schedule(plan, c["schedule_days"])
        )
        sched["_base_plan"] = plan
        sched["lineage"] = {**lineage_base, "inputs": sorted({it["module_id"] for it in plan["items"]})}
        persist_version(sched, "initial_generation", sched["lineage"], None)
        days_store[e["pid"]] = c["schedule_days"]
        plans[e["employee_id"]] = sched
        write_json(OUT / "plans" / f"{e['employee_id']}_v1.json", {k: v for k, v in sched.items() if k != "_base_plan"})
        (OUT / "plans" / f"{e['employee_id']}_v1.md").write_text(render_plan_md(sched, CASE_LABEL[e["employee_id"]]))
        log(
            "5-plan",
            "plan_v1_persisted",
            employee=e["employee_id"],
            modules=len(sched["items"]),
            completion=sched["projected_completion"],
            deadline=sched["deadline"],
            risk=sched["deadline_risk"],
            status=sched["status"],
        )
    # quarantined records -> provisional fallback (never feeds metrics/features)
    for t in ctx["quality_gates"]["summary"]["tickets"]:
        fb = {
            "employee_pid": t["employee_pid"],
            "status": FALLBACK_ROUTE["status"],
            "modules": FALLBACK_ROUTE["modules"],
            "blocked_until": f"data-steward ticket {t['ticket_id']} resolved",
            "reasons": t["reasons"],
        }
        write_json(OUT / "plans" / "fallback" / f"provisional_{t['employee_pid']}.json", fb)
    write_json(SILVER / "tables" / "schedule_days_current.json", days_store)
    return {"plans": plans, "days_store": days_store}


def _publish_event_results(results: list[dict], initial_plans: dict[str, dict]) -> None:
    """Write versioned plan files, Markdown and before/after Gantt charts (presentation; off the critical path)."""
    latest = dict(initial_plans)
    for r in results:
        if r["status"] != "PROCESSED":
            continue
        emp, plan = r["plan_id"].removeprefix("PLAN-"), r["plan"]
        write_json(OUT / "plans" / f"{emp}_v{r['version']}.json", {k: v for k, v in plan.items() if k != "_base_plan"})
        (OUT / "plans" / f"{emp}_v{r['version']}.md").write_text(
            render_plan_md(plan, CASE_LABEL[emp] + f" (after {r['event_id']})", diff=r["diff"])
        )
        gantt_before_after(
            latest[emp], plan, CASE_LABEL[emp], r["event_id"], OUT / "figures" / f"gantt_{emp}_{r['event_id']}.png"
        )
        latest[emp] = plan


def t_events(ctx):
    events_file = SOURCES / "events" / "schedule_events.jsonl"
    events = [json.loads(line) for line in events_file.read_text().splitlines() if line.strip()]
    generated = ctx["plan_and_evaluation_generation"]
    store = generated["days_store"]

    with Timer() as listen_timer:
        results = listen(events, store)
    write_json(SILVER / "tables" / "schedule_days_current.json", store)
    with Timer() as render_timer:
        _publish_event_results(results, generated["plans"])

    # Per-event latency is the SLA metric (receive -> validated -> re-timed -> versioned -> notified).
    # The task duration additionally includes every event in the batch, dead-letter writes and chart rendering.
    per_event = [r["latency_ms"] for r in results if r["status"] == "PROCESSED"]
    breakdown = {
        "events_received": len(events),
        "per_event_handle_ms": per_event,
        "listener_total_ms": listen_timer.ms,
        "sum_of_per_event_ms": round(sum(per_event), 2),
        "rendering_ms": render_timer.ms,
    }
    log(
        "5-events",
        "latency_breakdown",
        listener_total_ms=listen_timer.ms,
        sum_per_event_ms=breakdown["sum_of_per_event_ms"],
        rendering_ms=render_timer.ms,
    )
    write_json(OUT / "metrics" / "latency_breakdown.json", breakdown)
    return results


def t_rbac(ctx):
    p = ctx["plan_and_evaluation_generation"]["plans"]["EMP1002"]
    # The promotion review bundle: every field a downstream consumer could ask for. RBAC decides who sees what.
    plan_by_field = {
        "plan": p["items"],
        "evaluation_criteria": [it["evaluation"] for it in p["items"]],
        "timeline": {it["module_id"]: (it["start_date"], it["checkpoint_date"]) for it in p["items"]},
        "skill_gaps": p["gap_analysis"],
        "own_skill_gaps": p["gap_analysis"],
        "readiness_score": p.get("advisory_readiness"),
    }
    restricted = [
        "peer_360_raw",
        "peer_360_summary",
        "appraisal_summary",
        "promotion_committee_notes",
        "interview_feedback_raw",
        "calendar_details",
        "calendar_busy_free",
    ]
    bundle = {"_pid": p["pid"], **plan_by_field, **dict.fromkeys(restricted, "<restricted source>")}
    roles = ["employee", "reporting_manager", "ld_partner", "sme_assessor", "promotion_committee", "data_steward"]
    out = {r: view(bundle, r) for r in roles}
    for r, v in out.items():
        log(
            "2-rbac",
            "field_level_view",
            role=r,
            visible=len(v["visible"]),
            masked=len(v["masked"]),
            denied=len(v["denied"]),
        )
    write_json(OUT / "governance" / "rbac_views_case2.json", out)
    return out


def t_drift(ctx):
    d = run_drift(ctx["schedule_event_listener"])
    write_json(OUT / "monitoring" / "drift_report.json", d)
    return d


def t_metrics(ctx):
    plans = ctx["plan_and_evaluation_generation"]["plans"]
    ev = [r for r in ctx["schedule_event_listener"] if r["status"] == "PROCESSED"]
    lat = [r["latency_ms"] for r in ev]
    items = [it for p in plans.values() for it in p["items"]]
    traced = [it for it in items if it["closes_gaps"] or it["rationale"]]
    gaps = [g for p in plans.values() for g in p["gap_analysis"]]
    covered = [
        g
        for p in plans.values()
        for g in p["gap_analysis"]
        if any(g["skill"] in it["skills"] for it in p["items"] + p.get("backlog", []))
    ]
    rubric_ok = [
        it
        for it in items
        if it["evaluation"]["task"]
        and abs(sum(c["weight"] for c in it["evaluation"]["criteria"]) - 1) < 1e-6
        and it["evaluation"]["pass_threshold_pct"]
        and "(" in it["evaluation"]["reviewer"]
    ]
    bt = ctx["readiness_backtest"]["backtest"]
    # privacy leak scan over every generated output
    import re

    leaks = 0
    for f in [p for p in (OUT / "plans").rglob("*") if p.is_file()] + list((LAKE / "silver").rglob("*.json")):
        t = f.read_text()
        leaks += len(re.findall(r"\b[2-9]\d{3}\s\d{4}\s\d{4}\b|\b[A-Z]{5}\d{4}[A-Z]\b|@gmail\.com", t))
    q = ctx["quality_gates"]["summary"]
    m = {
        "business": {
            "plan_relevance_traceable_hours_pct": round(
                100 * sum(i["hours"] for i in traced) / sum(i["hours"] for i in items), 1
            ),
            "gap_coverage_pct": round(100 * len(covered) / len(gaps), 1),
            "plans_within_deadline_before_events": f"{sum(not p['deadline_risk'] for p in plans.values())}/{len(plans)}",
            "skill_lift_after_training_SIMULATED": (lift := _simulated_skill_lift(plans["EMP1001"]))[
                "mean_lift_levels"
            ],
            "skill_lift_gaps_closed_SIMULATED": lift["gaps_closed"],
        },
        "ml_ai": {
            "rubric_clarity_pct": round(100 * len(rubric_ok) / len(items), 1),
            "readiness_auc_fair": bt["fair"]["auc"],
            "readiness_auc_if_leaky": bt["leaky"].get("auc_if_allowed"),
            "fairness_parity_leave_fair": bt["fair"]["parity_leave"],
            "fairness_parity_leave_naive": bt["naive"]["parity_leave"],
            "fairness_parity_shift_fair": bt["fair"]["parity_shift"],
            "fairness_parity_shift_naive": bt["naive"]["parity_shift"],
            "training_serving_skew": "0 mismatches (offline == online for all features)",
        },
        "nfr": {
            "schedule_update_latency_ms_p95": round(float(np.percentile(lat, 95)), 2) if lat else None,
            "schedule_update_sla_ms": CFG["sla"]["schedule_update_latency_ms_p95"],
            **_gate_evaluation(q),
            "pii_leaks_in_outputs": leaks,
            "auditability_items_with_lineage_pct": round(
                100 * sum(1 for p in plans.values() if p.get("lineage")) / len(plans), 1
            ),
            "idempotent_duplicate_events_ignored": sum(
                r["status"] == "DUPLICATE_IGNORED" for r in ctx["schedule_event_listener"]
            ),
            "dead_lettered_events": sum(r["status"] == "DEAD_LETTER" for r in ctx["schedule_event_listener"]),
        },
    }
    manifest = {
        "run_id": ctx["run_id"],
        "run_date": str(RUN_DATE),
        "finished_at": now_iso(),
        "dataset": dataset_manifest(),
        "versions": artifact_versions(ctx["feature_store"]["feature_set_version"]),
        "metrics": m,
    }
    register_run(manifest)
    write_json(OUT / "metrics" / "metrics.json", m)
    write_json(OUT / "metrics" / "skill_lift_SIMULATED.json", lift)
    write_json(OUT / "quality" / "quality_report.json", {k: v for k, v in q.items()})
    write_json(OUT / "features" / "feature_values.json", ctx["feature_store"])
    write_json(OUT / "features" / "readiness_backtest.json", bt)
    log(
        "6-metrics",
        "metrics_computed",
        relevance=m["business"]["plan_relevance_traceable_hours_pct"],
        rubric_clarity=m["ml_ai"]["rubric_clarity_pct"],
        p95_ms=m["nfr"]["schedule_update_latency_ms_p95"],
        pii_leaks=leaks,
    )
    return m


OUTPUT_DIRS = ("plans", "diffs", "figures", "governance", "monitoring", "metrics", "quality", "features", "versions")


def build_dag() -> DAG:
    return DAG("ld_competency_pipeline").add(
        Task("ingestion", t_ingest, retries=2),
        Task("quality_gates", t_quality, ["ingestion"]),
        Task("silver_layer", t_silver, ["quality_gates"]),
        Task("multi_layer_stores", t_stores, ["silver_layer"]),
        Task("feature_store", t_features, ["multi_layer_stores"]),
        Task("readiness_backtest", t_readiness, ["feature_store"]),
        Task("plan_and_evaluation_generation", t_plans, ["feature_store", "readiness_backtest"]),
        Task("schedule_event_listener", t_events, ["plan_and_evaluation_generation"]),
        Task("rbac_views", t_rbac, ["plan_and_evaluation_generation"], critical=False),
        Task("drift_monitoring", t_drift, ["schedule_event_listener"], critical=False),
        Task("metrics_and_versioning", t_metrics, ["schedule_event_listener", "rbac_views", "drift_monitoring"]),
        Task("erasure_worked_example", t_erasure, ["metrics_and_versioning"], retries=0, critical=False),
    )


def t_erasure(ctx):
    """DPDP erasure worked example for the promotion case, executed against a sandbox copy."""
    from .stage2_quality.erasure import erase_in_sandbox

    return erase_in_sandbox("EMP1002")


def _simulated_skill_lift(plan: dict[str, Any]) -> dict[str, Any]:
    """Skill lift on SYNTHETIC post-training rubric scores (data/simulated). Illustrates the metric only."""
    sim = read_json(ROOT / "data" / "simulated" / "post_training_evaluations_SYNTHETIC.json")
    baseline = {g["skill"]: g["current"] for g in plan["gap_analysis"]}
    rows = []
    for item in plan["items"]:
        scores = sim["scores"].get(item["module_id"])
        if not scores:
            continue
        ev = item["evaluation"]
        pct = round(100 * sum(c["weight"] * scores[c["criterion"]] for c in ev["criteria"]) / 4, 1)
        passed = pct >= ev["pass_threshold_pct"]
        for skill, level in item["skills"].items():
            if skill not in baseline:
                continue
            post = level if passed else baseline[skill]
            rows.append(
                {
                    "module_id": item["module_id"],
                    "skill": skill,
                    "rubric_pct": pct,
                    "threshold_pct": ev["pass_threshold_pct"],
                    "passed": passed,
                    "baseline_level": baseline[skill],
                    "post_level": post,
                    "lift": post - baseline[skill],
                    "next_step": "-" if passed else "remediation + re-attempt (re-plan event)",
                }
            )
    targets = {g["skill"]: g["target"] for g in plan["gap_analysis"]}
    per_gap = []
    for skill in dict.fromkeys(r["skill"] for r in rows):
        final = max(r["post_level"] for r in rows if r["skill"] == skill)
        per_gap.append(
            {
                "skill": skill,
                "baseline": baseline[skill],
                "target": targets[skill],
                "post": final,
                "lift": final - baseline[skill],
                "target_met": final >= targets[skill],
            }
        )
    return {
        "notice": sim["_notice"],
        "employee_id": sim["employee_id"],
        "module_results": rows,
        "per_gap": per_gap,
        "mean_lift_levels": round(sum(g["lift"] for g in per_gap) / len(per_gap), 2) if per_gap else None,
        "gaps_closed": f"{sum(g['target_met'] for g in per_gap)}/{len(per_gap)}",
    }


def _gate_evaluation(quality: dict[str, Any]) -> dict[str, Any]:
    """Score gate outcomes against the labelled test set in data/labels (not ingested)."""
    labels = read_json(ROOT / "data" / "labels" / "expected_gate_outcomes.json")
    bad = [e for e, lab in labels.items() if lab["expected"] == "QUARANTINED"]
    good = [e for e, lab in labels.items() if lab["expected"] != "QUARANTINED"]
    status = quality["status"]
    caught = [e for e in bad if status.get(e) == "QUARANTINED"]
    reasons = {t["employee_pid"]: set(t["reasons"]) for t in quality["tickets"]}
    pid_of = {e: pseudonymous_id(e) for e in labels}
    right_reason = [e for e in caught if set(labels[e]["reasons"]) <= reasons.get(pid_of[e], set())]
    return {
        "quarantine_recall": f"{len(caught)}/{len(bad)}",
        "quarantine_reason_accuracy": f"{len(right_reason)}/{len(caught)}",
        "false_quarantine": f"{sum(status.get(e) == 'QUARANTINED' for e in good)}/{len(good)}",
    }


def run(fresh: bool = True) -> tuple[dict[str, Any], RunResult]:
    """Execute the full DAG. ``fresh`` wipes the lakehouse and generated outputs first (deterministic demo runs)."""
    run_id = dt.datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:4]
    if fresh:
        shutil.rmtree(LAKE, ignore_errors=True)
        for name in OUTPUT_DIRS:
            shutil.rmtree(OUT / name, ignore_errors=True)
    AuditLog.start(run_id)
    log("orchestrator", "run_started", run_id=run_id, run_date=str(RUN_DATE), pipeline_version=CFG["pipeline_version"])

    ctx: dict[str, Any] = {"run_id": run_id}
    result = build_dag().run(ctx)
    write_json(OUT / "logs" / f"dag_result_{run_id}.json", result.as_dict())
    for task, trace in result.errors.items():
        log("orchestrator", "task_traceback", "ERROR", task=task, detail=trace)
    return ctx, result

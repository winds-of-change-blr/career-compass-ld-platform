"""Stage 2 - Data profiling, quality gates, privacy scrubbing, quarantine & fallback routing.

Gate severities:
  HARD  -> record is QUARANTINED; it never reaches the feature store, plans or metrics. A fallback route is applied.
  SOFT  -> auto-remediated (mask / reconcile / upgrade) and passed with a warning + audit entry.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict

from ..common import CFG, QUARANTINE, RUN_DATE, SILVER, log, now_iso, sha256_obj, write_json
from ..parsers import extract_years, parse_csv
from ..stage1_ingestion.ingest import load_bronze
from .pii import SENSITIVE_KINDS, pseudonymous_id, scrub

STAGE = "2-quality"
QG = CFG["quality_gates"]

REQUIRED = {
    "common": [
        "employee_id",
        "full_name",
        "track",
        "current_role",
        "jd_id",
        "jd_version",
        "date_of_joining",
        "manager_id",
        "consent",
    ],
    "onboarding": ["probation_checkpoint"],
    "promotion": ["target_role", "target_jd_id", "target_jd_version", "nomination_date", "promotion_panel_date"],
    "workstack_shift": ["assignment_id"],
}
REQUIRED_DOCS = {
    "onboarding": ["resume", "interview"],
    "promotion": ["resume", "appraisals", "feedback_360"],
    "workstack_shift": ["resume", "brief"],
}


def _prov(b):
    return {
        "bronze_id": b["bronze_id"],
        "source_system": b["source_system"],
        "source_uri": b["source_uri"],
        "content_hash": b["content_hash"],
        "ingested_at": b["ingested_at"],
    }


def assemble() -> tuple[list[dict], dict, dict]:
    """Assemble per-employee dossiers + reference data (JDs, catalog) from the Bronze layer."""
    bronze = load_bronze()
    by_uri = {b["source_uri"]: b for b in bronze}
    master = by_uri["hrms/employee_master.json"]
    jds = {
        (b["payload_json"]["jd_id"], b["payload_json"]["version"]): {**b["payload_json"], "_prov": _prov(b)}
        for b in bronze
        if b["category"] == "role_profiles"
    }
    ref = {
        "jds": jds,
        "modules": by_uri["catalog/modules.json"]["payload_json"],
        "rubrics": by_uri["catalog/rubric_templates.json"]["payload_json"],
        "smes": by_uri["catalog/sme_directory.json"]["payload_json"],
        "_prov": {k: _prov(by_uri[k]) for k in ["catalog/modules.json", "catalog/rubric_templates.json"]},
    }
    sched = {
        "leave": (parse_csv(by_uri["hrms/leave_feed.csv"]["payload_text"]), _prov(by_uri["hrms/leave_feed.csv"])),
        "shift": (parse_csv(by_uri["hrms/shift_roster.csv"]["payload_text"]), _prov(by_uri["hrms/shift_roster.csv"])),
        "calendar": (
            parse_csv(by_uri["calendars/work_calendar.csv"]["payload_text"]),
            _prov(by_uri["calendars/work_calendar.csv"]),
        ),
    }
    adhoc = [b for b in bronze if b["category"] == "adhoc_documents"]
    dossiers = []
    for emp in master["payload_json"]:
        eid = emp["employee_id"]
        d = {"employee_id": eid, "profile": dict(emp), "docs": {}, "provenance": {"profile": _prov(master)}}
        d["pre_landing_findings"] = [
            {k: v for k, v in f.items() if k != "owner"}
            for b in bronze
            for f in b.get("pre_landing_redactions", [])
            if f.get("owner") == eid
        ]
        for b in bronze:
            uri = b["source_uri"]
            if eid not in uri:
                continue
            kind = uri.split("/")[0]
            key = {
                "resumes": "resume",
                "interview_feedback": "interview",
                "week1_notes": "week1",
                "appraisals": "appraisals",
                "feedback_360": "feedback_360",
                "project_history": "projects",
            }.get(kind)
            if key:
                d["docs"][key] = b["payload_json"] if b["payload_json"] is not None else b["payload_text"]
                d["provenance"][key] = _prov(b)
        if emp.get("assignment_id"):
            brief_env = by_uri.get(f"assignment_briefs/{emp['assignment_id']}.md")
            if brief_env:
                d["docs"]["brief"] = brief_env["payload_text"]
                d["provenance"]["brief"] = _prov(brief_env)
        team_key = f"team:{emp.get('team')}"
        d["schedule"] = {
            "leave": [r for r in sched["leave"][0] if r["employee_id"] == eid],
            "shift": [r for r in sched["shift"][0] if r["employee_id"] == eid],
            "calendar": [r for r in sched["calendar"][0] if r["employee_or_team"] in (eid, team_key)],
        }
        d["provenance"].update({f"schedule_{k}": v[1] for k, v in sched.items()})
        d["adhoc_refs"] = [_prov(b) for b in adhoc]
        dossiers.append(d)
    return dossiers, ref, {"adhoc": adhoc}


class GateRun:
    def __init__(self, d):
        self.d, self.results = d, []

    def add(self, gate, ok, severity="HARD", detail="", remediation=None):
        self.results.append(
            {"gate": gate, "passed": ok, "severity": severity, "detail": detail, "remediation": remediation}
        )
        lvl = "INFO" if ok else ("ERROR" if severity == "HARD" else "WARN")
        log(STAGE, f"{gate}:{'PASS' if ok else severity}", lvl, employee=self.d["employee_id"], detail=detail[:90])


def run_record_gates(d: dict, ref: dict) -> dict:
    g, p = GateRun(d), d["profile"]
    track = p.get("track")
    # G01 schema / mandatory fields
    missing = [f for f in REQUIRED["common"] + REQUIRED.get(track, []) if p.get(f) in (None, "", [])]
    g.add(
        "G01_mandatory_fields", not missing, detail=f"missing={missing}" if missing else "all mandatory fields present"
    )
    # G02 schema types
    type_err = []
    if not isinstance(p.get("years_experience_declared"), (int, float)):
        type_err.append("years_experience_declared")
    if track not in ("onboarding", "promotion", "workstack_shift"):
        type_err.append("track")
    g.add(
        "G02_schema_types", not type_err, detail=f"type_errors={type_err}" if type_err else "schema hrms_employee_v1 ok"
    )
    # G03 required documents
    miss_docs = [k for k in REQUIRED_DOCS.get(track, []) if k not in d["docs"]]
    g.add(
        "G03_required_documents",
        not miss_docs,
        detail=f"missing_docs={miss_docs}" if miss_docs else "required documents present",
    )
    # G04 JD version validity / currency
    jd_key = (p.get("jd_id"), p.get("jd_version"))
    active = {k[0]: v for k, v in ref["jds"].items() if v["status"] == "active"}
    if p.get("jd_version") is None:
        g.add("G04_jd_version", False, detail=f"jd_version missing for {p.get('jd_id')} - cannot resolve requirements")
    elif jd_key not in ref["jds"]:
        g.add("G04_jd_version", False, detail=f"unknown JD {jd_key}")
    elif ref["jds"][jd_key]["status"] != "active":
        new = active[p["jd_id"]]
        old_sk = {r["skill"] for r in ref["jds"][jd_key]["requirements"]}
        new_sk = {r["skill"] for r in new["requirements"]}
        g.add(
            "G04_jd_version",
            False,
            "SOFT",
            detail=f"{p['jd_id']} v{p['jd_version']} superseded -> reconciled to v{new['version']}",
            remediation={
                "action": QG["superseded_jd_policy"],
                "from": p["jd_version"],
                "to": new["version"],
                "added_skills": sorted(new_sk - old_sk),
                "removed_skills": sorted(old_sk - new_sk),
            },
        )
        p["jd_version_original"], p["jd_version"] = p["jd_version"], new["version"]
    else:
        g.add("G04_jd_version", True, detail=f"{p['jd_id']} v{p['jd_version']} active")
    if track == "promotion":
        tk = (p.get("target_jd_id"), p.get("target_jd_version"))
        ok = tk in ref["jds"] and ref["jds"][tk]["status"] == "active" and "competency_matrix" in ref["jds"][tk]
        g.add(
            "G04b_target_jd_competency_matrix",
            ok,
            detail=f"target {tk} {'active with competency matrix' if ok else 'invalid'}",
        )
    # G05 contradictory fields: declared vs resume-derived experience
    resume = d["docs"].get("resume") or ""
    derived = extract_years(resume)
    declared = p.get("years_experience_declared")
    if derived is not None and isinstance(declared, (int, float)):
        diff = abs(derived - declared)
        g.add(
            "G05_experience_consistency",
            diff <= QG["experience_mismatch_years"],
            detail=f"declared={declared} resume_derived={derived} diff={diff}",
        )
    # G06 sharp feedback conflicts (same skill rated far apart / hire vs no-hire)
    inter = d["docs"].get("interview")
    if isinstance(inter, dict):
        ratings, recs = defaultdict(list), set()
        for pan in inter["panel"]:
            recs.add(pan["recommendation"])
            for pos in pan["positives"]:
                ratings[pos["skill"]].append(pos["rating"])
            for imp in pan["improvements"]:
                if imp["severity"] == "high":
                    ratings[imp["skill"]].append(1)
        conflicts = {s: r for s, r in ratings.items() if max(r) - min(r) >= QG["feedback_conflict_spread"]}
        polar = {"strong_hire", "no_hire"} <= recs or {"hire", "no_hire"} <= recs
        g.add(
            "G06_feedback_conflict",
            not conflicts and not polar,
            detail=f"conflicts={conflicts} polar_recommendations={polar}"
            if (conflicts or polar)
            else "panel feedback consistent",
        )
        if inter.get("jd_ref", {}).get("version") is None and track == "onboarding":
            g.add("G06b_feedback_jd_reference", False, "SOFT", detail="interview scorecard has no JD version reference")
    # G07 schedule feeds present
    has_sched = bool(d["schedule"]["shift"])
    g.add(
        "G07_schedule_feed_present",
        has_sched,
        detail="shift roster present" if has_sched else "no HRMS shift/roster record - capacity cannot be computed",
    )
    # G08 DPDP consent / purpose
    c = p.get("consent") or {}
    g.add(
        "G08_dpdp_consent_purpose",
        c.get("purpose") == QG["require_consent_purpose"],
        detail=f"purpose={c.get('purpose')} notice={c.get('notice_version')}",
    )
    # G09 date sanity
    doj = p.get("date_of_joining")
    ok = doj is not None and dt.date.fromisoformat(doj) <= RUN_DATE
    g.add("G09_date_sanity", ok, detail=f"date_of_joining={doj} run_date={RUN_DATE}")
    # G10 PII: masking happened before Bronze landing; here we (a) surface those value-free findings and raise the
    # DPDP over-collection alert, and (b) re-scan as defence in depth - any residual PII is a HARD failure.
    landed = d.get("pre_landing_findings", [])
    residual = []
    for k in ("resume", "week1", "brief"):
        if isinstance(d["docs"].get(k), str):
            _, found = scrub(d["docs"][k], d["employee_id"])
            residual += [{**x, "doc": k} for x in found]
    for k in ("email", "phone"):
        if p.get(k):
            _, found = scrub(p[k], d["employee_id"])
            residual += [{**x, "doc": "profile"} for x in found]
    g.add("G10b_no_residual_pii", not residual, detail=f"{len(residual)} residual PII entities after landing filter")
    severe = [f for f in landed if f["type"] in SENSITIVE_KINDS]
    g.add(
        "G10_pii_minimised_at_landing",
        not severe,
        "SOFT",
        detail=f"{len(landed)} PII entities masked before Bronze; {len(severe)} over-collected/sensitive dropped",
        remediation={"findings": landed, "dpdp_overcollection_alert": bool(severe)},
    )
    # G11 provenance completeness
    prov_ok = all("content_hash" in v for v in d["provenance"].values())
    g.add("G11_provenance_complete", prov_ok, detail=f"{len(d['provenance'])} sources with content hashes")

    hard_fail = [r for r in g.results if not r["passed"] and r["severity"] == "HARD"]
    soft = [r for r in g.results if not r["passed"] and r["severity"] == "SOFT"]
    status = "QUARANTINED" if hard_fail else ("PASS_WITH_WARNINGS" if soft else "PASS")
    d["pid"] = pseudonymous_id(d["employee_id"])
    d["gate_results"], d["gate_status"] = g.results, status
    d["quality_reasons"] = [r["gate"] for r in hard_fail]
    return d


def validate_catalog(ref: dict) -> dict:
    mods, rubrics = ref["modules"], ref["rubrics"]
    active_rb = {r["rubric_id"]: r for r in rubrics if r["status"] == "active"}
    ids = {m["module_id"] for m in mods}
    upgraded, bad = [], []
    for m in mods:
        req = [
            "module_id",
            "title",
            "skills",
            "hours",
            "prerequisites",
            "rubric_template",
            "reviewer_role",
            "evaluation_task",
        ]
        if any(m.get(k) in (None, "") for k in req) or m["hours"] <= 0:
            bad.append(m["module_id"])
            continue
        if any(pq not in ids for pq in m["prerequisites"]):
            bad.append(m["module_id"])
            continue
        cur = active_rb.get(m["rubric_template"])
        if cur and m["rubric_version"] != cur["version"]:
            upgraded.append(
                {
                    "module": m["module_id"],
                    "rubric": m["rubric_template"],
                    "from": m["rubric_version"],
                    "to": cur["version"],
                }
            )
            m["rubric_version"] = cur["version"]
    # prerequisite cycle detection (DFS)
    graph = {m["module_id"]: m["prerequisites"] for m in mods}
    state, cyc = {}, []

    def dfs(n):
        state[n] = 1
        for q in graph.get(n, []):
            if state.get(q) == 1:
                cyc.append((n, q))
            elif q not in state:
                dfs(q)
        state[n] = 2

    for n in graph:
        if n not in state:
            dfs(n)
    for u in upgraded:
        log(
            STAGE,
            "C02_rubric_version:SOFT",
            "WARN",
            module=u["module"],
            detail=f"{u['rubric']} v{u['from']} superseded -> auto-upgraded to v{u['to']}",
        )
    log(
        STAGE,
        "C01_catalog_schema:" + ("PASS" if not bad else "HARD"),
        "INFO" if not bad else "ERROR",
        modules=len(mods),
        invalid=len(bad),
    )
    log(
        STAGE,
        "C03_prereq_dag_acyclic:" + ("PASS" if not cyc else "HARD"),
        "INFO" if not cyc else "ERROR",
        cycles=len(cyc),
    )
    ref["modules"] = [m for m in mods if m["module_id"] not in bad]
    ref["rubrics_active"] = active_rb
    return {"invalid_modules": bad, "rubric_upgrades": upgraded, "prereq_cycles": cyc}


FALLBACK_ROUTE = {
    "route": "provisional_generic_starter_pack",
    "modules": ["M-ENG-105", "M-DOM-120", "M-OPS-150"],
    "status": "PROVISIONAL - excluded from metrics, feature store and model training",
    "steward_ticket": True,
}


def quarantine(d: dict) -> dict:
    """Write the (already masked) record + reason codes to quarantine and open a data-steward ticket."""
    ticket = {
        "ticket_id": f"DQ-{sha256_obj([d['employee_id'], d['quality_reasons']])[:8].upper()}",
        "employee_pid": d["pid"],
        "reasons": d["quality_reasons"],
        "failed_gates": [r for r in d["gate_results"] if not r["passed"]],
        "assigned_to": "data_steward (HR Ops)",
        "sla_hours": 48,
        "opened_at": now_iso(),
        "fallback": FALLBACK_ROUTE,
        "provenance": d["provenance"],
    }
    write_json(
        QUARANTINE / f"{d['pid']}.json",
        {"record_masked": {k: d[k] for k in ("pid", "profile", "docs")}, "ticket": ticket},
    )
    log(
        STAGE,
        "record_quarantined",
        "ERROR",
        employee=d["employee_id"],
        ticket=ticket["ticket_id"],
        reasons=",".join(d["quality_reasons"]),
    )
    log(STAGE, "fallback_route_applied", "WARN", employee=d["employee_id"], route=FALLBACK_ROUTE["route"])
    return ticket


def run_quality_stage() -> dict:
    dossiers, ref, extra = assemble()
    cat = validate_catalog(ref)
    passed, tickets = [], []
    for d in dossiers:
        log(
            STAGE,
            "profiling_record",
            employee=d["employee_id"],
            track=d["profile"].get("track"),
            docs=",".join(sorted(d["docs"])),
        )
        run_record_gates(d, ref)
        if d["gate_status"] == "QUARANTINED":
            tickets.append(quarantine(d))
        else:
            passed.append(d)
            write_json(SILVER / "dossiers" / f"{d['pid']}.json", d)
            log(STAGE, f"record_{d['gate_status'].lower()}", employee=d["employee_id"], pid=d["pid"])
    # Ad hoc docs were minimised at landing; re-scan before they can reach the vector store (defence in depth).
    adhoc_clean = []
    for b in extra["adhoc"]:
        txt, residual = scrub(b["payload_text"], "adhoc")
        masked = len(b.get("pre_landing_redactions", []))
        adhoc_clean.append({"doc_id": b["source_uri"], "text": txt, "provenance": _prov(b), "pii_masked": masked})
        if residual:
            log(STAGE, "G10b_no_residual_pii:HARD", "ERROR", doc=b["source_uri"], residual=len(residual))
        elif masked:
            log(
                STAGE,
                "G10_pii_minimised_at_landing:SOFT",
                "WARN",
                doc=b["source_uri"],
                detail=f"{masked} PII entities masked before Bronze",
            )
    summary = {
        "records": len(dossiers),
        "passed": len(passed),
        "quarantined": len(tickets),
        "gate_matrix": {
            d["employee_id"]: {r["gate"]: ("PASS" if r["passed"] else r["severity"]) for r in d["gate_results"]}
            for d in dossiers
        },
        "status": {d["employee_id"]: d["gate_status"] for d in dossiers},
        "catalog": cat,
        "tickets": tickets,
    }
    write_json(SILVER / "_quality_report.json", summary)
    return {"passed": passed, "ref": ref, "adhoc": adhoc_clean, "summary": summary, "all": dossiers}

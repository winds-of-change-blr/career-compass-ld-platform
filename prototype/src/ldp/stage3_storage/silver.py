"""Stage 3a - Bronze -> Silver: parse, normalise, reconcile, attach provenance.

Key responsibilities
  * skill evidence extraction from resumes / scorecards / appraisals with evidence spans
  * Week-1 "unsaid" expectation parsing + reconciliation against the active JD (IN_JD / NOT_IN_JD / UNMAPPED)
  * short-notice PoC briefs + adhoc docs (KT, transcripts, meeting notes) reconciled against the current assignment
  * per-day schedule calendar (holidays, leave, team load windows, shift realignment)
Every Silver row carries `prov_bronze_id` (+ line/snippet where applicable) back to the immutable Bronze envelope.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from ..common import CFG, RUN_DATE, SILVER, log, write_json
from ..parsers import EXTRACTOR, classify_unsaid, parse_front_matter, split_items

STAGE = "3-silver"
RATING_TO_LEVEL = {5: 3, 4: 3, 3: 2, 2: 1, 1: 1}
SEVERITY_CAP = {"high": 1, "medium": 1, "low": 2}


def feature_as_of(p: dict) -> str:
    """Point-in-time cut-off per track (prevents leakage of post-cut-off facts)."""
    if p["track"] == "promotion":
        return p["nomination_date"]  # promotion sweep features frozen at nomination cut-off
    return RUN_DATE.isoformat()


def build_skill_evidence(d: dict) -> tuple[list, list]:
    p, pid, prov = d["profile"], d["pid"], d["provenance"]
    as_of = feature_as_of(p)
    ev, improvements = [], []
    for skill, h in EXTRACTOR.resume_evidence(d["docs"].get("resume", "")).items():
        ev.append(
            {
                "pid": pid,
                "skill": skill,
                "level": h["level"],
                "rating": None,
                "source": "resume",
                "event_time": p["date_of_joining"],
                "evidence": f"L{h['line']}: {h['snippet']}",
                "prov_bronze_id": prov["resume"]["bronze_id"],
            }
        )
    inter = d["docs"].get("interview")
    if isinstance(inter, dict):
        for pan in inter["panel"]:
            for pos in pan["positives"]:
                ev.append(
                    {
                        "pid": pid,
                        "skill": pos["skill"],
                        "level": RATING_TO_LEVEL[pos["rating"]],
                        "rating": pos["rating"],
                        "source": "interview",
                        "event_time": inter["event_time"][:10],
                        "evidence": f"{pan['panelist']}: {pos['note']}",
                        "prov_bronze_id": prov["interview"]["bronze_id"],
                    }
                )
            for imp in pan["improvements"]:
                improvements.append(
                    {
                        "pid": pid,
                        "skill": imp["skill"],
                        "severity": imp["severity"],
                        "source": "interview",
                        "event_time": inter["event_time"][:10],
                        "note": imp["note"],
                        "prov_bronze_id": prov["interview"]["bronze_id"],
                    }
                )
    apps = d["docs"].get("appraisals")
    if isinstance(apps, dict):
        for c in apps["cycles"]:
            if c["finalised_at"] > as_of:
                log(
                    STAGE,
                    "point_in_time_excluded",
                    "WARN",
                    employee=d["employee_id"],
                    record=c["cycle"],
                    detail=f"finalised {c['finalised_at']} > as_of {as_of} (leakage guard)",
                )
                continue
            for skill, lvl in c["competencies"].items():
                ev.append(
                    {
                        "pid": pid,
                        "skill": skill,
                        "level": lvl,
                        "rating": None,
                        "source": "appraisal",
                        "event_time": c["finalised_at"],
                        "evidence": f"{c['cycle']} competency rating",
                        "prov_bronze_id": prov["appraisals"]["bronze_id"],
                    }
                )
    fb = d["docs"].get("feedback_360")
    if isinstance(fb, dict) and fb["collected_at"][:10] <= as_of:
        for r in fb["responses"]:
            for imp in r["improvements"]:
                improvements.append(
                    {
                        "pid": pid,
                        "skill": imp["skill"],
                        "severity": imp["severity"],
                        "source": f"360:{r['rater_role']}",
                        "event_time": fb["collected_at"][:10],
                        "note": imp["note"],
                        "prov_bronze_id": prov["feedback_360"]["bronze_id"],
                    }
                )
    return ev, improvements


def resolve_levels(ev: list, improvements: list, as_of: str) -> dict:
    """Current evidenced level per skill: latest authoritative source wins (appraisal > interview > resume), capped by gaps."""
    rank = {"resume": 1, "interview": 2, "appraisal": 3}
    cur: dict[str, dict[str, Any]] = {}
    for e in sorted(ev, key=lambda x: (x["event_time"], rank[x["source"]])):
        if e["event_time"] > as_of:
            continue
        s = e["skill"]
        if (
            s not in cur
            or rank[e["source"]] > rank[cur[s]["source"]]
            or (rank[e["source"]] == rank[cur[s]["source"]] and e["level"] > cur[s]["level"])
        ):
            cur[s] = {"level": e["level"], "source": e["source"]}
    for imp in improvements:
        if imp["source"] == "interview":
            cap = SEVERITY_CAP[imp["severity"]]
            if imp["skill"] in cur:
                cur[imp["skill"]]["level"] = min(cur[imp["skill"]]["level"], cap)
            else:
                cur[imp["skill"]] = {"level": min(cap, 1), "source": "interview_gap"}
    return {k: v["level"] for k, v in cur.items()}


def parse_unsaid(d: dict, jd: dict) -> list:
    if "week1" not in d["docs"]:
        return []
    meta, body = parse_front_matter(d["docs"]["week1"])
    jd_skills = {r["skill"] for r in jd["requirements"]}
    rows = []
    for ln, text in split_items(body):
        if "REDACTED" in text and len(text) < 45:
            continue
        skills = sorted({h["skill"] for h in EXTRACTOR.find(text)})
        in_jd = [s for s in skills if s in jd_skills]
        out_jd = [s for s in skills if s not in jd_skills]
        status = "NOT_IN_JD_DELTA" if out_jd else ("IN_JD_REINFORCES" if in_jd else "UNMAPPED_SEMANTIC")
        rows.append(
            {
                "pid": d["pid"],
                "item_no": ln,
                "text": text,
                "category": classify_unsaid(text),
                "skills": skills,
                "in_jd_skills": in_jd,
                "delta_skills": out_jd,
                "reconciliation": status,
                "author_role": meta.get("author_role"),
                "captured_at": str(meta.get("captured_at")),
                "prov_bronze_id": d["provenance"]["week1"]["bronze_id"],
                "prov_line": ln,
            }
        )
    return rows


def parse_brief(d: dict) -> dict | None:
    if "brief" not in d["docs"]:
        return None
    meta, body = parse_front_matter(d["docs"]["brief"])
    return {
        "pid": d["pid"],
        "assignment_id": meta["assignment_id"],
        "title": meta["title"],
        "type": meta["type"],
        "start_date": str(meta["start_date"]),
        "demo_date": str(meta["demo_date"]),
        "poc_lead": meta["poc_lead"],
        "must": meta["target_stack_must"],
        "nice": meta["target_stack_nice"],
        "text": body,
        "prov_bronze_id": d["provenance"]["brief"]["bronze_id"],
    }


def reconcile_adhoc(adhoc: list, d: dict, brief: dict | None, jd: dict) -> list:
    """Link adhoc docs to the employee/assignment by entity mention and reconcile the skills they imply."""
    p = d["profile"]
    first = p["full_name"].split()[0].lower()
    keys = {first, (p.get("assignment_id") or "").lower(), (p.get("team") or "").lower()}
    keys |= {"settlement batch"} if p.get("team") == "data-platform" else set()
    out = []
    for doc in adhoc:
        t = doc["text"].lower()
        if not any(k and k in t for k in keys):
            continue
        skills = sorted({h["skill"] for h in EXTRACTOR.find(doc["text"])})
        recs = []
        for s in skills:
            if brief and s in brief["must"]:
                recs.append({"skill": s, "status": "CONFIRMS_ASSIGNMENT_MUST"})
            elif brief and s in brief["nice"]:
                recs.append({"skill": s, "status": "ESCALATE_NICE_TO_MUST"})
            elif s in {r["skill"] for r in jd["requirements"]}:
                recs.append({"skill": s, "status": "REINFORCES_JD"})
            else:
                recs.append({"skill": s, "status": "NEW_SIGNAL_NOT_IN_JD"})
        out.append(
            {
                "pid": d["pid"],
                "doc_id": doc["doc_id"],
                "linked_by": [k for k in keys if k and k in t],
                "reconciliation": recs,
                "prov_bronze_id": doc["provenance"]["bronze_id"],
            }
        )
        log(
            STAGE,
            "adhoc_doc_reconciled",
            employee=d["employee_id"],
            doc=doc["doc_id"],
            escalations=sum(r["status"] == "ESCALATE_NICE_TO_MUST" for r in recs),
        )
    return out


def build_schedule_days(d: dict, start: dt.date, weeks: int = 16) -> list:
    p = d["profile"]
    sc = CFG["scheduling"]
    base_week = sc["default_weekly_learning_hours"][p["track"]]
    holidays = set(sc["holidays"])
    leave = [
        (dt.date.fromisoformat(r["start"]), dt.date.fromisoformat(r["end"]))
        for r in d["schedule"]["leave"]
        if r["status"] == "approved"
    ]
    load = [
        (dt.date.fromisoformat(r["start"]), dt.date.fromisoformat(r["end"]), float(r["load_factor"]), r["event_type"])
        for r in d["schedule"]["calendar"]
    ]
    shifts = {r["week_start"]: r["shift"] for r in d["schedule"]["shift"]}
    rows = []
    for i in range(weeks * 7):
        day = start + dt.timedelta(days=i)
        if day.weekday() not in sc["workdays"]:
            continue
        hours, reasons, lf = base_week / 5, [], 1.0
        if day.isoformat() in holidays:
            hours, reasons = 0, ["public_holiday"]
        elif any(a <= day <= b for a, b in leave):
            hours, reasons = 0, ["approved_leave"]
        else:
            for a, b, f, kind in load:
                if a <= day <= b and f < 1:
                    lf = min(lf, f)
                    reasons.append(kind)
            hours *= lf
        wk = (day - dt.timedelta(days=day.weekday())).isoformat()
        shift = shifts.get(wk, "general" if p["shift_type"] == "general" else "day")
        slot = "pre-shift 16:00-18:00" if shift == "night" else "core hours 15:00-17:00"
        rows.append(
            {
                "pid": d["pid"],
                "date": day.isoformat(),
                "week_start": wk,
                "hours": round(hours, 3),
                "load_factor": lf,
                "reasons": reasons,
                "shift": shift,
                "study_slot": slot,
            }
        )
    return rows


def build_silver(passed: list, ref: dict, adhoc: list) -> dict:
    silver: dict[str, Any] = {
        k: []
        for k in [
            "dim_employee",
            "skill_evidence",
            "improvements",
            "current_levels",
            "jd_requirements",
            "competency_targets",
            "appraisal_cycles",
            "unsaid_items",
            "assignment_briefs",
            "adhoc_links",
            "schedule_days",
        ]
    }
    for (jid, ver), jd in ref["jds"].items():
        for r in jd["requirements"]:
            silver["jd_requirements"].append(
                {"jd_id": jid, "version": ver, "status": jd["status"], **r, "prov_bronze_id": jd["_prov"]["bronze_id"]}
            )
    for d in passed:
        p = d["profile"]
        jd = ref["jds"][(p["jd_id"], p["jd_version"])]
        as_of = feature_as_of(p)
        deadline = p.get("probation_checkpoint") or p.get("promotion_panel_date")
        brief = parse_brief(d)
        if brief:
            deadline = brief["demo_date"]
            silver["assignment_briefs"].append(brief)
        silver["dim_employee"].append(
            {
                "pid": d["pid"],
                "employee_id": d["employee_id"],
                "display_name": p["full_name"],
                "track": p["track"],
                "current_role": p["current_role"],
                "target_role": p.get("target_role"),
                "jd_id": p["jd_id"],
                "jd_version": p["jd_version"],
                "target_jd_id": p.get("target_jd_id"),
                "target_jd_version": p.get("target_jd_version"),
                "team": p["team"],
                "shift_type": p["shift_type"],
                "manager_id": p["manager_id"],
                "manager_name": p["manager_name"],
                "date_of_joining": p["date_of_joining"],
                "deadline": deadline,
                "feature_as_of": as_of,
                "gate_status": d["gate_status"],
                "assignment_id": p.get("assignment_id"),
            }
        )
        ev, imps = build_skill_evidence(d)
        silver["skill_evidence"] += ev
        silver["improvements"] += imps
        for skill, level in resolve_levels(ev, imps, as_of).items():
            silver["current_levels"].append({"pid": d["pid"], "skill": skill, "level": level, "as_of": as_of})
        if p["track"] == "promotion":
            tjd = ref["jds"][(p["target_jd_id"], p["target_jd_version"])]
            for c, lvl in tjd["competency_matrix"].items():
                silver["competency_targets"].append(
                    {
                        "pid": d["pid"],
                        "jd_id": tjd["jd_id"],
                        "version": tjd["version"],
                        "competency": c,
                        "target_level": lvl,
                    }
                )
        apps = d["docs"].get("appraisals")
        if isinstance(apps, dict):
            for c in apps["cycles"]:  # all cycles land in Silver; the point-in-time filter is applied at feature time
                silver["appraisal_cycles"].append(
                    {
                        "pid": d["pid"],
                        "cycle": c["cycle"],
                        "rating": c["rating"],
                        "active_months": c["active_months"],
                        "finalised_at": c["finalised_at"],
                        "prov_bronze_id": d["provenance"]["appraisals"]["bronze_id"],
                    }
                )
        un = parse_unsaid(d, jd)
        silver["unsaid_items"] += un
        for u in un:
            log(
                STAGE,
                "unsaid_item_reconciled",
                employee=d["employee_id"],
                item=u["item_no"],
                category=u["category"],
                status=u["reconciliation"],
            )
        silver["adhoc_links"] += reconcile_adhoc(adhoc, d, brief, jd)
        silver["schedule_days"] += build_schedule_days(d, RUN_DATE)
        log(
            STAGE,
            "silver_built",
            employee=d["employee_id"],
            evidence_rows=len(ev),
            improvements=len(imps),
            unsaid=len(un),
        )
    silver["modules"] = ref["modules"]
    silver["rubrics"] = list(ref["rubrics_active"].values())
    silver["smes"] = ref["smes"]
    for k, v in silver.items():
        write_json(SILVER / "tables" / f"{k}.json", v)
    return silver

"""Stage 5a - Customised plan generation + post-training evaluation criteria.

Pipeline:  gap items (JD / interview / unsaid / competency / 360 / stack / adhoc escalations)
        -> priority scoring (versioned rules)  -> module selection (taxonomy match, semantic retrieval fallback)
        -> prerequisite closure (skip prerequisites already met) -> priority-aware topological order (Kahn)
        -> evaluation criteria per module (active rubric, threshold, named reviewer, evidence) -> schedule
Output is a DRAFT that requires manager approval (human-in-the-loop).
"""

from __future__ import annotations

import heapq
from typing import Any

from ..common import load_yaml, log
from ..errors import PrerequisiteCycleError
from ..stage3_storage.stores import VectorStore

STAGE = "5-plan"
RULES = load_yaml("plan_rules.yaml")
MENTORS = {
    "leadership": "Anil Varghese (Principal Engineer, assigned mentor)",
    "behavioural": "Anil Varghese (Principal Engineer, assigned mentor)",
}


def gap_items(emp, ctx, unsaid, adhoc_links, vs: VectorStore):
    W, SM = RULES["gap_source_weights"], RULES["severity_multiplier"]
    lv = ctx["levels"]
    items: dict[str, dict[str, Any]] = {}
    direct_modules: list[dict[str, Any]] = []
    notes: list[dict[str, Any]] = []

    def add(skill, target, source, sev="medium", why="", urgency=1.0):
        cur = lv.get(skill, 0)
        if cur >= target:
            return
        w = W[source] * SM.get(sev, 1.0) * urgency
        it = items.setdefault(skill, {"skill": skill, "current": cur, "target": 0, "weight": 0, "sources": []})
        it["target"] = max(it["target"], target)
        it["weight"] = max(it["weight"], w) + 0.05 * len(it["sources"])  # corroboration bonus
        it["sources"].append({"source": source, "severity": sev, "why": why})

    track = emp["track"]
    if track in ("onboarding", "workstack_shift"):
        for r in ctx["jd_reqs"]:
            if track == "onboarding":
                add(
                    r["skill"],
                    r["level"],
                    f"jd_{r['priority']}",
                    why=f"{emp['jd_id']} v{emp['jd_version']} requires L{r['level']}",
                )
    for i in ctx["improvements"]:
        req = next((r["level"] for r in (ctx["target_reqs"] or ctx["jd_reqs"]) if r["skill"] == i["skill"]), 2)
        src = "interview_gap" if i["source"] == "interview" else "feedback_360"
        add(i["skill"], max(req, 2), src, i["severity"], why=f"{i['source']}: {i['note']}")
    for u in unsaid:
        urg = 1.5 if u["category"] == "undocumented_handoff" else 1.0
        if u["reconciliation"] == "NOT_IN_JD_DELTA":
            for s in u["delta_skills"]:
                add(
                    s,
                    2 if s != "incident_management" else 3,
                    "unsaid_expectation",
                    why=f"Week-1 #{u['item_no']}: {u['text'][:90]}",
                    urgency=urg,
                )
        elif u["reconciliation"] == "IN_JD_REINFORCES":
            for s in u["in_jd_skills"]:
                if s in items:
                    items[s]["weight"] += 0.1
                    items[s]["sources"].append(
                        {
                            "source": "unsaid_reinforces_jd",
                            "severity": "low",
                            "why": f"Week-1 #{u['item_no']}: {u['text'][:90]}",
                        }
                    )
                notes.append({"skill": s, "note": u["text"], "prov_line": u["item_no"]})
        else:
            hits = [
                h
                for h in vs.search(u["text"], "module", RULES["retrieval"]["top_k"])
                if h["score"] >= RULES["retrieval"]["min_similarity"]
            ]
            if hits:
                direct_modules.append(
                    {
                        "module_id": hits[0]["ref"],
                        "score": hits[0]["score"],
                        "why": f"Week-1 #{u['item_no']} (semantic match): {u['text'][:90]}",
                    }
                )
                log(
                    STAGE,
                    "semantic_retrieval_mapped",
                    employee=emp["employee_id"],
                    item=u["item_no"],
                    module=hits[0]["ref"],
                    score=hits[0]["score"],
                )
            else:
                log(
                    STAGE,
                    "unsaid_item_unmapped_flag_for_ld_partner",
                    "WARN",
                    employee=emp["employee_id"],
                    item=u["item_no"],
                )
    if track == "promotion":
        for c, t in ctx["competency_targets"].items():
            add(
                c,
                t,
                "competency_matrix",
                why=f"{emp['target_jd_id']} v{emp['target_jd_version']} competency matrix L{t}",
            )
    if track == "workstack_shift":
        b = ctx["brief"]
        esc = {r["skill"] for a in adhoc_links for r in a["reconciliation"] if r["status"] == "ESCALATE_NICE_TO_MUST"}
        for s in b["must"]:
            add(s, 2, "stack_must", why=f"{emp['assignment_id']} must-have stack")
        for s in b["nice"]:
            if s in esc:
                add(s, 2, "stack_must", "high", why="escalated nice->must by adhoc doc (kickoff transcript)")
            else:
                add(s, 2, "stack_nice", "low", why=f"{emp['assignment_id']} nice-to-have")
    for a in adhoc_links:
        for r in a["reconciliation"]:
            if r["status"] in ("REINFORCES_JD", "CONFIRMS_ASSIGNMENT_MUST") and r["skill"] in items:
                items[r["skill"]]["weight"] += 0.05
                items[r["skill"]]["sources"].append(
                    {"source": "adhoc_doc", "severity": "low", "why": f"mentioned in {a['doc_id']}"}
                )
    for it in items.values():
        it["priority"] = round(it["weight"] * (it["target"] - it["current"]), 3)
        it["must_have"] = (
            any(s["source"] not in ("stack_nice", "jd_should") for s in it["sources"])
            if track == "workstack_shift"
            else True
        )
    return sorted(items.values(), key=lambda x: -x["priority"]), direct_modules, notes


def select_modules(emp, ctx, gaps, direct):
    mods = {m["module_id"]: m for m in ctx["modules"]}
    lv = ctx["levels"]
    chosen: dict[str, dict[str, Any]] = {}
    for g in gaps:
        cands = [m for m in mods.values() if g["skill"] in m["skills"]]
        if not cands:
            log(STAGE, "no_catalog_module_for_gap", "WARN", employee=emp["employee_id"], skill=g["skill"])
            continue
        reach = [m for m in cands if m["skills"][g["skill"]] >= g["target"]]
        pick = (
            min(reach, key=lambda m: (m["skills"][g["skill"]], emp["track"] not in m["tracks"], m["hours"]))
            if reach
            else max(cands, key=lambda m: m["skills"][g["skill"]])
        )
        e = chosen.setdefault(
            pick["module_id"],
            {"module_id": pick["module_id"], "priority": 0, "closes": [], "must_have": False, "why": []},
        )
        e["priority"] = max(e["priority"], g["priority"])
        e["closes"].append(g["skill"])
        e["must_have"] |= g["must_have"]
        e["why"] += [s["why"] for s in g["sources"]][:3]
    for d in direct:
        e = chosen.setdefault(
            d["module_id"], {"module_id": d["module_id"], "priority": 0.5, "closes": [], "must_have": True, "why": []}
        )
        e["why"].append(d["why"])
    # prerequisite closure - skip a prerequisite whose skills the learner already meets
    stack = list(chosen)
    while stack:
        mid = stack.pop()
        for pq in mods[mid]["prerequisites"]:
            if pq in chosen:
                continue
            if all(lv.get(skill, 0) >= level for skill, level in mods[pq]["skills"].items()):
                log(STAGE, "prerequisite_already_met_skipped", employee=emp["employee_id"], module=pq, required_by=mid)
                continue
            chosen[pq] = {
                "module_id": pq,
                "priority": chosen[mid]["priority"] + 0.01,
                "closes": [],
                "must_have": chosen[mid]["must_have"],
                "why": [f"prerequisite of {mid}"],
            }
            stack.append(pq)
    return chosen


def order_modules(chosen, mods):
    """Kahn's algorithm; among available modules pick must-have first, then highest priority."""
    indeg = {m: 0 for m in chosen}
    children: dict[str, list[str]] = {m: [] for m in chosen}
    for m in chosen:
        for pq in mods[m]["prerequisites"]:
            if pq in chosen:
                indeg[m] += 1
                children[pq].append(m)
    heap = [(-int(chosen[m]["must_have"]), -chosen[m]["priority"], m) for m in chosen if indeg[m] == 0]
    heapq.heapify(heap)
    order = []
    while heap:
        _, _, m = heapq.heappop(heap)
        order.append(m)
        for c in children[m]:
            indeg[c] -= 1
            if indeg[c] == 0:
                heapq.heappush(heap, (-int(chosen[c]["must_have"]), -chosen[c]["priority"], c))
    if len(order) != len(chosen):
        raise PrerequisiteCycleError(f"cycle among {sorted(set(chosen) - set(order))}")
    return order


def evaluation_for(module, emp, rubrics, smes, brief):
    rb = rubrics[module["rubric_template"]]
    role = module["reviewer_role"]
    reviewer = {
        "sme": smes.get(module["skill_family"], "L&D partner"),
        "manager": f"{emp['manager_name']} (reporting manager)",
        "mentor": MENTORS.get(module["skill_family"], "assigned mentor"),
        "poc_lead": f"{brief['poc_lead']} (PoC lead)" if brief else "PoC lead",
    }[role]
    return {
        "task": module["evaluation_task"],
        "task_type": rb["task_type"],
        "rubric": f"{rb['rubric_id']} v{rb['version']}",
        "criteria": [
            {"criterion": c["name"], "weight": c["weight"], "evidence": c.get("evidence", "")} for c in rb["criteria"]
        ],
        "scale": rb.get("scale", "1-4"),
        "pass_threshold_pct": rb["pass_threshold_pct"],
        "reviewer_role": role,
        "reviewer": reviewer,
        "second_reviewer": "L&D partner spot-check (10% sample)",
        "sign_off": "Reviewer signs off in LMS; employee may contest within 5 working days",
    }


def generate_plan(emp, ctx, silver, vs, features):
    unsaid = [u for u in silver["unsaid_items"] if u["pid"] == emp["pid"]]
    adhoc = [a for a in silver["adhoc_links"] if a["pid"] == emp["pid"]]
    gaps, direct, notes = gap_items(emp, ctx, unsaid, adhoc, vs)
    mods = {m["module_id"]: m for m in ctx["modules"]}
    chosen = select_modules(emp, ctx, gaps, direct)
    order = order_modules(chosen, mods)
    rubrics = {r["rubric_id"]: r for r in silver["rubrics"]}
    brief = next((b for b in silver["assignment_briefs"] if b["pid"] == emp["pid"]), None)
    items = []
    for seq, mid in enumerate(order, 1):
        m = mods[mid]
        refs = [h for h in vs.search(m["title"] + " " + m["description"], "adhoc", 2) if h["score"] >= 0.12]
        items.append(
            {
                "seq": seq,
                "module_id": mid,
                "title": m["title"],
                "hours": m["hours"],
                "prerequisites": m["prerequisites"],
                "skills": m["skills"],
                "closes_gaps": chosen[mid]["closes"],
                "must_have": chosen[mid]["must_have"],
                "priority": round(chosen[mid]["priority"], 3),
                "rationale": chosen[mid]["why"][:3],
                "on_the_job_notes": [n["note"] for n in notes if n["skill"] in m["skills"]],
                "reference_docs": [{"doc": r["ref"], "score": r["score"]} for r in refs],
                "evaluation": evaluation_for(m, emp, rubrics, silver["smes"], brief),
            }
        )
    tc = RULES["track_constraints"][emp["track"]]
    final = {
        "onboarding": "Probation checkpoint review with reporting manager - AI supplies evidence pack; probation outcome is a HUMAN decision",
        "promotion": tc.get("final_checkpoint"),
        "workstack_shift": f"{emp['assignment_id']} demo to steering committee - scored on RB-POCDEMO by PoC lead + architect",
    }[emp["track"]]
    log(
        STAGE,
        "plan_generated",
        employee=emp["employee_id"],
        modules=len(items),
        hours=sum(i["hours"] for i in items),
        gaps=len(gaps),
    )
    return {
        "pid": emp["pid"],
        "employee_id": emp["employee_id"],
        "display_name": emp["display_name"],
        "track": emp["track"],
        "role": emp["current_role"],
        "target_role": emp["target_role"],
        "assignment_id": emp["assignment_id"],
        "deadline": emp["deadline"],
        "status": RULES["human_in_the_loop"]["plan_status_on_create"],
        "gap_analysis": gaps,
        "items": items,
        "final_checkpoint": final,
        "rules_version": RULES["version"],
        "features_used": features,
    }

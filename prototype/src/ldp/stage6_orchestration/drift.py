"""Drift monitoring & continual-learning triggers.

data drift      : PSI of feature distributions (baseline cohort vs current cohort)
concept drift   : JD skill-set change between versions; promotion-bar change; label-rate shift
new stacks      : assignment/brief skills not covered by catalogue at required level, unmapped unsaid items
schedule drift  : recurring slippage (events per plan, mean completion slip)
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..common import CFG, SILVER, log, read_json
from ..stage3_storage.stores import wh

STAGE = "6-drift"
D = CFG["drift"]


def psi(base, cur, bins=10):
    edges = np.unique(np.quantile(base, np.linspace(0, 1, bins + 1)))
    edges[0], edges[-1] = -np.inf, np.inf
    b = np.histogram(base, edges)[0] / len(base) + 1e-6
    c = np.histogram(cur, edges)[0] / len(cur) + 1e-6
    return float(np.sum((c - b) * np.log(c / b)))


def run_drift(diffs: list) -> dict:
    con = wh()
    h, c = con.execute("select * from cohort_history").df(), con.execute("select * from cohort_current").df()
    con.close()
    out: dict[str, Any] = {"feature_psi": {}, "triggers": []}
    for f in ["jd_skill_coverage", "appraisal_strength", "promotion_readiness_gap", "improvement_severity"]:
        v = round(psi(h[f].values, c[f].values), 4)
        status = "RETRAIN" if v >= D["psi_retrain"] else ("WARN" if v >= D["psi_warn"] else "OK")
        out["feature_psi"][f] = {"psi": v, "status": status}
        if status != "OK":
            out["triggers"].append(
                {
                    "type": "data_drift",
                    "feature": f,
                    "psi": v,
                    "action": "retrain readiness model on refreshed window + re-baseline"
                    if status == "RETRAIN"
                    else "open review ticket",
                }
            )
        log(STAGE, "psi", feature=f, psi=v, status=status)
    rate_h, rate_c = float(h["promotion_outcome"].mean()), float(c["promotion_outcome"].mean())
    out["label_rate"] = {"baseline": round(rate_h, 3), "current": round(rate_c, 3)}
    jd = read_json(SILVER / "tables" / "jd_requirements.json")
    v2 = {r["skill"] for r in jd if r["jd_id"] == "JD-DE2" and r["version"] == 2}
    v3 = {r["skill"] for r in jd if r["jd_id"] == "JD-DE2" and r["version"] == 3}
    change = round(1 - len(v2 & v3) / len(v2 | v3), 3)
    out["jd_concept_drift"] = {
        "JD-DE2 v2->v3 skill-set change": change,
        "added": sorted(v3 - v2),
        "removed": sorted(v2 - v3),
    }
    if change >= D["jd_skill_jaccard_change_warn"]:
        out["triggers"].append(
            {
                "type": "concept_drift",
                "what": "JD-DE2 changed",
                "change": change,
                "action": "re-run gap analysis for all DE2 incumbents/new hires; review catalogue mapping",
            }
        )
    log(STAGE, "jd_concept_drift", jd="JD-DE2", change=change)
    unmapped = [
        u for u in read_json(SILVER / "tables" / "unsaid_items.json") if u["reconciliation"] == "UNMAPPED_SEMANTIC"
    ]
    out["unmapped_unsaid_items"] = len(unmapped)
    per_plan: dict[str, list[dict[str, Any]]] = {}
    for d in diffs:
        if d.get("status") == "PROCESSED":
            per_plan.setdefault(d["plan_id"], []).append(d)
    slip = {
        p: {
            "events": len(v),
            "completion_slip_days": sum(
                (np.datetime64(x["diff"]["new_completion"]) - np.datetime64(x["diff"]["old_completion"])).astype(int)
                for x in v
                if x["diff"]["new_completion"] and x["diff"]["old_completion"]
            ),
        }
        for p, v in per_plan.items()
    }
    out["schedule_slippage"] = slip
    for p, s in slip.items():
        if s["events"] >= D["slippage_events_per_plan_warn"]:
            out["triggers"].append(
                {
                    "type": "schedule_drift",
                    "plan": p,
                    "action": "lower default weekly budget for this team / L&D review",
                }
            )
    log(STAGE, "drift_evaluated", triggers=len(out["triggers"]))
    return out

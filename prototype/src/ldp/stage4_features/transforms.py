"""Shared feature transformations - the ONLY implementation used by both offline (backfill / training) and
online (on-demand plan creation, event recalculation) paths. Each function is pure: f(context, as_of) -> value.
The context is assembled by `context.py` from either the OLAP warehouse (offline) or the operational path (online).
"""

from __future__ import annotations

import datetime as dt

SEV = {"low": 1, "medium": 2, "high": 3}
W = {"must": 1.0, "should": 0.6}


def _reqs(ctx):
    """Requirement set the fitment features are measured against, per track.

    onboarding -> the active JD of the role being joined
    promotion  -> the target role's JD
    PoC shift  -> the assignment's required stack (must = L2 must, nice = L2 should); the current JD is irrelevant
                  because the person is not being assessed against the job they already do
    """
    if ctx["track"] == "promotion":
        return ctx["target_reqs"]
    if ctx["track"] == "workstack_shift" and ctx.get("brief"):
        brief = ctx["brief"]
        return [{"skill": s, "level": 2, "priority": "must"} for s in brief["must"]] + [
            {"skill": s, "level": 2, "priority": "should"} for s in brief["nice"]
        ]
    return ctx["jd_reqs"]


def jd_skill_coverage(ctx, as_of):
    reqs = _reqs(ctx)
    num = sum(W[r["priority"]] * min(ctx["levels"].get(r["skill"], 0), r["level"]) / r["level"] for r in reqs)
    return round(num / sum(W[r["priority"]] for r in reqs), 4)


def skill_gap_index(ctx, as_of):
    reqs = _reqs(ctx)
    num = sum(W[r["priority"]] * max(0, r["level"] - ctx["levels"].get(r["skill"], 0)) for r in reqs)
    return round(num / sum(W[r["priority"]] * r["level"] for r in reqs), 4)


def interview_strength(ctx, as_of):
    rs = [x["rating"] for x in ctx["interview_positives"] if x["event_time"] <= as_of]
    return round(sum(rs) / (5 * len(rs)), 4) if rs else None


def improvement_severity(ctx, as_of):
    items = [i for i in ctx["improvements"] if i["event_time"] <= as_of]
    return round(sum(SEV[i["severity"]] for i in items) / (3 * len(items)), 4) if items else 0.0


def unsaid_delta(ctx, as_of):
    items = ctx["unsaid"]
    return round(sum(u["reconciliation"] == "NOT_IN_JD_DELTA" for u in items) / len(items), 4) if items else None


def appraisal_strength(ctx, as_of):
    cyc = [c for c in ctx["appraisal_cycles"] if c["finalised_at"] <= as_of]  # point-in-time
    if not cyc:
        return None
    months = sum(c["active_months"] for c in cyc)
    # pro-rated by ACTIVE months: leave months are excluded, never zero-filled (fairness)
    return round(sum(c["rating"] / 5 * c["active_months"] for c in cyc) / months, 4)


def promotion_readiness_gap(ctx, as_of):
    tg = ctx["competency_targets"]
    if not tg:
        return None
    return round(sum(max(0, t - ctx["levels"].get(c, 0)) for c, t in tg.items()) / sum(tg.values()), 4)


def stack_delta(ctx, as_of):
    b = ctx.get("brief")
    if not b:
        return None
    known = {skill for skill, level in ctx["levels"].items() if level >= 2}
    return round(1 - len(known & set(b["must"])) / len(b["must"]), 4)


def must_have_hours(ctx):
    """Hours of catalogue modules needed to close assignment must-have gaps (incl. unmet prerequisites)."""
    b = ctx.get("brief")
    if not b:
        return 0
    mods = {m["module_id"]: m for m in ctx["modules"]}
    known = {skill for skill, level in ctx["levels"].items() if level >= 2}
    need, stack = (
        set(),
        [
            m["module_id"]
            for m in ctx["modules"]
            if any(s in b["must"] and s not in known for s in m["skills"]) and "workstack_shift" in m["tracks"]
        ],
    )
    while stack:
        mid = stack.pop()
        if mid in need:
            continue
        m = mods[mid]
        if all(ctx["levels"].get(skill, 0) >= level for skill, level in m["skills"].items()):
            continue
        need.add(mid)
        stack += m["prerequisites"]
    return sum(mods[m]["hours"] for m in need)


def ramp_up_urgency(ctx, as_of):
    b = ctx.get("brief")
    if not b:
        return None
    avail = sum(d["hours"] for d in ctx["schedule_days"] if as_of <= d["date"] < b["demo_date"])
    return round(must_have_hours(ctx) / avail, 4) if avail else 99.0


def weekly_available_hours(ctx, as_of):
    start = dt.date.fromisoformat(as_of)
    end = (start + dt.timedelta(weeks=4)).isoformat()
    return round(sum(d["hours"] for d in ctx["schedule_days"] if as_of <= d["date"] < end) / 4, 3)


def high_load_weeks(ctx, as_of):
    end = (dt.date.fromisoformat(as_of) + dt.timedelta(weeks=8)).isoformat()
    wks = {
        d["week_start"]
        for d in ctx["schedule_days"]
        if as_of <= d["date"] < end and any(r not in ("public_holiday",) for r in d["reasons"])
    }
    return len(wks)


def rotational_shift(ctx, as_of):
    return ctx["shift_type"] == "rotational"

"""Stage 5c - Event-driven schedule listener.

Consumes schedule-change events (at-least-once bus semantics): schema validation -> idempotency (event_inbox) ->
entity resolution (quarantined employees are dead-lettered) -> capacity/deadline override -> re-schedule with the
SAME ordered plan (prerequisites preserved) -> versioned plan + timeline diff in OLTP -> online feature refresh ->
notifications. Latency is measured against the SLA in pipeline.yaml.
"""

from __future__ import annotations

import json

from ..common import CFG, DEADLETTER, OUT, RUN_DATE, SILVER, Timer, log, now_iso, read_json, write_json
from ..stage3_storage.stores import oltp
from ..stage4_features import transforms
from .scheduler import (
    compress_for_deadline,
    freeze_progress,
    load_version,
    persist_version,
    schedule,
    timeline_diff,
    to_days_with_event,
)

STAGE = "5-events"
SCHEMA = {
    "_common": ["event_id", "employee_id", "event_type", "emitted_at", "source"],
    "release_crunch": ["start", "end", "weekly_learning_hours"],
    "client_travel": ["start", "end", "weekly_learning_hours"],
    "approved_leave": ["start", "end", "weekly_learning_hours"],
    "shift_change": ["start", "end", "weekly_learning_hours"],
    "quarter_close": ["start", "end", "weekly_learning_hours"],
    "audit": ["start", "end", "weekly_learning_hours"],
    "capacity_increase": ["start", "end", "weekly_learning_hours", "approved_by"],
    "poc_deadline_shift": ["new_demo_date"],
}


def _dead_letter(ev, reason):
    write_json(
        DEADLETTER / "events" / f"{ev.get('event_id', 'unknown')}_{reason}.json",
        {"event": ev, "reason": reason, "at": now_iso()},
    )
    log(STAGE, "event_dead_lettered", "ERROR", event_id=ev.get("event_id"), reason=reason)
    return {"event_id": ev.get("event_id"), "status": "DEAD_LETTER", "reason": reason}


def handle(ev: dict, days_store: dict) -> dict:
    con = oltp()
    with Timer() as t:
        required = [*SCHEMA["_common"], *SCHEMA.get(str(ev.get("event_type")), ["__unknown_type__"])]
        missing = [f for f in required if f not in ev]
        if missing:
            return _dead_letter(ev, f"SCHEMA_INVALID_missing_{'_'.join(missing)}")
        if con.execute("select 1 from event_inbox where event_id=?", (ev["event_id"],)).fetchone():
            log(STAGE, "duplicate_event_ignored_idempotent", "WARN", event_id=ev["event_id"])
            return {"event_id": ev["event_id"], "status": "DUPLICATE_IGNORED"}
        emp = next(
            (e for e in read_json(SILVER / "tables" / "dim_employee.json") if e["employee_id"] == ev["employee_id"]),
            None,
        )
        if not emp:
            con.execute(
                "insert into event_inbox values (?,?,?,?,?,?,?,?)",
                (
                    ev["event_id"],
                    None,
                    ev["event_type"],
                    "DEAD_LETTER",
                    now_iso(),
                    now_iso(),
                    None,
                    "employee quarantined/unknown",
                ),
            )
            con.commit()
            return _dead_letter(ev, "EMPLOYEE_QUARANTINED_OR_UNKNOWN")
        plan_id = f"PLAN-{ev['employee_id']}"
        old = load_version(plan_id)
        base = old.get("_base_plan") or old
        days = days_store[emp["pid"]]
        new_days = to_days_with_event(days, ev)
        # Recalculate from the moment the event is received: completed / awaiting-evaluation modules are frozen,
        # an in-progress module keeps its start and only its remaining hours are re-timed.
        now = max(RUN_DATE.isoformat(), ev["emitted_at"][:10])
        frozen, _ = freeze_progress(old, now)
        frozen_ids = {it["module_id"] for it in frozen}
        draft = dict(base, items=[dict(i) for i in base["items"] if i["module_id"] not in frozen_ids], backlog=[])
        if ev["event_type"] == "poc_deadline_shift":
            draft["deadline"] = ev["new_demo_date"]
        if draft["track"] == "workstack_shift":
            new = compress_for_deadline(draft, new_days, start=now, frozen=frozen)
        else:
            new = schedule(draft, new_days, start=now, frozen=frozen)
        new["recalculated_as_of"] = now
        new["frozen_modules"] = sorted(frozen_ids)
        new["status"] = (
            "UPDATED_PENDING_MANAGER_ACK" if new["deadline_risk"] or new.get("escalation") else "UPDATED_AUTO_NOTIFIED"
        )
        new["_base_plan"] = dict(base, deadline=draft["deadline"])
        diff = timeline_diff(old, new)
        lineage = {**old.get("lineage", {}), "trigger_event": ev["event_id"], "parent_version": old["version"]}
        new["lineage"] = lineage
        ver = persist_version(new, f"event:{ev['event_id']}:{ev['event_type']}", lineage, parent=old["version"])
        diff_id = f"DIFF-{plan_id}-v{old['version']}-v{ver}"
        con.execute(
            "insert into timeline_diffs values (?,?,?,?,?,?,?)",
            (diff_id, plan_id, old["version"], ver, ev["event_id"], json.dumps(diff), now_iso()),
        )
        # event-driven online feature refresh (same transform as offline)
        ctx = {"schedule_days": new_days, "shift_type": emp["shift_type"]}
        for f, fn in (
            ("weekly_available_hours_4w", transforms.weekly_available_hours),
            ("high_load_weeks_8w", transforms.high_load_weeks),
        ):
            con.execute(
                "update online_features set value=?, written_at=? where pid=? and feature=?",
                (json.dumps(fn(ctx, RUN_DATE.isoformat())), now_iso(), emp["pid"], f),
            )
        msgs = [
            (
                "employee",
                f"Your learning timeline changed ({ev['event_type']}): completion {diff['old_completion']} -> {diff['new_completion']}",
            ),
            (
                "reporting_manager",
                f"{plan_id} v{ver}: {sum(r['change'] != 'UNCHANGED' for r in diff['modules'])} modules re-timed; "
                f"deadline risk={new['deadline_risk']}"
                + ("; ACTION NEEDED (escalation)" if new.get("escalation") else ""),
            ),
        ]
        for role, m in msgs:
            con.execute(
                "insert into notification_outbox(plan_id, recipient_role, message, created_at) values (?,?,?,?)",
                (plan_id, role, m, now_iso()),
            )
        days_store[emp["pid"]] = new_days
    con.execute(
        "insert into event_inbox values (?,?,?,?,?,?,?,?)",
        (ev["event_id"], emp["pid"], ev["event_type"], "PROCESSED", ev["emitted_at"], now_iso(), t.ms, diff_id),
    )
    con.commit()
    con.close()
    sla = CFG["sla"]["schedule_update_latency_ms_p95"]
    log(
        STAGE,
        "schedule_recalculated",
        employee=ev["employee_id"],
        event_id=ev["event_id"],
        new_version=ver,
        completion=f"{diff['old_completion']}->{diff['new_completion']}",
        latency_ms=t.ms,
        sla_ok=t.ms <= sla,
    )
    write_json(
        OUT / "diffs" / f"{diff_id}.json",
        {
            "diff_id": diff_id,
            "event": ev,
            **diff,
            "latency_ms": t.ms,
            "escalation": new.get("escalation"),
            "backlog": [b["module_id"] for b in new.get("backlog", [])],
        },
    )
    return {
        "event_id": ev["event_id"],
        "status": "PROCESSED",
        "plan_id": plan_id,
        "version": ver,
        "diff_id": diff_id,
        "latency_ms": t.ms,
        "plan": new,
        "diff": diff,
    }


def listen(events: list, days_store: dict) -> list:
    log(STAGE, "listener_started", queued=len(events))
    return [handle(e, days_store) for e in events]

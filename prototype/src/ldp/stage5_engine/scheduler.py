"""Stage 5b - Capacity-aware scheduler + event-driven recalculation with versioned timeline diffs."""

from __future__ import annotations

import copy
import datetime as dt
import json
import math

from ..common import CFG, RUN_DATE, log, now_iso, sha256_obj
from ..errors import PrerequisiteViolationError
from ..stage3_storage.stores import oltp

STAGE = "5-schedule"
SC = CFG["scheduling"]


EPS = 1e-9
UNAVAILABLE_REASONS = frozenset({"public_holiday", "approved_leave"})
CAPACITY_EVENTS = frozenset(
    {"release_crunch", "client_travel", "approved_leave", "shift_change", "quarter_close", "audit", "capacity_increase"}
)


class CapacityCursor:
    """Walks a per-day capacity calendar, handing out study hours in blocks of at least ``min_block``.

    Single learner thread: a module can share a day with the tail of the previous one but never overlaps it.
    Every allocation is recorded per day, so a later recalculation knows how much of a module is already done.
    """

    def __init__(self, days: list[dict], min_block: float) -> None:
        self.days = days
        self.min_block = min_block
        self.idx = 0
        self.used_today = 0.0

    @property
    def exhausted(self) -> bool:
        return self.idx >= len(self.days)

    @property
    def today(self) -> dict:
        return self.days[self.idx]

    def advance_past(self, iso_date: str) -> None:
        """Move to the first calendar day strictly after ``iso_date`` (used to wait for an evaluation)."""
        while not self.exhausted and self.today["date"] <= iso_date:
            self.idx += 1
            self.used_today = 0.0

    def allocate(self, hours: float) -> tuple[str | None, str | None, dict[str, float]]:
        """Consume ``hours``. Returns (start, end, per-day allocation); end is None if the horizon runs out."""
        remaining, start, allocation = hours, None, {}
        while remaining > EPS and not self.exhausted:
            free = self.today["hours"] - self.used_today
            usable = free >= self.min_block - EPS or (free > EPS and free >= remaining)
            if usable:
                start = start or self.today["date"]
                take = min(free, remaining)
                allocation[self.today["date"]] = round(take, 3)
                remaining -= take
                self.used_today += take
                if remaining <= EPS:
                    return start, self.today["date"], allocation
            self.idx += 1
            self.used_today = 0.0
        return start, None, allocation

    def checkpoint_after(self, offset_workdays: int) -> str:
        """Evaluation date: ``offset_workdays`` available working days after the current day."""
        j, counted = self.idx, 0
        while j + 1 < len(self.days) and counted < offset_workdays:
            j += 1
            if not UNAVAILABLE_REASONS & set(self.days[j]["reasons"]):
                counted += 1
        return self.days[j]["date"]


def _eval_offset(item: dict) -> int:
    task_type = item.get("evaluation", {}).get("task_type")
    return SC.get("eval_offset_by_task_type", {}).get(task_type, SC["eval_checkpoint_offset_workdays"])


def _verify_prerequisites(items: list[dict]) -> None:
    """Invariant: a module starts strictly after every in-plan prerequisite has been evaluated (pass-first)."""
    evaluated = {it["module_id"]: it["checkpoint_date"] for it in items if it.get("checkpoint_date")}
    for it in items:
        if it.get("frozen"):
            continue
        for pre in it["prerequisites"]:
            if pre in evaluated and evaluated[pre] >= it["start_date"]:
                raise PrerequisiteViolationError(
                    f"{it['module_id']} starts {it['start_date']} before {pre} is evaluated on {evaluated[pre]}"
                )


def _ready(item: dict, evaluated: dict[str, str], pending_ids: set[str], today: str) -> bool:
    return all(
        pre not in pending_ids and (pre not in evaluated or evaluated[pre] < today) for pre in item["prerequisites"]
    )


def schedule(plan: dict, days: list[dict], start: str | None = None, frozen: list[dict] | None = None) -> dict:
    """Allocate module hours onto per-day capacity (list scheduling, pass-first).

    * Modules are taken in the plan's priority order, but a module only becomes *ready* once every prerequisite
      has passed its evaluation checkpoint. If the next module is blocked, the first ready module behind it is
      scheduled instead; if none is ready, the learner waits until the earliest pending checkpoint.
    * ``frozen`` items (completed or in progress at recalculation time) keep their history; an in-progress item
      carries ``hours_remaining`` and its original ``start_date``.
    * Returns a new plan dict; modules beyond the calendar horizon go to the backlog (``UNSCHEDULABLE_HORIZON``).
    """
    plan = copy.deepcopy(plan)
    frozen = copy.deepcopy(frozen or [])
    start = start or RUN_DATE.isoformat()
    calendar = [d for d in sorted(days, key=lambda d: d["date"]) if d["date"] >= start]
    cursor = CapacityCursor(calendar, SC["min_block_hours"])

    done = [it for it in frozen if it["status"] != "IN_PROGRESS"]
    pending = [it for it in frozen if it["status"] == "IN_PROGRESS"] + [
        dict(it, status="PLANNED") for it in plan["items"]
    ]
    evaluated = {it["module_id"]: it["checkpoint_date"] for it in done}
    scheduled, overflow = [], []

    while pending and not cursor.exhausted:
        pending_ids = {it["module_id"] for it in pending}
        item = next(
            (it for it in pending if _ready(it, evaluated, pending_ids - {it["module_id"]}, cursor.today["date"])), None
        )
        if item is None:
            today = cursor.today["date"]
            waits = [evaluated[p] for it in pending for p in it["prerequisites"] if evaluated.get(p, "") >= today]
            cursor.advance_past(min(waits) if waits else today)  # wait for the earliest pending evaluation
            continue
        pending.remove(item)
        start_date, end_date, allocation = cursor.allocate(item.get("hours_remaining", item["hours"]))
        if end_date is None:
            item.update(start_date=start_date, end_date=None, checkpoint_date=None, status="UNSCHEDULABLE_HORIZON")
            overflow.append(item)
            continue
        if item["status"] == "IN_PROGRESS":
            start_date = item["start_date"]
            allocation = {**item.get("allocation", {}), **allocation}
        item.update(
            start_date=start_date,
            end_date=end_date,
            allocation=allocation,
            status=item["status"] if item["status"] == "IN_PROGRESS" else "SCHEDULED",
            checkpoint_date=cursor.checkpoint_after(_eval_offset(item)),
            study_slot=cursor.today["study_slot"],
        )
        evaluated[item["module_id"]] = item["checkpoint_date"]
        scheduled.append(item)
    overflow += [dict(it, status="UNSCHEDULABLE_HORIZON", end_date=None, checkpoint_date=None) for it in pending]

    items = done + scheduled
    for seq, it in enumerate(items, 1):
        it["seq"] = seq
    _verify_prerequisites(items)
    completion = max((it["checkpoint_date"] for it in items), default=None)
    plan.update(
        items=items,
        backlog=plan.get("backlog", []) + overflow,
        projected_completion=completion,
        deadline_risk=bool(plan["deadline"] and completion and completion > plan["deadline"]),
        total_hours=sum(it["hours"] for it in items),
        prerequisites_preserved=True,  # guaranteed by _verify_prerequisites (raises otherwise)
        evaluation_policy="pass-first: a module starts only after every prerequisite has passed its checkpoint",
    )
    return plan


def freeze_progress(plan: dict, now: str) -> tuple[list[dict], list[dict]]:
    """Split a running plan at ``now`` into frozen history and the part that may be re-timed.

    * end_date < now                -> frozen: COMPLETED (checkpoint passed) or AWAITING_EVALUATION
    * start_date < now <= end_date  -> IN_PROGRESS: keeps its start date; only the remaining hours are re-timed
    * start_date >= now             -> re-timed freely
    """
    frozen, open_items = [], []
    for it in plan["items"]:
        if it["end_date"] and it["end_date"] < now:
            status = "COMPLETED" if it["checkpoint_date"] < now else "AWAITING_EVALUATION"
            frozen.append(dict(it, status=status, frozen=True))
        elif it["start_date"] and it["start_date"] < now:
            done = sum(h for d, h in it.get("allocation", {}).items() if d < now)
            frozen.append(
                dict(
                    it,
                    status="IN_PROGRESS",
                    frozen=True,
                    hours_remaining=round(it["hours"] - done, 3),
                    allocation={d: h for d, h in it.get("allocation", {}).items() if d < now},
                )
            )
        else:
            open_items.append(it)
    return frozen, open_items


def compress_for_deadline(
    plan: dict, days: list[dict], start: str | None = None, frozen: list[dict] | None = None
) -> dict:
    """Work-stack / PoC policy when the deadline is at risk.

    1. Move nice-to-have modules to a post-assignment backlog (unless a must-have depends on them).
    2. Never drop must-haves. If the deadline is still at risk, attach a costed escalation for the manager;
       the system re-plans when the manager's decision arrives as an event.
    """
    scheduled = schedule(plan, days, start, frozen)
    if plan["track"] != "workstack_shift" or not scheduled["deadline_risk"]:
        return scheduled

    keep = [it for it in plan["items"] if it["must_have"]]
    deferred = [dict(it, status="MOVED_TO_POST_ASSIGNMENT_BACKLOG") for it in plan["items"] if not it["must_have"]]
    for item in list(deferred):
        if any(item["module_id"] in k["prerequisites"] for k in keep):
            deferred.remove(item)
            keep.append(item)
    keep.sort(key=lambda it: it["seq"])

    compressed = dict(plan, items=keep, backlog=deferred)
    scheduled = schedule(compressed, days, start, frozen)
    if scheduled["deadline_risk"]:
        scheduled["escalation"] = _escalation(compressed, days, start, frozen)
    return scheduled


MAX_WEEKLY_HOURS = 20  # beyond this, learning displaces the PoC delivery itself


def _escalation(plan: dict, days: list[dict], start: str | None, frozen: list[dict] | None) -> dict:
    """Costed options for the manager. The budget option is found by re-simulating the schedule at increasing
    weekly budgets (so it accounts for evaluation waits, holidays and leave), not by dividing hours by weeks."""
    begin = start or RUN_DATE.isoformat()
    current = round(
        sum(d["hours"] for d in days if d["date"] >= begin and d["hours"] > 0)
        / max(1, sum(1 for d in days if d["date"] >= begin and d["hours"] > 0))
        * 5,
        1,
    )
    needed = None
    for weekly in range(math.floor(current) + 1, MAX_WEEKLY_HOURS + 1):
        boost = {
            "event_type": "capacity_increase",
            "start": begin,
            "end": plan["deadline"],
            "weekly_learning_hours": weekly,
        }
        if not schedule(plan, to_days_with_event(days, boost), start, frozen)["deadline_risk"]:
            needed = weekly
            break
    budget = (
        f"raise the study budget to {needed} h/week from {begin} until the demo (simulated: meets the deadline)"
        if needed
        else f"no budget up to {MAX_WEEKLY_HOURS} h/week meets the deadline - scope change required"
    )
    return {
        "to": "reporting manager + PoC lead",
        "must_have_hours": sum(it["hours"] for it in plan["items"])
        + sum(it.get("hours_remaining", 0) for it in (frozen or []) if it["status"] == "IN_PROGRESS"),
        "current_weekly_hours": current,
        "recommended_weekly_hours": needed,
        "options": [
            budget,
            "pair-program the RAG lab with the PoC lead (counts as evaluated practice)",
            "negotiate demo scope: demo the RAG chain from a notebook and move the FastAPI wrapper after the demo",
        ],
        "decision": "HUMAN - manager chooses an option; system re-plans on the resulting event",
    }


def to_days_with_event(days: list[dict], event: dict) -> list[dict]:
    """Return a new capacity calendar with a schedule-change event applied (pure function).

    Leave and holidays are never overwritten by load events; an ``approved_leave`` event only respects holidays.
    """
    out = copy.deepcopy(days)
    if event["event_type"] not in CAPACITY_EVENTS:
        return out
    protected = {"public_holiday"} if event["event_type"] == "approved_leave" else set(UNAVAILABLE_REASONS)
    daily_hours = round(event["weekly_learning_hours"] / 5, 3)
    for day in out:
        if event["start"] <= day["date"] <= event["end"] and not protected & set(day["reasons"]):
            day["hours"] = daily_hours
            day["reasons"] = [*day["reasons"], event["event_type"]]
    return out


def timeline_diff(old: dict, new: dict) -> dict:
    o = {it["module_id"]: it for it in old["items"]}
    n = {it["module_id"]: it for it in new["items"]}
    rows = []
    for mid in list(o) + [m for m in n if m not in o]:
        a, b = o.get(mid), n.get(mid)
        if a and b:
            sh = (dt.date.fromisoformat(b["checkpoint_date"]) - dt.date.fromisoformat(a["checkpoint_date"])).days
            rows.append(
                {
                    "module_id": mid,
                    "change": (
                        f"FROZEN_{b['status']}"
                        if b.get("frozen") and not sh
                        else "IN_PROGRESS_RETIMED"
                        if b.get("frozen")
                        else "SHIFTED"
                        if sh
                        else "UNCHANGED"
                    ),
                    "status": b["status"],
                    "old_start": a["start_date"],
                    "new_start": b["start_date"],
                    "old_end": a["end_date"],
                    "new_end": b["end_date"],
                    "old_checkpoint": a["checkpoint_date"],
                    "new_checkpoint": b["checkpoint_date"],
                    "checkpoint_shift_days": sh,
                }
            )
        elif a and not b:
            rows.append({"module_id": mid, "change": "MOVED_TO_BACKLOG", "old_checkpoint": a["checkpoint_date"]})
        elif b:
            rows.append(
                {
                    "module_id": mid,
                    "change": "RESTORED_FROM_BACKLOG"
                    if mid in {x["module_id"] for x in old.get("backlog", [])}
                    else "ADDED",
                    "new_checkpoint": b["checkpoint_date"],
                }
            )
    return {
        "modules": rows,
        "old_completion": old["projected_completion"],
        "new_completion": new["projected_completion"],
        "old_deadline": old["deadline"],
        "new_deadline": new["deadline"],
        "deadline_risk_before": old["deadline_risk"],
        "deadline_risk_after": new["deadline_risk"],
        "prerequisites_preserved": new["prerequisites_preserved"],
    }


# ----------------------------------------------------------------------------- OLTP persistence (versioned)
def persist_version(plan: dict, trigger: str, lineage: dict, parent: int | None) -> int:
    con = oltp()
    pid = plan["pid"]
    plan_id = f"PLAN-{plan['employee_id']}"
    row = con.execute("select current_version from plans where plan_id=?", (plan_id,)).fetchone()
    ver = (row[0] + 1) if row else 1
    payload = json.dumps(plan, default=str)
    con.execute(
        "insert or replace into plans values (?,?,?,?,?,?,coalesce((select created_at from plans where plan_id=?),?),?)",
        (plan_id, pid, plan["track"], plan["status"], ver, None, plan_id, now_iso(), now_iso()),
    )
    con.execute(
        "insert into plan_versions values (?,?,?,?,?,?,?,?)",
        (plan_id, ver, parent, trigger, payload, json.dumps(lineage), sha256_obj(plan)[:16], now_iso()),
    )
    for it in plan["items"]:
        con.execute(
            "insert into plan_items values (?,?,?,?,?,?,?,?,?)",
            (
                plan_id,
                ver,
                it["seq"],
                it["module_id"],
                it["start_date"],
                it["end_date"],
                it["checkpoint_date"],
                it["hours"],
                it["status"],
            ),
        )
    con.commit()
    con.close()
    plan["plan_id"], plan["version"] = plan_id, ver
    return ver


def load_version(plan_id: str, version: int | None = None) -> dict:
    con = oltp()
    if version is None:
        version = con.execute("select current_version from plans where plan_id=?", (plan_id,)).fetchone()[0]
    payload = con.execute(
        "select payload_json from plan_versions where plan_id=? and version=?", (plan_id, version)
    ).fetchone()[0]
    con.close()
    p = json.loads(payload)
    p["version"] = version
    return p


def rollback(plan_id: str, to_version: int) -> int:
    """Rollback = new version whose content equals an earlier version (history is never rewritten)."""
    cur = load_version(plan_id)["version"]
    p = load_version(plan_id, to_version)
    p["status"] = "ROLLED_BACK_PENDING_APPROVAL"
    v = persist_version(p, f"rollback_to_v{to_version}", {"rollback_of": to_version}, parent=cur)
    log(STAGE, "plan_rolled_back", plan=plan_id, to_version=to_version, new_version=v)
    return v

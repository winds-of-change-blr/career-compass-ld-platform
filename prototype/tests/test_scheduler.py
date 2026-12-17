import pytest

from conftest import make_days, make_item
from ldp.errors import PrerequisiteViolationError
from ldp.stage5_engine.scheduler import (
    _verify_prerequisites,
    compress_for_deadline,
    freeze_progress,
    schedule,
    timeline_diff,
    to_days_with_event,
)

START = "2026-12-14"


def plan_of(items, deadline="2027-03-01", track="onboarding"):
    return {"track": track, "deadline": deadline, "items": items}


def test_modules_are_sequential_and_prerequisites_finish_first():
    items = [make_item("A", 3), make_item("B", 2, ["A"], seq=2)]
    out = schedule(plan_of(items), make_days(START, 20), start=START)
    a, b = out["items"]
    assert a["checkpoint_date"] < b["start_date"]
    assert out["prerequisites_preserved"]


def test_holidays_provide_no_capacity():
    days = make_days(START, 10, hours=1.0, holidays=frozenset({"2026-12-15"}))
    out = schedule(plan_of([make_item("A", 2)]), days, start=START)
    assert out["items"][0]["end_date"] == "2026-12-16"


def test_checkpoint_skips_unavailable_days():
    days = make_days(START, 10, hours=1.0, holidays=frozenset({"2026-12-15"}))
    out = schedule(plan_of([make_item("A", 1)]), days, start=START)
    # ends Mon 14th; next two *available* working days are 16th and 17th
    assert out["items"][0]["checkpoint_date"] == "2026-12-17"


def test_overflow_beyond_horizon_goes_to_backlog():
    out = schedule(plan_of([make_item("A", 50)]), make_days(START, 5), start=START)
    assert not out["items"] and out["backlog"][0]["status"] == "UNSCHEDULABLE_HORIZON"


def test_module_cannot_start_before_prerequisite_is_evaluated():
    items = [
        dict(make_item("A", 1), start_date="2026-12-14", end_date="2026-12-14", checkpoint_date="2026-12-16"),
        dict(make_item("B", 1, ["A"]), start_date="2026-12-15", end_date="2026-12-15", checkpoint_date="2026-12-17"),
    ]
    with pytest.raises(PrerequisiteViolationError):
        _verify_prerequisites(items)


def test_scheduler_fills_evaluation_wait_with_independent_work():
    items = [make_item("A", 1, seq=1), make_item("B", 1, ["A"], seq=2), make_item("C", 1, seq=3)]
    out = schedule(plan_of(items), make_days(START, 20), start=START)
    order = [i["module_id"] for i in out["items"]]
    by_id = {i["module_id"]: i for i in out["items"]}
    assert order == ["A", "C", "B"]  # C runs while A awaits evaluation
    assert by_id["B"]["start_date"] > by_id["A"]["checkpoint_date"]


def test_freeze_progress_splits_history_from_open_work():
    plan = schedule(
        plan_of([make_item("A", 2, seq=1), make_item("B", 4, seq=2), make_item("C", 2, seq=3)]),
        make_days(START, 20),
        start=START,
    )
    b = next(i for i in plan["items"] if i["module_id"] == "B")
    now = sorted(b["allocation"])[1]  # B is half done
    frozen, open_items = freeze_progress(plan, now)
    status = {i["module_id"]: i["status"] for i in frozen}
    assert status["B"] == "IN_PROGRESS" and 0 < next(i for i in frozen if i["module_id"] == "B")["hours_remaining"] < 4
    assert status["A"] in ("COMPLETED", "AWAITING_EVALUATION")
    assert [i["module_id"] for i in open_items] == ["C"]


def test_load_event_does_not_overwrite_leave():
    days = make_days(START, 5, hours=1.2)
    days[1].update(hours=0.0, reasons=["approved_leave"])
    event = {"event_type": "release_crunch", "start": START, "end": "2026-12-18", "weekly_learning_hours": 1.5}
    out = to_days_with_event(days, event)
    assert out[1]["hours"] == 0.0
    assert out[0]["hours"] == 0.3 and "release_crunch" in out[0]["reasons"]
    assert days[0]["hours"] == 1.2  # input untouched


def test_deadline_pressure_defers_nice_to_have_and_escalates(monkeypatch):
    import datetime as dt

    import ldp.stage5_engine.scheduler as sch

    monkeypatch.setattr(sch, "RUN_DATE", dt.date.fromisoformat(START))
    items = [make_item("MUST", 6, seq=1), make_item("NICE", 2, seq=2, must_have=False)]
    out = compress_for_deadline(plan_of(items, deadline="2026-12-18", track="workstack_shift"), make_days(START, 20))
    assert [b["module_id"] for b in out["backlog"]] == ["NICE"]
    assert out["deadline_risk"] and out["escalation"]["decision"].startswith("HUMAN")
    # the recommended budget is simulated, so applying it must actually meet the deadline
    weekly = out["escalation"]["recommended_weekly_hours"]
    if weekly:
        boost = {
            "event_type": "capacity_increase",
            "start": START,
            "end": "2026-12-18",
            "weekly_learning_hours": weekly,
        }
        compressed = dict(plan_of([make_item("MUST", 6)], deadline="2026-12-18", track="workstack_shift"))
        assert not schedule(compressed, to_days_with_event(make_days(START, 20), boost), START)["deadline_risk"]


def test_nice_to_have_prerequisite_of_must_have_is_kept():
    items = [make_item("BASE", 1, seq=1, must_have=False), make_item("MUST", 30, ["BASE"], seq=2)]
    out = compress_for_deadline(plan_of(items, deadline="2026-12-16", track="workstack_shift"), make_days(START, 60))
    assert "BASE" in {i["module_id"] for i in out["items"]}


def test_timeline_diff_reports_shift_in_days():
    old = schedule(plan_of([make_item("A", 2)]), make_days(START, 20), start=START)
    slow = schedule(plan_of([make_item("A", 2)]), make_days(START, 20, hours=0.5), start=START)
    row = timeline_diff(old, slow)["modules"][0]
    assert row["change"] == "SHIFTED" and row["checkpoint_shift_days"] > 0

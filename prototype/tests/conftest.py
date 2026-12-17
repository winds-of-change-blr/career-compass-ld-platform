from __future__ import annotations

import datetime as dt

import pytest


@pytest.fixture(scope="session")
def pipeline_run():
    """Run the full DAG once per session; end-to-end tests read its outputs."""
    from ldp.pipeline import run

    ctx, result = run(fresh=True)
    assert result.status == "SUCCESS", result.errors
    return ctx


def make_days(start: str, n_workdays: int, hours: float = 1.0, holidays: frozenset[str] = frozenset()) -> list[dict]:
    """Synthetic per-day capacity calendar (Mon-Fri only)."""
    days, day = [], dt.date.fromisoformat(start)
    while len(days) < n_workdays:
        if day.weekday() < 5:
            iso = day.isoformat()
            off = iso in holidays
            days.append(
                {
                    "date": iso,
                    "week_start": (day - dt.timedelta(days=day.weekday())).isoformat(),
                    "hours": 0.0 if off else hours,
                    "load_factor": 1.0,
                    "reasons": ["public_holiday"] if off else [],
                    "shift": "day",
                    "study_slot": "core hours 15:00-17:00",
                }
            )
        day += dt.timedelta(days=1)
    return days


def make_item(
    module_id: str, hours: float, prerequisites: list[str] | None = None, seq: int = 1, must_have: bool = True
) -> dict:
    return {
        "seq": seq,
        "module_id": module_id,
        "title": module_id,
        "hours": hours,
        "prerequisites": prerequisites or [],
        "must_have": must_have,
    }

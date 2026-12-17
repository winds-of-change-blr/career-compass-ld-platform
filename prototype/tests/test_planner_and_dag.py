import pytest

from ldp.errors import PrerequisiteCycleError
from ldp.stage5_engine.planner import order_modules
from ldp.stage6_orchestration.dag import DAG, Task


def mods(graph):
    return {m: {"prerequisites": pre} for m, pre in graph.items()}


def test_order_respects_prerequisites_then_priority():
    chosen = {
        "A": {"must_have": True, "priority": 1},
        "B": {"must_have": True, "priority": 9},
        "C": {"must_have": True, "priority": 5},
    }
    order = order_modules(chosen, mods({"A": [], "B": ["A"], "C": []}))
    assert order.index("A") < order.index("B")
    assert order[0] == "C"  # highest-priority module with no pending prerequisite goes first


def test_must_have_precedes_nice_to_have():
    chosen = {"N": {"must_have": False, "priority": 99}, "M": {"must_have": True, "priority": 1}}
    assert order_modules(chosen, mods({"N": [], "M": []})) == ["M", "N"]


def test_cycle_is_reported():
    chosen = {"A": {"must_have": True, "priority": 1}, "B": {"must_have": True, "priority": 1}}
    with pytest.raises(PrerequisiteCycleError):
        order_modules(chosen, mods({"A": ["B"], "B": ["A"]}))


def test_dag_isolates_failures_and_retries():
    calls = {"flaky": 0}

    def flaky(_):
        calls["flaky"] += 1
        if calls["flaky"] == 1:
            raise RuntimeError("transient")
        return "ok"

    def boom(_):
        raise ValueError("bad")

    dag = DAG("t").add(
        Task("flaky", flaky, retries=1, backoff_seconds=0),
        Task("boom", boom, ["flaky"], retries=0),
        Task("after_boom", lambda _: 1, ["boom"]),
        Task("optional", boom, ["flaky"], retries=0, critical=False),
    )
    result = dag.run({})
    assert result.tasks["flaky"] == "SUCCESS" and calls["flaky"] == 2
    assert result.tasks["boom"] == "FAILED"
    assert result.tasks["after_boom"] == "SKIPPED_UPSTREAM_FAILED"
    assert result.status == "FAILED"


def test_dag_rejects_cycles_and_unknown_deps():
    with pytest.raises(ValueError, match="cycle"):
        DAG("c").add(Task("a", print, ["b"]), Task("b", print, ["a"])).topological_order()
    with pytest.raises(ValueError, match="unknown"):
        DAG("u").add(Task("a", print, ["zzz"])).topological_order()

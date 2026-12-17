"""Minimal DAG orchestrator with Airflow-like semantics.

* explicit dependencies, validated up front (unknown deps and cycles fail fast)
* per-task retries with linear backoff
* failure isolation: dependants are marked ``SKIPPED_UPSTREAM_FAILED``
* non-critical tasks cannot fail the run (it becomes ``PARTIAL``)
* every transition is written to the structured audit log
"""

from __future__ import annotations

import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from ..common import Timer, log

STAGE = "orchestrator"


class TaskState(str, Enum):
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED_UPSTREAM_FAILED"


@dataclass
class Task:
    name: str
    fn: Callable[[dict[str, Any]], Any]
    deps: list[str] = field(default_factory=list)
    retries: int = 1
    critical: bool = True
    backoff_seconds: float = 0.2


@dataclass
class RunResult:
    status: str
    tasks: dict[str, str]
    timings_ms: dict[str, float]
    errors: dict[str, str]

    def as_dict(self) -> dict[str, Any]:
        return {"status": self.status, "tasks": self.tasks, "timings_ms": self.timings_ms}


class DAG:
    def __init__(self, name: str) -> None:
        self.name = name
        self.tasks: dict[str, Task] = {}

    def add(self, *tasks: Task) -> DAG:
        for task in tasks:
            if task.name in self.tasks:
                raise ValueError(f"duplicate task {task.name}")
            self.tasks[task.name] = task
        return self

    def topological_order(self) -> list[str]:
        for task in self.tasks.values():
            unknown = [d for d in task.deps if d not in self.tasks]
            if unknown:
                raise ValueError(f"{task.name} depends on unknown tasks {unknown}")
        order: list[str] = []
        done: set[str] = set()
        while len(order) < len(self.tasks):
            ready = [n for n, t in self.tasks.items() if n not in done and all(d in done for d in t.deps)]
            if not ready:
                raise ValueError(f"dependency cycle among {sorted(set(self.tasks) - done)}")
            for name in ready:
                order.append(name)
                done.add(name)
        return order

    def run(self, ctx: dict[str, Any]) -> RunResult:
        state: dict[str, TaskState] = {}
        timings: dict[str, float] = {}
        errors: dict[str, str] = {}
        log(STAGE, "dag_started", dag=self.name, tasks=len(self.tasks))

        for name in self.topological_order():
            task = self.tasks[name]
            if any(state.get(d) is not TaskState.SUCCESS for d in task.deps):
                state[name] = TaskState.SKIPPED
                log(STAGE, "task_skipped", "WARN", task=name)
                continue
            log(STAGE, "task_started", task=name)
            state[name] = self._run_task(task, ctx, timings, errors)

        failed_critical = any(s is TaskState.FAILED and self.tasks[n].critical for n, s in state.items())
        all_ok = all(s is TaskState.SUCCESS for s in state.values())
        status = "SUCCESS" if all_ok else ("FAILED" if failed_critical else "PARTIAL")
        log(STAGE, "dag_finished", dag=self.name, status=status, total_ms=round(sum(timings.values()), 1))
        return RunResult(status, {n: s.value for n, s in state.items()}, timings, errors)

    @staticmethod
    def _run_task(task: Task, ctx: dict[str, Any], timings: dict[str, float], errors: dict[str, str]) -> TaskState:
        for attempt in range(1, task.retries + 2):
            try:
                with Timer() as timer:
                    ctx[task.name] = task.fn(ctx)
            except Exception as exc:  # orchestrator boundary: record, retry, then isolate
                log(STAGE, "task_failed", "ERROR", task=task.name, attempt=attempt, error=repr(exc)[:160])
                if attempt > task.retries:
                    errors[task.name] = traceback.format_exc()
                    return TaskState.FAILED
                time.sleep(task.backoff_seconds * attempt)
            else:
                timings[task.name] = timer.ms
                log(STAGE, "task_succeeded", task=task.name, attempt=attempt, duration_ms=timer.ms)
                return TaskState.SUCCESS
        return TaskState.FAILED

"""Unified feature store: registry + offline store (DuckDB) + online store (SQLite).

Design
------
* One registry (``config/feature_registry.yaml``) and one transform library (``transforms.py``).
* Features are computed from a *context* assembled by :func:`build_context`. The context builder is
  storage-agnostic: it reads through a :class:`SilverRepository`, with one implementation per serving path
  (``DuckDBRepository`` offline, ``JsonRepository`` online). Any divergence between the two paths therefore
  shows up as a value mismatch, which :func:`materialise` treats as a hard failure.
* Point-in-time: fitment features are evaluated at the track's cut-off (``feature_as_of``); capacity
  features always look forward from the run date.
* Guards: registry-declared target/future columns raise :class:`LeakageError`; protected and proxy
  columns raise :class:`FairnessError` when requested as model inputs.
"""

from __future__ import annotations

import importlib
import inspect
import json
from collections.abc import Callable, Iterable
from typing import Any, Protocol

from ..common import RUN_DATE, SILVER, load_yaml, log, now_iso, read_json, sha256_bytes
from ..errors import FairnessError, LeakageError, TrainingServingSkewError
from ..stage3_storage.stores import oltp, wh
from . import transforms

STAGE = "4-features"
REGISTRY: dict[str, Any] = load_yaml("feature_registry.yaml")

# Silver columns that hold JSON-encoded collections once they land in the warehouse.
_JSON_COLUMNS = {"skills", "prerequisites", "tracks", "must", "nice", "reasons", "delta_skills", "in_jd_skills"}
_INT_COLUMNS = {"level", "rating", "version", "jd_version", "target_jd_version", "target_level", "active_months"}

Row = dict[str, Any]


# --------------------------------------------------------------------------------------------- versioning
def feature_set_version() -> str:
    """Registry version + hash of transform code + hash of registry content."""
    code_hash = sha256_bytes(inspect.getsource(transforms).encode())[:8]
    reg_hash = sha256_bytes(json.dumps(REGISTRY, sort_keys=True).encode())[:8]
    return f"{REGISTRY['version']}+code.{code_hash}+reg.{reg_hash}"


def _resolve(path: str) -> Callable[[dict, str], Any]:
    module, name = path.split(":")
    return getattr(importlib.import_module(module), name)


# --------------------------------------------------------------------------------------------- guards
def guard_columns(columns: Iterable[str], purpose: str = "training") -> None:
    """Refuse requests that touch leakage-blocked or fairness-protected columns."""
    columns = list(columns)
    blocked = REGISTRY["blocked_columns"]
    leaky = [c for c in columns if blocked.get(c, {}).get("leakage_class") in ("target", "future")]
    if leaky:
        reasons = "; ".join(blocked[c]["reason"] for c in leaky)
        raise LeakageError(f"{purpose} request touches leakage-blocked columns {leaky}: {reasons}")

    proxies = [c for c in columns if blocked.get(c, {}).get("fairness_class") in ("protected", "proxy_blocked")]
    protected_features = [
        name
        for view in REGISTRY["feature_views"].values()
        for name, meta in view["features"].items()
        if meta["fairness_class"] == "protected" and name in columns
    ]
    if proxies or protected_features:
        raise FairnessError(f"{purpose} request uses protected/proxy features {proxies + protected_features}")


# --------------------------------------------------------------------------------------------- repositories
class SilverRepository(Protocol):
    """Read access to Silver tables, filtered by entity."""

    def rows(self, table: str, pid: str | None = None) -> list[Row]: ...


class JsonRepository:
    """Online path: the operational copy of Silver served to the plan API."""

    def __init__(self) -> None:
        self._cache: dict[str, list[Row]] = {}

    def rows(self, table: str, pid: str | None = None) -> list[Row]:
        if table not in self._cache:
            path = SILVER / "tables" / f"{table}.json"
            self._cache[table] = read_json(path) if path.exists() else []
        data = self._cache[table]
        return [r for r in data if r.get("pid") == pid] if pid else list(data)


class DuckDBRepository:
    """Offline path: the OLAP warehouse. Normalises DuckDB types back to the Silver contract."""

    def __init__(self) -> None:
        self._con = wh()
        self._tables = {t[0] for t in self._con.execute("show tables").fetchall()}

    def close(self) -> None:
        self._con.close()

    def rows(self, table: str, pid: str | None = None) -> list[Row]:
        name = f"silver_{table}"
        if name not in self._tables:
            return []
        sql, params = f"select * from {name}", []
        if pid:
            sql, params = sql + " where pid = ?", [pid]
        cur = self._con.execute(sql, params)
        cols = [c[0] for c in cur.description]
        return [self._normalise(dict(zip(cols, r, strict=True))) for r in cur.fetchall()]

    @staticmethod
    def _normalise(row: Row) -> Row:
        out: Row = {}
        for key, value in row.items():
            if value is not None and value != value:  # NaN from pandas -> None
                value = None
            if key in _JSON_COLUMNS and isinstance(value, str):
                value = json.loads(value)
            elif key in _INT_COLUMNS and isinstance(value, float):
                value = int(value)
            out[key] = value
        return out


# --------------------------------------------------------------------------------------------- context
def build_context(repo: SilverRepository, pid: str) -> tuple[Row, dict[str, Any]]:
    """Assemble the transform input for one entity. Identical logic for every storage backend."""
    emp = repo.rows("dim_employee", pid)[0]

    def requirements(jd_id: str | None, version: int | None) -> list[Row]:
        if not jd_id:
            return []
        return [
            {"skill": r["skill"], "level": r["level"], "priority": r["priority"]}
            for r in repo.rows("jd_requirements")
            if r["jd_id"] == jd_id and r["version"] == version
        ]

    briefs = repo.rows("assignment_briefs", pid)
    brief = (
        {"must": briefs[0]["must"], "nice": briefs[0]["nice"], "demo_date": briefs[0]["demo_date"]} if briefs else None
    )
    evidence = repo.rows("skill_evidence", pid)

    context = {
        "pid": pid,
        "track": emp["track"],
        "shift_type": emp["shift_type"],
        "levels": {r["skill"]: r["level"] for r in repo.rows("current_levels", pid)},
        "jd_reqs": requirements(emp["jd_id"], emp["jd_version"]),
        "target_reqs": requirements(emp["target_jd_id"], emp["target_jd_version"]),
        "interview_positives": [
            {"rating": e["rating"], "event_time": e["event_time"]} for e in evidence if e["source"] == "interview"
        ],
        "improvements": repo.rows("improvements", pid),
        "unsaid": repo.rows("unsaid_items", pid),
        "appraisal_cycles": repo.rows("appraisal_cycles", pid),
        "competency_targets": {r["competency"]: r["target_level"] for r in repo.rows("competency_targets", pid)},
        "brief": brief,
        "schedule_days": sorted(repo.rows("schedule_days", pid), key=lambda d: d["date"]),
        "modules": repo.rows("modules"),
    }
    return emp, context


def context_online(pid: str) -> tuple[Row, dict[str, Any]]:
    return build_context(JsonRepository(), pid)


# --------------------------------------------------------------------------------------------- compute
def compute(context: dict[str, Any], as_of: str) -> dict[str, Any]:
    """Evaluate every registered feature that applies to the entity's track."""
    values: dict[str, Any] = {}
    for view, spec in REGISTRY["feature_views"].items():
        cutoff = as_of if view == "fitment_gap" else RUN_DATE.isoformat()
        for name, meta in spec["features"].items():
            tracks = meta.get("tracks")
            if tracks and context["track"] not in tracks:
                continue
            values[f"{view}.{name}"] = _resolve(meta["transform"])(context, cutoff)
    return values


def materialise(pids: list[str]) -> dict[str, Any]:
    """Compute features via both paths, fail on skew, then write offline + online stores."""
    version = feature_set_version()
    offline_repo, online_repo = DuckDBRepository(), JsonRepository()
    con_w, con_o = wh(), oltp()
    con_w.execute(
        "create table if not exists offline_features(pid varchar, feature varchar, value varchar, "
        "as_of varchar, feature_set_version varchar, computed_at varchar)"
    )
    entities: dict[str, Any] = {}
    try:
        for pid in pids:
            emp, ctx_offline = build_context(offline_repo, pid)
            _, ctx_online = build_context(online_repo, pid)
            as_of = emp["feature_as_of"]
            offline, online = compute(ctx_offline, as_of), compute(ctx_online, as_of)

            skew = {k: (offline[k], online.get(k)) for k in offline if offline[k] != online.get(k)}
            log(
                STAGE,
                "features_materialised",
                employee=emp["employee_id"],
                n=len(offline),
                as_of=as_of,
                skew="NONE" if not skew else json.dumps(skew),
            )
            if skew:
                raise TrainingServingSkewError(f"{emp['employee_id']}: {skew}")

            con_w.execute("delete from offline_features where pid = ? and feature_set_version = ?", [pid, version])
            for key, value in offline.items():
                con_w.execute(
                    "insert into offline_features values (?,?,?,?,?,?)",
                    [pid, key, json.dumps(value), as_of, version, now_iso()],
                )
                view, feature = key.split(".")
                con_o.execute(
                    "insert or replace into online_features values (?,?,?,?,?,?,?)",
                    (pid, view, feature, json.dumps(online[key]), as_of, version, now_iso()),
                )
            entities[pid] = {
                "employee_id": emp["employee_id"],
                "as_of": as_of,
                "features": offline,
                "skew_check": "PASS (offline == online)",
            }
        con_o.commit()
    finally:
        offline_repo.close()
        con_o.close()
        con_w.close()
    log(STAGE, "feature_set_version", version=version)
    return {"feature_set_version": version, "entities": entities}


def get_online_features(pid: str) -> dict[str, Any]:
    con = oltp()
    try:
        rows = con.execute("select feature_view, feature, value from online_features where pid = ?", (pid,)).fetchall()
    finally:
        con.close()
    return {f"{view}.{feature}": json.loads(value) for view, feature, value in rows}

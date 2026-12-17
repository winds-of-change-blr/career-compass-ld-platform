# ldp — L&D competency, onboarding & career-progression pipeline

A governed data and feature pipeline that turns HR, learning and schedule signals into personalised,
prerequisite-ordered training plans with objective evaluation criteria, and keeps those plans realistic
when people's work schedules change.

```
sources ─► Bronze ─► quality gates ─► Silver ─► {OLAP, vector, OLTP} ─► feature store ─► plan engine ─► event listener
                         │                                                                    │
                     quarantine                                                      versioned plans + diffs
```

Design rationale: `../Architecture_and_Pipeline_Report.pdf` and `docs/adr/`.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,report]"
ldp run              # full DAG on a fresh lakehouse (add -q for warnings/errors only)
make test lint typecheck
```

Without installing: `PYTHONPATH=src python -m ldp run`.

## CLI

| Command | Purpose |
|---|---|
| `ldp run [--keep-state]` | Run the DAG: ingestion → gates → Silver → stores → features → backtest → plans → events → RBAC → drift → metrics |
| `ldp gates` | Gate matrix for all records + quarantine tickets |
| `ldp plan EMP1002 [--version N]` | Plan with schedule and evaluation criteria |
| `ldp history EMP1003` | Version lineage (trigger, parent, content hash) |
| `ldp event EMP1001 approved_leave 2027-01-18 2027-01-22 --hours 0` | Emit a schedule-change event and print the timeline diff |
| `ldp rollback EMP1002 --to 1` | Non-destructive rollback (new version, history kept) |
| `ldp view-as sme_assessor` | RBAC field-level view of the promotion bundle |
| `ldp features EMP1003` | Online feature vector |
| `ldp erase EMP1002 [--dry-run \| --sandbox]` | DPDP erasure by pseudonymous ID across every layer, with a verification scan |

## Layout

```
src/ldp/
  stage1_ingestion/      connectors, retry/backoff, idempotent ledger, Bronze envelopes, dead-letter
  stage2_quality/        gates G01–G11, catalogue checks, PII policy, quarantine + fallback, RBAC
  stage3_storage/        Silver parsing & reconciliation, DuckDB OLAP, vector store, SQLite OLTP
  stage4_features/       transforms, feature store (parity check, guards), readiness backtest
  stage5_engine/         planner + rubric mapping, capacity scheduler, event listener
  stage6_orchestration/  DAG runner, versioning manifests, drift monitoring
  cli.py  errors.py  common.py  parsers.py  render.py
config/                  pipeline, feature registry, plan rules, taxonomy, RBAC (all versioned)
data/sources/            deterministic synthetic inputs (regenerate: make data)
tests/                   unit + end-to-end suite
docs/adr/                architecture decision records
tools/                   data generator, report figures, report builder
```

Generated at runtime: `lakehouse/` (Bronze, Silver, quarantine, dead-letter, DuckDB, vector index, SQLite)
and `outputs/` (plans, diffs, figures, quality, features, governance, monitoring, metrics, versions, logs).

## Scenarios in the synthetic data

| ID | Track | What it exercises |
|---|---|---|
| EMP1001 | Onboarding | Superseded JD reconciliation; Week-1 unsaid expectations (handoff, legacy tool, stakeholder); health note scrubbed |
| EMP1002 | Promotion | Competency-matrix gaps; post-nomination appraisal excluded (point-in-time); advisory readiness, committee-only |
| EMP1003 | PoC shift | Rotational shift (slot realigned, budget kept); transcript escalates a nice-to-have; deadline pull-in → backlog + escalation → manager decision |
| EMP1004 | Onboarding | Missing JD version, Aadhaar/PAN in resume, experience contradiction, hire/no-hire conflict, no roster feed → quarantined |
| EMP1005–1010 | Mixed | One injected defect each (no consent, future joining date, wrong type, retired JD, missing 360, unknown track) → quarantined; expected outcomes in `data/labels/` |

## Conventions

- `run_date` is pinned in `config/pipeline.yaml`; runs are deterministic and every run registers a manifest
  (data hashes, code hash, feature-set version, rule/taxonomy/RBAC versions) in `outputs/versions/`.
- Personal data is minimised inside the connector, before Bronze: government IDs and health text are dropped, contacts tokenised.
- Entity keys downstream of Bronze, and the persisted audit trail, use keyed pseudonyms (`P-…`).
- Scheduling is pass-first: a module starts only after its prerequisites have passed evaluation; recalculation freezes completed work.
- Domain failures raise typed exceptions from `ldp.errors`; the orchestrator owns retry and isolation.

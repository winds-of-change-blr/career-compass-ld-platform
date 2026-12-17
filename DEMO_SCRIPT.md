# Demo walkthrough script (under 5 minutes)

Before recording: `ldp -q run` to reset state. Use a terminal with a large font and split it into 2 panes if you can.

## 0:00-0:30 Context (show report page 1 + Figure 2)
"Three employee journeys: onboarding, promotion and PoC shift. The AI drafts; humans approve. Six stages, orchestrated as one DAG."

## 0:30-1:30 End-to-end run + quality gates
```
ldp run
```
Point at, as they scroll:
- `transient_failure_retrying` then `retry_succeeded` (HRMS 503, retry worked)
- `dead_lettered_unparseable` (corrupt partner upload)
- `G04_jd_version:SOFT` for EMP1001 (superseded JD reconciled to v3)
- the EMP1004 HARD failures, then `record_quarantined` and `fallback_route_applied`

Then:
```
ldp gates
```
"Ten records: our three cases pass; seven malformed ones are quarantined, each for its injected defect - missing JD version, no consent, a future joining date, a wrong data type, a retired JD, a missing 360, an unknown track. Seven out of seven, zero valid records blocked. Aadhaar, PAN and DOB in EMP1004's resume were dropped before they ever reached Bronze."

## 1:30-2:15 Features: skew, leakage, fairness
Point at log lines: `features_materialised ... skew=NONE`, `point_in_time_excluded` (Rohan's post-nomination appraisal), `leakage_guard_blocked auc_if_allowed=0.999`, `readiness_backtest` parity numbers. Show report Figure 4.

## 2:15-3:15 Plans + evaluation criteria for all three cases
```
ldp plan EMP1001
ldp plan EMP1002
ldp plan EMP1003
```
Call out: the on-call handoff (a Week-1 unsaid item) is scheduled first; prerequisites already met are skipped; every module has a task, rubric, pass threshold and named reviewer; pass-first - M-DE-202 starts only after M-DE-201 is evaluated; in Case 3 FastAPI comes after the RAG lab; the final checkpoints are human decisions.

## 3:15-4:30 Live schedule change
```
ldp event EMP1001 approved_leave 2027-01-18 2027-01-22 --hours 0
```
"A leave event arrives. In a few milliseconds we get a new version: work already completed is frozen, only open modules move, evaluation checkpoints move with them, the pass-first rule still holds, and manager and employee are notified."
Then show the PoC case already processed by the listener: open `outputs/plans/EMP1003_v2.md` (deadline pulled in: nice-to-have moved to backlog, escalation with options) and `outputs/figures/gantt_EMP1003_EVT-9006.png` (manager approved 12 h/week, so v3 is feasible).
```
ldp history EMP1003
ldp rollback EMP1001 --to 1
```

## 4:30-5:00 Governance, versioning, drift, quality bar
```
ldp view-as sme_assessor
```
Run `ldp erase EMP1002 --sandbox` (verified erasure: 35 locations -> 0). Show `outputs/versions/run_manifest_*.json` (data, code, feature, rules hashes) and `outputs/monitoring/drift_report.json` (JD concept drift and PSI triggers). Optionally flash `make test lint typecheck` (44 tests, ruff and mypy clean). Close: "Every plan is reproducible, auditable and human-approved."

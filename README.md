# Career Compass AI

Architecting AI Systems, Assignment 1 (EC1). BITS Pilani WILP, M.Tech AI/ML 2026. Group 91.

This is our prototype of a data and feature pipeline for an L&D system. It takes employee
records for three situations (a new hire, an internal promotion, and someone moved onto a PoC),
checks the data against quality gates, builds features, and drafts a training plan in
prerequisite order with evaluation criteria and a reviewer for every module. When a schedule
change comes in (leave, a release crunch, a PoC deadline moving) it re-plans only what is
affected and saves the result as a new plan version with a timeline difference. All data is synthetic,
and every plan is a draft that a manager or SME approves.

## Links

| What | Link |
|---|---|
| Live demo app (Streamlit) | https://career-compass-ld-platform.streamlit.app/ |
| Demo video and submission files (OneDrive) | [Open the OneDrive folder](https://wilpbitspilaniacin0-my.sharepoint.com/:f:/g/personal/2025ac05239_wilp_bits-pilani_ac_in/IgChGCKZgUuvSZJUUrltXgiKAU0A-DIu0m3qd9qRpn2TZ88?e=O9lrkM) |
| Source code (GitHub) | https://github.com/winds-of-change-blr/career-compass-ld-platform |
| Report (PDF) | [Architecture_and_Pipeline_Report.pdf](Architecture_and_Pipeline_Report.pdf) |
| Demo script | [DEMO_SCRIPT.md](DEMO_SCRIPT.md) |

The full write-up is in [Architecture_and_Pipeline_Report.pdf](Architecture_and_Pipeline_Report.pdf).
For the code in detail (stages, CLI, scenarios, conventions) see [prototype/README.md](prototype/README.md).

## What's where

| Path | What it is |
|---|---|
| `prototype/` | The pipeline: the `ldp` Python package in `src/ldp/` (one folder per stage), config, synthetic data, tests, ADRs, and the tools that build the data, figures and report |
| `prototype/outputs/` | Outputs from a full run: plans, diffs, quality report, features, drift, metrics, run manifests |
| `app/` | Streamlit demo app on top of the pipeline (`just app`) |
| `Architecture_and_Pipeline_Report.pdf` | The report |
| `DEMO_SCRIPT.md` | Script for the demo video (under 5 minutes) |
| `justfile` | Shortcuts for everything below |

## Setup

You need Python 3.12, [uv](https://docs.astral.sh/uv/) and [just](https://just.systems/).
If you don't have uv or just, `python3 setup.py` installs them and then runs `just setup`.

```bash
just setup    # creates .venv, installs the dependencies, git hooks, .env
just check    # lint, type check and tests
```

## Running it

| Command | What it does |
|---|---|
| `just run` | Runs the whole pipeline on a fresh lakehouse |
| `just run gates` | Quality gate matrix and quarantine tickets |
| `just run plan EMP1002` | A plan with its evaluation criteria (add `--version N` for an older one) |
| `just run history EMP1003` | Plan versions and what triggered each one |
| `just run event EMP1001 approved_leave 2027-01-18 2027-01-22 --hours 0` | Sends a schedule change and prints the before and after |
| `just run rollback EMP1002 --to 1` | Rolls back to an earlier version (history is kept) |
| `just run view-as sme_assessor` | What one role is allowed to see |
| `just run features EMP1003` | The online feature vector |
| `just run erase EMP1002 --sandbox` | DPDP erasure on a copy, with a verification scan |
| `just demo` | The walkthrough from `DEMO_SCRIPT.md` |
| `just test`, `just lint` | Tests, and lint plus type check |
| `just data`, `just figures`, `just report` | Rebuild the synthetic data, the report figures, the report PDF |
| `just clean` | Removes caches, the lakehouse and the app workspace |

`just run` and `just demo` rewrite `prototype/outputs/`. Use `git checkout -- prototype` to go
back to the committed outputs.

## Demo app

```bash
just app      # opens http://localhost:8501
```

Six pages, in the order of the demo: run the pipeline, quality gates, learning plans (with
evaluation criteria and role-based views), schedule change (with before and after timelines and
rollback), drift and fairness, and lineage with a DPDP erasure. The app works on its own copy of
`prototype/` in `runtime/app`, so it never changes the committed outputs. *Reset workspace* on
the first page starts again from scratch.

### Hosting the app

The app is live at https://career-compass-ld-platform.streamlit.app/. It is deployed on
[Streamlit Community Cloud](https://share.streamlit.io) straight from this repository: main file `app/main.py`, Python 3.12, dependencies from `requirements.txt` (which
installs `prototype/` plus Streamlit). Every push to `main` redeploys it.

## Team

| Name | BITS WILP ID |
|---|---|
| Krishna Kumar Ranjan | 2025AC05215 |
| Niraj Kumar | 2025AC05239 |
| Viganesh S M | 2025AC05287 |
| Vishal Kunwar | 2025AC05286 |
| Pritesh Durgapal | 2025AC05266 |

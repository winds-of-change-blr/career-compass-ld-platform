"""Build the Architecture & Pipeline Report (PDF) from the latest pipeline outputs."""

import glob
import json
import sys
from pathlib import Path

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
OUT_DIR = ROOT / "outputs"
pdfmetrics.registerFont(TTFont("DV", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("DVB", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"))
pdfmetrics.registerFont(TTFont("DVM", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"))
from reportlab.lib.fonts import addMapping

addMapping("DV", 0, 0, "DV")
addMapping("DV", 1, 0, "DVB")

BLUE, BLUE_L, INK, INK2, ORANGE_L = (
    colors.HexColor("#257de0"),
    colors.HexColor("#e8f2fd"),
    colors.HexColor("#191919"),
    colors.HexColor("#666666"),
    colors.HexColor("#fde3d5"),
)
ss = getSampleStyleSheet()
B = ParagraphStyle("b", parent=ss["Normal"], fontName="DV", fontSize=9.6, leading=13.2, spaceAfter=5, textColor=INK)
SM = ParagraphStyle("sm", parent=B, fontSize=7.6, leading=9.6, spaceAfter=0)
CAP = ParagraphStyle("cap", parent=B, fontSize=8, leading=10, textColor=INK2, spaceAfter=10)
H1 = ParagraphStyle("h1", parent=B, fontName="DVB", fontSize=15, leading=19, spaceBefore=6, spaceAfter=8, textColor=INK)
H2 = ParagraphStyle(
    "h2", parent=B, fontName="DVB", fontSize=11.5, leading=15, spaceBefore=8, spaceAfter=5, textColor=BLUE
)
H3 = ParagraphStyle("h3", parent=B, fontName="DVB", fontSize=9.8, leading=13, spaceBefore=5, spaceAfter=3)
CODE = ParagraphStyle(
    "code",
    parent=B,
    fontName="DVM",
    fontSize=7,
    leading=9,
    backColor=colors.HexColor("#f5f5f5"),
    borderPadding=4,
    spaceAfter=8,
)
BUL = ParagraphStyle("bul", parent=B, leftIndent=12, bulletIndent=2, spaceAfter=2)


def J(path):
    return json.loads(Path(path).read_text())


metrics = J(OUT_DIR / "metrics/metrics.json")
quality = J(OUT_DIR / "quality/quality_report.json")
feats = J(OUT_DIR / "features/feature_values.json")
bt = J(OUT_DIR / "features/readiness_backtest.json")
drift = J(OUT_DIR / "monitoring/drift_report.json")
rbac = J(OUT_DIR / "governance/rbac_views_case2.json")
manifest = max((J(p) for p in (OUT_DIR / "versions").glob("run_manifest_*.json")), key=lambda x: x["finished_at"])
plans = {e: J(OUT_DIR / f"plans/{e}_v1.json") for e in ["EMP1001", "EMP1002", "EMP1003"]}
diffs = {Path(p).stem: J(p) for p in glob.glob(str(OUT_DIR / "diffs/*.json"))}
logf = OUT_DIR / "logs" / f"run_{manifest['run_id']}.jsonl"  # the run this report describes
loglines = [json.loads(line) for line in Path(logf).read_text().splitlines()]

story = []


def P(text, style=B):
    story.append(Paragraph(text, style))


def bullets(items):
    for i in items:
        story.append(Paragraph(i, BUL, bulletText="•"))
    story.append(Spacer(1, 4))


def table(rows, widths, header=True, fs=7.6, zebra=True):
    st = ParagraphStyle("t", parent=SM, fontSize=fs, leading=fs + 2.2)
    sth = ParagraphStyle("th", parent=st, fontName="DVB", textColor=colors.white)
    data = [[Paragraph(str(c), sth if (header and r == 0) else st) for c in row] for r, row in enumerate(rows)]
    t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1 if header else 0)
    sty = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cccccc")),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]
    if header:
        sty.append(("BACKGROUND", (0, 0), (-1, 0), BLUE))
    if zebra:
        for r in range(1 if header else 0, len(rows)):
            if r % 2 == 0:
                sty.append(("BACKGROUND", (0, r), (-1, r), BLUE_L))
    t.setStyle(TableStyle(sty))
    story.append(t)
    story.append(Spacer(1, 8))


def fig(path, caption, width_mm=170):
    w, h = PILImage.open(path).size
    img = Image(str(path), width=width_mm * mm, height=width_mm * mm * h / w)
    story.append(KeepTogether([img, Paragraph(caption, CAP)]))


def code(text):
    story.append(
        Paragraph(
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br/>")
            .replace(" ", "&nbsp;"),
            CODE,
        )
    )


def on_page(c, d):
    c.saveState()
    c.setFont("DV", 7.5)
    c.setFillColor(INK2)
    c.drawString(
        18 * mm,
        10 * mm,
        "Architecting AI Systems - Assignment I | L&D Competency, Onboarding & Career Progression Pipeline",
    )
    c.drawRightString(192 * mm, 10 * mm, f"Page {d.page}")
    c.restoreState()


# ============================================================================ COVER
story.append(Spacer(1, 22 * mm))
P("Architecting AI Systems - Assignment I (EC1)", ParagraphStyle("c0", parent=B, fontSize=11, textColor=INK2))
P(
    "End-to-End Data &amp; Feature Pipeline for an AI-Enabled L&amp;D Competency, Onboarding &amp; Career Progression System",
    ParagraphStyle("c1", parent=H1, fontSize=21, leading=27),
)
P(
    "Architecture &amp; Pipeline Report - design, governance, prototype evidence and sample outputs",
    ParagraphStyle("c2", parent=B, fontSize=12, textColor=BLUE),
)
story.append(Spacer(1, 10 * mm))
P("Team Members - Group 91", H2)
table(
    [
        ["S. No.", "Student Name", "BITS WILP ID", "Contribution"],
        ["1", "Krishna Kumar Ranjan", "2025AC05215", "20%"],
        ["2", "Niraj Kumar", "2025AC05239", "20%"],
        ["3", "Viganesh S M", "2025AC05287", "20%"],
        ["4", "Vishal Kunwar", "2025AC05286", "20%"],
        ["5", "Pritesh Durgapal", "2025AC05266", "20%"],
    ],
    [16, 62, 48, 30],
    fs=9,
)
table(
    [
        ["Submission date", "16-12-2026"],
        ["Demo video (max 5 min)", "<b>[paste the video link here - shared so that all evaluators can open it]</b>"],
        [
            "Prototype",
            "Attached: Assignment1_LD_Pipeline.zip (under 8 MB) - code by pipeline stage, configs, synthetic data, "
            "generated outputs and logs, tests, this report, DEMO_SCRIPT.md",
        ],
        [
            "Prototype run",
            f"{manifest['run_id']} (run_date {manifest['run_date']}, pipeline v{manifest['versions']['pipeline_version']})",
        ],
    ],
    [42, 128],
    header=False,
    fs=9,
    zebra=False,
)
story.append(Spacer(1, 6 * mm))
P(
    "<b>One-line summary.</b> A runnable, governed pipeline that minimises personal data before it lands, blocks bad or "
    "privacy-unsafe records at quality gates (7/7 malformed records quarantined for the right reason, 0/3 valid records blocked), "
    "serves skew-free point-in-time features from one registry to offline and online paths, generates pass-first, "
    "prerequisite-ordered plans with rubric-based evaluation for onboarding, promotion and PoC shifts, and re-times them in "
    "milliseconds when a work-schedule event arrives, freezing completed work, with humans approving every consequential decision."
)
story.append(PageBreak())

# ============================================================================ 0 summary + tools
P("0. Executive summary and tool choices", H1)
m = metrics
lift = J(OUT_DIR / "metrics/skill_lift_SIMULATED.json")
lat = J(OUT_DIR / "metrics/latency_breakdown.json")
table(
    [
        ["Area", "Result in the prototype run"],
        [
            "Quality gates",
            f"10 records in a labelled test set: 3 valid ones pass (Case 1 with soft warnings: superseded JD reconciled, PII masked at landing); "
            f"7 malformed ones are quarantined - recall {m['nfr']['quarantine_recall']}, right reason {m['nfr']['quarantine_reason_accuracy']}, "
            f"false quarantine {m['nfr']['false_quarantine']}. Aadhaar/PAN/DOB/health are dropped before Bronze.",
        ],
        [
            "Plans",
            f"3 plans, {sum(len(p['items']) for p in plans.values())} modules, every module with task, weighted rubric, pass threshold and a named reviewer "
            f"(rubric clarity {m['ml_ai']['rubric_clarity_pct']}%). Pass-first: no module starts before its prerequisites have passed evaluation. "
            "All 3 plans fit their deadlines before disruption.",
        ],
        [
            "Event-driven re-timing",
            f"4 events processed, p95 {m['nfr']['schedule_update_latency_ms_p95']} ms per event vs 2,000 ms SLA; completed work frozen; "
            f"1 duplicate ignored (idempotent); 2 dead-lettered. Case 3 closes the human loop: escalation -> manager approves the simulated "
            "budget -> plan meets the moved demo date.",
        ],
        [
            "Skew / leakage / fairness",
            f"0 offline-online mismatches; leaky feature blocked (it would have produced AUC {bt['leaky']['auc_if_allowed']}); "
            f"leave-parity {bt['naive']['parity_leave']} -> {bt['fair']['parity_leave']}, shift-parity {bt['naive']['parity_shift']} -> {bt['fair']['parity_shift']} "
            f"for an AUC cost of {round(bt['naive']['auc'] - bt['fair']['auc'], 3)}.",
        ],
        [
            "Privacy and rights",
            f"{m['nfr']['pii_leaks_in_outputs']} PII leaks in a scan of every Silver table and plan; field-level RBAC for 6 roles; "
            "erasure by pseudonymous ID verified across all layers (worked example, Section 3).",
        ],
        [
            "Skill lift (SIMULATED)",
            f"On synthetic post-training rubric scores for Case 1: mean lift +{lift['mean_lift_levels']} levels, {lift['gaps_closed']} gaps closed; "
            "the failed module triggers remediation. Labelled synthetic; real values need real assessments.",
        ],
        [
            "Reproducibility",
            "Every run registers a manifest: content hashes of raw + Silver data, code hash, feature-set version, rules/taxonomy/RBAC/catalogue versions; plans are versioned with lineage and rollback.",
        ],
    ],
    [38, 132],
)
P("Tool choices and justification", H2)
table(
    [
        ["Concern", "Prototype tool", "Why", "Production equivalent"],
        ["Language / glue", "Python 3 (stdlib, pandas)", "Readable, runs on any laptop, rich data ecosystem", "Same"],
        [
            "Raw / Silver layer",
            "JSON envelopes on local disk",
            "Immutable, inspectable, content-hashed; zero infrastructure for evaluators",
            "S3/ADLS + Delta Lake or Iceberg",
        ],
        [
            "OLAP warehouse",
            "DuckDB",
            "Embedded columnar SQL; real point-in-time queries; single file",
            "Snowflake / BigQuery / Synapse",
        ],
        [
            "Vector / document store",
            "scikit-learn TF-IDF + cosine",
            "Deterministic, offline, explainable scores; same search() interface",
            "pgvector or Azure AI Search with embeddings",
        ],
        [
            "OLTP / online features",
            "SQLite",
            "Transactional plan versions, idempotent event inbox, outbox",
            "PostgreSQL + Redis",
        ],
        [
            "Feature store",
            "Custom registry (YAML) + one transform library",
            "Shows the Feast pattern explicitly: registry, offline/online parity, PIT, guards",
            "Feast / Databricks / Vertex Feature Store",
        ],
        [
            "Quality gates",
            "Python rule engine + regex PII scanner",
            "Reason-coded, severity-aware, testable",
            "Great Expectations + Presidio",
        ],
        [
            "Plan engine",
            "Rules (versioned YAML) + retrieval + Kahn topological sort",
            "Auditable decisions; no model can silently approve or fail anyone",
            "Same, plus an LLM drafting layer behind guardrails",
        ],
        [
            "Orchestration",
            "DAG runner (typed tasks, validated graph)",
            "Same semantics as Airflow (deps, retries, skip-on-failure) with no server",
            "Airflow / Prefect / Dagster + Kafka for events",
        ],
        [
            "Versioning",
            "Content hashes + run registry",
            "DVC-style reproducibility without a remote",
            "DVC / lakeFS + MLflow",
        ],
        [
            "Charts / report",
            "matplotlib, reportlab",
            "Generated from run outputs so report and prototype never disagree",
            "-",
        ],
    ],
    [28, 37, 60, 45],
)
story.append(PageBreak())

# ============================================================================ 1 CONOPS
P("1. Concept of Operations and problem framing", H1)
P(
    "The Enterprise L&amp;D &amp; Talent Platform Team needs learning that matches the real job rather than a static catalogue. "
    "The system tailors plans for three transitions, attaches objective evaluation to every module and keeps timelines realistic when work changes. "
    "<b>Posture:</b> the AI recommends and drafts; people review and approve. The system never approves a promotion, fails probation or rates performance."
)
table(
    [
        ["Journey", "Trigger and run mode", "Inputs", "Output", "Human gate"],
        [
            "1. New-hire onboarding",
            "Batch pre-joining draft; on-demand after the Week-1 check-in",
            "Resume, interview positives and gaps, active JD, Week-1 'unsaid' notes, KT docs",
            "Onboarding plan up to the probation checkpoint",
            "Hiring manager approves; probation outcome is human-only",
        ],
        [
            "2. Internal promotion",
            "Periodic promotion sweep (batch); on-demand at nomination",
            "Current and target JD, competency matrix, appraisals, 360, project history",
            "Readiness-gap plan up to the panel + advisory evidence pack",
            "Committee decides; score visible to the committee only",
        ],
        [
            "3. Work-stack / PoC shift",
            "On-demand when an employee is tagged to a PoC, secondment or short project",
            "Current stack, PoC brief, target platform, kickoff transcript, deadline",
            "Must-have-first ramp-up plan; backlog for nice-to-haves",
            "PoC manager approves; chooses options on escalation",
        ],
        [
            "All tracks",
            "Event-driven: release crunch, leave, travel, deadline shift",
            "HRMS, calendar, Jira and PoC tracker events",
            "New plan version + timeline diff + notifications",
            "Manager acknowledges when the deadline is at risk",
        ],
    ],
    [26, 36, 42, 36, 30],
)
fig(
    OUT_DIR / "figures/conops_flow.png",
    "Figure 1 - Personas and interaction posture. Green = human decision points; blue = system actions.",
)
P("Personas", H2)
table(
    [
        ["Persona", "Needs", "Sees (RBAC)", "Decides"],
        [
            "Employee",
            "A plan that reflects the real job; fair timelines",
            "Own plan, criteria, timeline, gaps",
            "Can contest an evaluation within 5 working days",
        ],
        [
            "Manager (hiring / reporting / PoC)",
            "Fast ramp-up without delivery slips",
            "Plan, gaps, feedback summary, busy/free",
            "Approves drafts, acknowledges risk, picks escalation options",
        ],
        [
            "L&amp;D partner",
            "Catalogue coverage, quality, aggregate metrics",
            "Plans, gaps, aggregates (feedback masked)",
            "Curates modules; resolves unmapped items",
        ],
        [
            "SME / mentor assessor",
            "Clear tasks and rubrics",
            "Criteria + submitted evidence only",
            "Scores the rubric and signs off",
        ],
        [
            "Promotion committee",
            "Evidence, not verdicts",
            "Readiness evidence, appraisal and 360 summaries",
            "Promotion decision",
        ],
        [
            "Data steward",
            "Fix bad records fast",
            "Reason codes, provenance, hashes (no content)",
            "Resolves quarantine tickets (48 h SLA)",
        ],
    ],
    [32, 42, 50, 46],
)
P("Operational constraints and must-not-do boundaries", H2)
bullets(
    [
        "<b>Constraints:</b> DPDP Act 2023 purpose limitation (L&amp;D consent is checked at gate G08); India data residency; learning time is capped by a weekly budget per track "
        "(onboarding 6 h, promotion 4 h, PoC 8 h); public holidays and approved leave give zero capacity; a schedule update must land in under 2 s; every output is reproducible.",
        "<b>Must not:</b> auto-approve promotions, fail probation or rate performance; use leave, shift, health or demographic data as readiness signals; show interview "
        "or committee notes outside RBAC; train or backtest on future outcomes (promotion result, post-training score, PoC result); build plans from quarantined records; "
        "store Aadhaar, PAN, DOB or health details.",
    ]
)
P("Data-source map", H2)
table(
    [
        ["Source", "Type", "Category", "Track", "System of record (simulated)"],
        ["Employee master, leave feed, shift roster", "Structured (JSON / CSV)", "Profile / schedule", "All", "HRMS"],
        [
            "JDs with versions and competency matrix",
            "Structured JSON",
            "Role profiles",
            "All",
            "Job architecture repository",
        ],
        ["Learning modules, rubric templates, SME directory", "Structured JSON", "Catalogue", "All", "LMS API"],
        [
            "Sprint, release, audit, quarter-close, PoC milestones",
            "Structured CSV",
            "Schedule",
            "All",
            "Calendars / Jira",
        ],
        ["Resumes", "Unstructured text (contains PII)", "Profile", "All", "ATS"],
        ["Interview scorecards", "Semi-structured JSON", "Profile", "Onboarding", "ATS"],
        ["Week-1 'unsaid' expectation notes", "Markdown with front matter", "Profile", "Onboarding", "Check-in form"],
        [
            "Appraisals, 360 feedback, project history",
            "Semi-structured JSON / CSV",
            "Profile",
            "Promotion",
            "Performance and 360 tools, PPM",
        ],
        ["PoC / assignment brief", "Markdown with front matter", "Profile", "PoC shift", "PoC tracker"],
        [
            "KT docs, meeting transcripts, meeting notes",
            "Unstructured (ad hoc)",
            "Ad hoc documents",
            "All",
            "SharePoint / Teams",
        ],
        ["Schedule-change events", "JSON lines", "Events", "All", "Event bus"],
        [
            "Historical promotion cohort (6,000 + 1,500)",
            "Structured CSV",
            "Backtest / drift baseline",
            "Promotion",
            "HR warehouse extract",
        ],
    ],
    [52, 33, 28, 20, 37],
    fs=6.9,
)
P("Success metrics - targets and prototype results", H2)
table(
    [
        ["Type", "Metric", "Definition", "Target", "Prototype"],
        [
            "Business",
            "Plan relevance",
            "% of plan hours traceable to an identified gap, unsaid item or prerequisite",
            ">= 95%",
            f"{m['business']['plan_relevance_traceable_hours_pct']}%",
        ],
        [
            "Business",
            "Gap coverage",
            "% of identified gaps covered by a plan or backlog module",
            ">= 95%",
            f"{m['business']['gap_coverage_pct']}%",
        ],
        [
            "Business",
            "Skill lift after training",
            "Mean (post-evaluation level - baseline level) per identified gap",
            ">= +1 level",
            f"+{lift['mean_lift_levels']} (SIMULATED, see below)",
        ],
        [
            "Business",
            "On-time completion",
            "Plans whose projected completion is before the deadline",
            ">= 90%",
            m["business"]["plans_within_deadline_before_events"] + " before disruption",
        ],
        [
            "ML/AI",
            "Rubric clarity",
            "Module has task + criteria weights summing to 1 + threshold + named reviewer",
            "100%",
            f"{m['ml_ai']['rubric_clarity_pct']}%",
        ],
        [
            "ML/AI",
            "Fairness parity",
            "Selection-rate ratio, leave vs none and shift vs day",
            ">= 0.80",
            f"{m['ml_ai']['fairness_parity_leave_fair']} / {m['ml_ai']['fairness_parity_shift_fair']}",
        ],
        [
            "ML/AI",
            "Readiness AUC (advisory)",
            "Temporal backtest AUC",
            ">= 0.75",
            f"{m['ml_ai']['readiness_auc_fair']}",
        ],
        ["ML/AI", "Training-serving skew", "Offline vs online feature mismatches", "0", "0"],
        [
            "NFR",
            "Schedule-update latency",
            "Per event: received -> validated -> re-timed -> versioned -> diff + notification committed",
            "p95 < 2 s",
            f"{m['nfr']['schedule_update_latency_ms_p95']} ms",
        ],
        [
            "NFR",
            "Quarantine recall / right reason / false quarantine",
            "On a labelled set of 10 records (data/labels): malformed caught / for the injected reason / valid blocked",
            "100% / 100% / 0",
            f"{m['nfr']['quarantine_recall']} / {m['nfr']['quarantine_reason_accuracy']} / {m['nfr']['false_quarantine']}",
        ],
        [
            "NFR",
            "PII leakage",
            "Aadhaar/PAN/personal email found in Silver or outputs",
            "0",
            str(m["nfr"]["pii_leaks_in_outputs"]),
        ],
        [
            "NFR",
            "Auditability",
            "Plan versions with full lineage (data, features, rules, run)",
            "100%",
            f"{m['nfr']['auditability_items_with_lineage_pct']}%",
        ],
    ],
    [16, 30, 68, 20, 36],
    fs=7.0,
)
P("Skill lift - worked example on SIMULATED scores", H3)
P(
    "No real post-training assessments exist yet, so the metric is demonstrated on <b>synthetic</b> rubric scores for Case 1 "
    "(<font face='DVM'>data/simulated/post_training_evaluations_SYNTHETIC.json</font>; never ingested, and post_training_score is "
    "leakage-blocked). Each module's weighted rubric score is compared with its pass threshold; a pass moves the skill to the "
    "module's level, a fail leaves the baseline and raises a remediation re-plan."
)
table(
    [["Module", "Rubric score", "Threshold", "Result"]]
    + [
        [
            r["module_id"],
            f"{r['rubric_pct']}%",
            f"{r['threshold_pct']}%",
            "pass" if r["passed"] else "FAIL - remediation + re-attempt",
        ]
        for r in lift["module_results"]
    ],
    [30, 30, 30, 80],
    fs=7.2,
)
table(
    [["Gap (skill)", "Baseline", "Target", "Post (simulated)", "Lift", "Target met"]]
    + [
        [g["skill"], g["baseline"], g["target"], g["post"], f"+{g['lift']}", "yes" if g["target_met"] else "no"]
        for g in lift["per_gap"]
    ]
    + [["Mean / closed", "", "", "", f"+{lift['mean_lift_levels']}", lift["gaps_closed"]]],
    [50, 22, 22, 30, 20, 26],
    fs=7.2,
)
P("Two latency numbers - what each measures", H3)
P(
    f"The SLA metric is <b>per-event handling time</b>: from the moment the listener takes an event off the queue until the new plan "
    f"version, timeline diff, online-feature refresh and notifications are committed (this run: "
    f"{', '.join(str(x) for x in lat['per_event_handle_ms'])} ms; p95 {m['nfr']['schedule_update_latency_ms_p95']} ms). "
    f"The <b>DAG task duration</b> for <font face='DVM'>schedule_event_listener</font> is much larger because it covers the whole batch of "
    f"{lat['events_received']} events (listener total {lat['listener_total_ms']} ms, including duplicate and dead-letter handling) "
    f"<i>plus</i> presentation work that is off the critical path: writing Markdown plans and rendering the before/after Gantt PNGs "
    f"({lat['rendering_ms']} ms with matplotlib). A user waiting for an updated timeline experiences only the per-event figure."
)
story.append(PageBreak())

# ============================================================================ 2 ingestion + storage
P("2. Data ingestion and multi-layer storage architecture", H1)
fig(
    OUT_DIR / "figures/arch_end_to_end.png",
    "Figure 2 - End-to-end architecture with run modes and human-in-the-loop controls.",
)
P("Ingestion flows", H2)
bc = {}
for rec in loglines:
    if rec["event"] == "landed_bronze":
        bc[rec["category"]] = bc.get(rec["category"], 0) + 1
table(
    [
        ["Category", "Sources", "Files landed", "Flow and error handling"],
        [
            "employee_profiles",
            "HRMS master, resumes, scorecards, Week-1 notes, appraisals, 360, projects, PoC briefs",
            bc.get("employee_profiles", 0),
            "Connector -> fetch with retry and exponential backoff -> content hash -> ledger check (idempotent) -> PII minimisation (drop IDs and health, tokenise contacts) -> Bronze envelope",
        ],
        [
            "role_profiles",
            "JD versions + competency matrix",
            bc.get("role_profiles", 0),
            "Same; versions kept side by side so superseded JDs can be reconciled",
        ],
        [
            "learning_catalog",
            "Modules, rubric templates, SME directory, partner upload",
            bc.get("learning_catalog", 0),
            "A corrupt partner upload goes to the dead-letter queue instead of failing the run",
        ],
        [
            "schedule_signals",
            "Leave feed, shift roster, work calendar",
            bc.get("schedule_signals", 0),
            "HRMS leave feed returned a simulated 503 on the first attempt; the retry succeeded",
        ],
        [
            "adhoc_documents",
            "KT doc, kickoff transcript, leads' meeting notes",
            bc.get("adhoc_documents", 0),
            "Minimised at landing (before Bronze), re-scanned before chunking into the vector store",
        ],
        [
            "schedule_events / historical_extract",
            "Event stream; backtest cohort",
            f"{bc.get('schedule_events', 0)} / {bc.get('historical_extract', 0)}",
            "Events are also consumed live by the listener (Section 5)",
        ],
    ],
    [27, 55, 16, 72],
)
P("Structured audit log - one complete line per key event (from this run)", H3)
WANTED = [
    ("Retry", lambda r: r["event"] == "transient_failure_retrying"),
    ("Retry succeeded", lambda r: r["event"] == "retry_succeeded"),
    ("Dead-letter", lambda r: r["event"] == "dead_lettered_unparseable"),
    ("Quarantine", lambda r: r["event"] == "record_quarantined"),
    ("Plan creation", lambda r: r["event"] == "plan_v1_persisted"),
    ("Recalculation", lambda r: r["event"] == "schedule_recalculated"),
]
log_rows = [["Event", "Full JSONL record (unabridged)"]]
for label, match in WANTED:
    rec = next(r for r in loglines if match(r))
    log_rows.append([label, f"<font face='DVM'>{json.dumps(rec)}</font>"])
table(log_rows, [24, 146], fs=6.6)
P(
    "Each audit record is one JSON line with run_id, stage, event, level and context. The persisted trail carries keyed pseudonyms "
    "(P-...) instead of employee IDs and never raw PII: gate findings record entity types and tokens only."
)
fig(
    OUT_DIR / "figures/storage_layers.png", "Figure 3 - Storage layers, what each holds, and the production equivalent."
)
P("Parsing, reconciliation and provenance of unstructured inputs", H2)
P(
    "<b>Week-1 'unsaid' expectations.</b> The manager's check-in note is split into items, each classified (undocumented handoff, legacy-tool quirk, informal stakeholder "
    "expectation, team norm). Skills are extracted from the taxonomy aliases, and each item is reconciled against the <i>active</i> JD:"
)
un = J(ROOT / "lakehouse/silver/tables/unsaid_items.json")
table(
    [["#", "Item (masked)", "Category", "Skills", "Reconciliation"]]
    + [[u["item_no"], u["text"][:95], u["category"], ", ".join(u["skills"]) or "-", u["reconciliation"]] for u in un],
    [6, 82, 32, 28, 22],
    fs=7,
)
P(
    "NOT_IN_JD_DELTA items become weighted gap items; handoff items get a 1.5x urgency boost, which is why the on-call module is scheduled first. "
    "IN_JD_REINFORCES items become on-the-job notes attached to the matching module (e.g. the undocumented DAG naming convention is attached to Airflow fundamentals). "
    "UNMAPPED_SEMANTIC items go through vector retrieval: 'present pipeline health at the fortnightly ops review' mapped to M-BEH-130 (cosine 0.197, threshold 0.12). "
    "A health remark in the same note was dropped by the landing filter, so it never reached Bronze. Each row keeps prov_bronze_id, line number, author role and capture time."
)
P(
    "<b>Short-notice PoC briefs and ad hoc documents.</b> The PoC brief's front matter gives must-have and nice-to-have stacks plus the demo date. Ad hoc documents are linked "
    "to an employee by entity mention (first name, assignment ID, team) and reconciled against the current assignment. In the POC-117 kickoff transcript, the customer asks for "
    "'groundedness above 0.8', so llm_evaluation is escalated from nice-to-have to must-have (ESCALATE_NICE_TO_MUST). The KT handoff doc is linked to Case 1 and "
    "attached as reference reading to the on-call and Informatica modules. Superseded JD v2 in Case 1's scorecard is reconciled to v3, with the diff logged "
    "(added: airflow L3 must, data_quality must, dbt, git, data_modeling, stakeholder_communication; removed: informatica). This is why the Informatica need surfaces as an "
    "<i>unsaid</i> delta rather than a JD requirement."
)
story.append(PageBreak())

# ============================================================================ 3 quality + governance
P("3. Data profiling, quality gates and privacy scrubbing", H1)
P(
    "<b>Where privacy is enforced.</b> Personal sources (profiles, resumes, scorecards, notes, briefs, ad hoc documents) pass through a "
    "minimisation filter <i>inside the ingestion connector, before anything is written to Bronze</i>. Aadhaar, PAN, DOB and health or "
    "other special-category sentences are dropped irreversibly; e-mail, phone and address are replaced by keyed tokens whose originals "
    "live only in the restricted vault. The Bronze envelope keeps a value-free redaction log (entity type, action, owner) and the list "
    "of data subjects, so the gates can still raise over-collection alerts and erasure can find every envelope. As a result, no layer "
    "- Bronze included - holds government IDs or health data (enforced by <font face='DVM'>ingest.minimise_before_landing</font>, "
    "verified by gate G10b and by the test <font face='DVM'>test_bronze_never_holds_government_ids_or_health_data</font>)."
)
table(
    [
        ["Gate", "Check", "Severity", "On failure"],
        [
            "G01",
            "Mandatory fields per track (e.g. jd_version, consent, nomination_date, assignment_id)",
            "HARD",
            "Quarantine",
        ],
        ["G02", "Schema types (numeric experience, valid track value)", "HARD", "Quarantine"],
        ["G03", "Required documents per track (resume + scorecard / appraisals + 360 / brief)", "HARD", "Quarantine"],
        [
            "G04 / G04b",
            "JD version exists in the repository and is current; target JD has a competency matrix",
            "HARD if missing or retired; SOFT if superseded",
            "Superseded -> reconcile to the active version and log the skill diff",
        ],
        ["G05", "Declared vs resume-derived experience (> 3 years apart = contradiction)", "HARD", "Quarantine"],
        [
            "G06 / G06b",
            "Sharp feedback conflict: rating spread >= 3 on one skill, or hire + no-hire",
            "HARD / SOFT",
            "Quarantine for human review",
        ],
        ["G07", "Schedule feed present (shift roster)", "HARD", "Quarantine - capacity cannot be computed"],
        ["G08", "DPDP consent for the purpose learning_and_development", "HARD", "Quarantine"],
        ["G09", "Date sanity (joining date present and not in the future)", "HARD", "Quarantine"],
        [
            "G10",
            "PII minimised at landing: surfaces the redaction log; Aadhaar/PAN/DOB/health trigger an over-collection alert",
            "SOFT",
            "Alert to the DPO; record continues",
        ],
        [
            "G10b",
            "Defence in depth: re-scan of every parsed document for residual PII",
            "HARD",
            "Quarantine (landing filter failed)",
        ],
        ["G11", "Provenance complete (every input has a Bronze hash)", "HARD", "Quarantine"],
        [
            "C01-C03",
            "Catalogue schema; rubric version current; prerequisite graph is acyclic",
            "HARD / SOFT",
            "Drop invalid module; auto-upgrade rubric (M-DE-230 RB-LAB v1 -> v2)",
        ],
    ],
    [18, 82, 28, 42],
    fs=7.2,
)
P("Labelled test set: 3 valid and 7 malformed records", H2)
P(
    "Quarantine recall measured on one record would prove nothing, so the dataset contains six more malformed records. Each is valid "
    "except for one injected defect, so the expected reason code is unambiguous. Expected outcomes live in "
    "<font face='DVM'>data/labels/expected_gate_outcomes.json</font>, outside the ingested sources, and are checked by the pipeline "
    "metrics and by the test suite."
)
labels = J(ROOT / "data" / "labels" / "expected_gate_outcomes.json")
from ldp.stage2_quality.pii import pseudonymous_id

ticket_reasons = {t["employee_pid"]: t["reasons"] for t in quality["tickets"]}
table(
    [["Record", "Injected defect / case", "Expected", "Expected reason", "Actual result"]]
    + [
        [
            e,
            lab.get(
                "defect",
                {
                    "EMP1001": "Case 1 (onboarding)",
                    "EMP1002": "Case 2 (promotion)",
                    "EMP1003": "Case 3 (PoC shift)",
                }.get(e, ""),
            ),
            lab["expected"],
            ", ".join(lab.get("reasons", [])) or "-",
            quality["status"][e]
            + (
                f" ({', '.join(ticket_reasons.get(pseudonymous_id(e), []))})"
                if quality["status"][e] == "QUARANTINED"
                else ""
            ),
        ]
        for e, lab in labels.items()
    ],
    [16, 46, 22, 36, 50],
    fs=6.6,
)
P(
    f"Result: recall {m['nfr']['quarantine_recall']}, correct reason {m['nfr']['quarantine_reason_accuracy']}, false quarantine "
    f"{m['nfr']['false_quarantine']}. EMP1004 also had Aadhaar, PAN and DOB in the resume; they were dropped before Bronze "
    "and raised the over-collection alert (G10)."
)
P("Gate matrix (all 10 records)", H3)
gm = quality["gate_matrix"]
gates = sorted({g for v in gm.values() for g in v})
SHORT = {"PASS": "P", "SOFT": "S", "HARD": "H", "-": "-"}
table(
    [["Gate"] + [e.replace("EMP", "") for e in gm]]
    + [[g] + [SHORT.get(gm[e].get(g, "-"), "-") for e in gm] for g in gates]
    + [
        ["RESULT"]
        + [{"PASS": "PASS", "PASS_WITH_WARNINGS": "PASS*", "QUARANTINED": "Q"}[quality["status"][e]] for e in gm]
    ],
    [50] + [12] * len(gm),
    fs=6.8,
)
P(
    "P = pass, S = soft (auto-remediated, warning), H = hard (quarantine), - = not applicable; PASS* = pass with warnings, Q = quarantined.",
    CAP,
)
t4 = next(t for t in quality["tickets"] if t["employee_pid"] == pseudonymous_id("EMP1004"))
P(
    f"<b>Quarantine and fallback.</b> Each quarantined record is written, already minimised, to <font face='DVM'>lakehouse/quarantine/</font> "
    f"with a reason-coded ticket for the HR-Ops data steward (48 h SLA; e.g. {t4['ticket_id']} for EMP1004). Fallback route: "
    f"<i>{t4['fallback']['route']}</i> - a provisional starter pack (Git workflow, domain basics, on-call awareness) so the joiner is not "
    "idle. It is flagged PROVISIONAL and excluded from the feature store, model training and metrics. A later schedule event for "
    "EMP1004 (EVT-9004) was dead-lettered as EMPLOYEE_QUARANTINED, which shows the bad record cannot leak downstream. "
    "<b>Correction</b> follows the same path: the steward fixes the source record, re-ingestion produces a new content hash, and the "
    "record flows through the gates normally."
)
P("Erasure by pseudonymous ID - worked example", H2)
er = J(next(iter(sorted((OUT_DIR / "governance").glob("erasure_worked_example_*.json")))))
P(
    f"Request: erase the Case 2 employee (pseudonym <font face='DVM'>{er['employee_pid']}</font>) under DPDP s.12. "
    "<font face='DVM'>ldp erase EMP1002</font> derives the pseudonym, deletes or redacts the subject in every layer, then runs a "
    "verification scan of every Bronze/Silver/quarantine/dead-letter file, every OLAP table and every generated output. "
    "For the report it runs with <font face='DVM'>--sandbox</font> against a copy of the lakehouse, so the Case 2 outputs shown "
    "elsewhere stay intact; in production it runs in place."
)
d = er["deleted"]
table(
    [
        ["Layer", "Action", "Count"],
        [
            "Bronze",
            "single-subject envelopes deleted (resume, appraisals, 360, projects)",
            d["bronze_envelopes_deleted"],
        ],
        [
            "Bronze",
            "multi-subject envelopes redacted and re-hashed (HRMS master, leave feed, roster, events)",
            d["bronze_envelopes_redacted"],
        ],
        ["Ingestion ledger", "content hashes forgotten (re-ingest will not be skipped)", d["ledger_entries_forgotten"]],
        ["Silver", "rows deleted across all Silver tables", d["silver_rows_deleted"]],
        ["Silver / quarantine / vault", "dossier and vault files deleted", d["dossier_quarantine_vault_files_deleted"]],
        ["OLAP (DuckDB)", "rows deleted from silver_* and offline_features", d["olap_rows_deleted"]],
        ["OLTP (SQLite)", "plans, versions, items, diffs, online features, inbox, outbox rows", d["oltp_rows_deleted"]],
        [
            "Outputs",
            "plan / diff / Gantt files deleted; reports redacted",
            f"{d['output_files_deleted']} / {d['output_files_redacted']}",
        ],
        [
            "Verification",
            f"locations holding the subject: before {er['locations_holding_subject_before']}, after {len(er['verification_scan_residual_locations'])}",
            "VERIFIED" if er["verified"] else "FAILED",
        ],
    ],
    [36, 110, 24],
    fs=7.2,
)
P(
    f"Certificate {er['certificate_id']} is written to <font face='DVM'>outputs/governance/</font>. Retained by design: the audit trail "
    "(pseudonym only), needed to evidence compliance. Source systems (HRMS, ATS) erase their own copies on the same ticket.",
    SM,
)
P("Privacy, RBAC and DPDP Act 2023 controls", H2)
table(
    [
        ["DPDP principle / HR rule", "Control in the design", "Where it is enforced"],
        [
            "Purpose limitation and consent (s.4-6)",
            "Processing only for 'learning_and_development'; consent and notice version checked",
            "Gate G08; consent on the HRMS record",
        ],
        [
            "Data minimisation",
            "Aadhaar, PAN, DOB and health text dropped irreversibly <b>before Bronze</b>; contact details tokenised",
            "ingest.minimise_before_landing(); re-checked by G10b",
        ],
        [
            "Pseudonymisation",
            "Employee keyed by an HMAC pseudonym (P-...) in Silver, features, plans and the audit trail",
            "pii.pseudonymous_id(); AuditLog",
        ],
        [
            "Security safeguards (s.8)",
            "Restricted vault for reversible contact tokens (KMS + DPO-only in production); access audit for every view",
            "restricted_pii_vault/, OLTP access_audit",
        ],
        [
            "Restricted HR inputs",
            "Raw interview notes, committee notes, raw 360 comments and calendar details restricted by role",
            "config/rbac_policy.yaml -> rbac.view()",
        ],
        [
            "Data-principal rights (s.11-13)",
            "Access = employee role view; correction = steward ticket + re-ingestion; erasure = ldp erase (verified)",
            "stage2_quality/erasure.py",
        ],
        [
            "Retention",
            "Bronze (already minimised) 180 days; Silver for the plan lifetime + 1 year; vault 180 days",
            "Lifecycle policies (production)",
        ],
        [
            "Breach / over-collection",
            "Over-collection alert when Aadhaar/PAN arrive in a source document",
            "G10 remediation.dpdp_overcollection_alert",
        ],
    ],
    [38, 82, 50],
    fs=7.2,
)
roles = list(rbac)
table(
    [["Role", "Visible fields", "Masked", "Denied (count)"]]
    + [
        [r, ", ".join(rbac[r]["visible"]) or "-", ", ".join(rbac[r]["masked"]) or "-", len(rbac[r]["denied"])]
        for r in roles
    ],
    [30, 90, 32, 18],
    fs=7,
)
P(
    "Table: field-level views of the Case 2 promotion bundle. Only the promotion committee sees the advisory readiness score; the SME assessor sees evaluation "
    "criteria only; the data steward sees reason codes and provenance but no content.",
    CAP,
)
story.append(PageBreak())

# ============================================================================ 4 features
P("4. Feature engineering and the unified feature store", H1)
P(
    "All features are declared once in <font face='DVM'>config/feature_registry.yaml</font> and implemented once in "
    "<font face='DVM'>stage4_features/transforms.py</font> as pure functions <i>f(context, as_of)</i>. Two context loaders feed them: offline from the DuckDB warehouse and "
    "online from the operational path. Materialisation computes every feature both ways and fails the run if any value differs (skew check). "
    "The feature-set version is the registry version plus hashes of the transform code and the registry, so any change to a formula creates a new version automatically."
)
table(
    [
        ["Feature (view)", "Sources", "Formula", "Skew / leakage / bias safeguard"],
        [
            "jd_skill_coverage (fitment)",
            "skill_evidence, jd_requirements",
            "sum w*min(evid,req)/req / sum w; w=1 must, 0.6 should",
            "Same transform online/offline; promotion uses the target JD",
        ],
        [
            "skill_gap_index (fitment)",
            "same",
            "sum w*max(0,req-evid) / sum w*req",
            "Levels resolved as of the cut-off only",
        ],
        [
            "interview_strength",
            "interview_feedback",
            "mean(positive ratings)/5, event_time <= as_of",
            "Point-in-time filter",
        ],
        [
            "improvement_severity",
            "interview, 360, appraisal gaps",
            "sum sev / (3n), sev low=1 med=2 high=3",
            "360 used only if collected before the cut-off",
        ],
        ["unsaid_responsibility_delta", "unsaid_items, JD", "NOT_IN_JD items / all items", "Provenance per item"],
        [
            "appraisal_strength",
            "appraisal_cycles",
            "Active-month-weighted mean of rating/5, finalised <= as_of",
            "Pro-rated, never zero-filled (leave-fair); post-nomination cycle excluded",
        ],
        [
            "promotion_readiness_gap",
            "competency_targets, levels",
            "sum max(0,target-current) / sum target",
            "Frozen at the nomination date for every candidate",
        ],
        ["stack_delta", "levels, PoC brief", "1 - |known must-haves| / |must-haves| (known = L>=2)", "-"],
        [
            "ramp_up_urgency",
            "brief, schedule_days, catalogue",
            "must-have module hours (with unmet prerequisites) / available hours before the demo",
            "> 1 means infeasible -> escalate",
        ],
        [
            "weekly_available_hours_4w",
            "schedule_days",
            "Mean weekly learning hours over the next 4 weeks",
            "Recomputed online on every schedule event",
        ],
        ["high_load_weeks_8w", "schedule_days", "Weeks with release/audit/travel/freeze load", "-"],
        [
            "rotational_shift",
            "shift roster",
            "On a rotational roster",
            "PROTECTED: realigns study slots only; refused as a model input",
        ],
    ],
    [34, 32, 62, 42],
    fs=7,
)
P("Feature values materialised in this run (offline = online for all of them)", H2)
fv = feats["entities"]
names = sorted({k for v in fv.values() for k in v["features"]})
order = sorted(fv.values(), key=lambda v: v["employee_id"])
table(
    [["Feature"] + [f"{v['employee_id']} (as_of {v['as_of']})" for v in order]]
    + [[n.split(".")[1]] + [str(v["features"].get(n, "n/a")) for v in order] for n in names],
    [52, 39, 39, 39],
    fs=7.2,
)
P(
    "<b>Reading the fitment features per track.</b> jd_skill_coverage and skill_gap_index are measured against the requirement set that matters for "
    "the transition: the active JD for onboarding, the target-role JD for promotion, and the <i>PoC's required stack</i> (must-haves at L2 as 'must', "
    "nice-to-haves as 'should') for a work-stack shift. Measuring Case 3 against her current Backend Engineer JD would give a meaningless 1.0 / 0.0 - "
    "she already does that job. Against the PoC stack, coverage is low and the gap high, consistent with stack_delta = 1.0 (none of the must-have "
    "GenAI skills is at L2 yet) and with ramp_up_urgency (must-have hours / hours available before the demo)."
)
P("Training-serving skew, data leakage and fairness - how each is prevented", H2)
bullets(
    [
        "<b>Skew:</b> one registry and one transform library; two storage engines must produce identical contexts; <font face='DVM'>materialise()</font> raises an error on any mismatch "
        "(this run: 0 mismatches across all features for all three employees); feature values carry feature_set_version into plan lineage.",
        "<b>Point-in-time correctness:</b> each track has a cut-off (promotion = nomination date 2026-12-01). Case 2's H1 FY26-27 mid-year review was finalised on 2026-12-10, "
        "<i>after</i> the cut-off, so it was excluded (logged <font face='DVM'>point_in_time_excluded</font>). Using it would have raised Rohan's design-review and leadership levels "
        "with information other candidates in the same sweep did not have.",
        f"<b>Label / future leakage:</b> promotion_outcome, post_training_score, poc_outcome and probation_decision are registry-blocked. The backtest deliberately tries to train with "
        f"post_training_score: the guard raises LeakageError. Had it been allowed, AUC would have been {bt['leaky']['auc_if_allowed']} - a too-good-to-be-true signature. "
        f"The temporal split (train as_of &lt; 2025-08-01, test after) prevents look-ahead.",
        f"<b>Fairness:</b> hours_logged_last_quarter (a proxy for leave and shift duty) and zero-filled appraisal are blocked. Historical labels in the cohort are biased against people "
        f"who took leave (historical label parity {bt['historical_label_parity_leave']}). A naive model reproduces that bias; the fair model uses registry features plus Kamiran-Calders "
        f"reweighing, with group membership used only as a training weight, never as an input. Rotational-shift staff keep the same weekly budget; only their study slot moves to "
        f"16:00-18:00 before a night shift.",
    ]
)
fig(
    OUT_DIR / "figures/fairness_leakage.png",
    "Figure 4 - Readiness backtest on a 6,000-person synthetic cohort: parity improves to above the 0.8 rule with ~0.01 AUC cost; the leaky feature is blocked.",
)
adv = plans["EMP1002"].get("advisory_readiness", {})
P(
    f"Case 2's advisory readiness probability is <b>{adv.get('readiness_probability')}</b> (contributions: "
    + ", ".join(f"{k} {v:+}" for k, v in adv.get("contributions", {}).items())
    + "). It is shown to the promotion committee only, as evidence next to the plan, never as a decision."
)
story.append(PageBreak())

# ============================================================================ 5 plan engine
P("5. Customised plan, evaluation criteria and dynamic schedule engine", H1)
P("Generation logic", H2)
bullets(
    [
        "<b>Gap items</b> from each source with versioned weights (rules-3.2): JD must 1.0 / should 0.6, interview gap 0.9, unsaid 0.8 (x1.5 for handoffs), "
        "competency matrix 1.0, 360 0.7, PoC must 1.0 / nice 0.3; severity multiplier 0.8 / 1.0 / 1.3; a corroboration bonus when several sources agree. "
        "Priority = weight x (target - current).",
        "<b>Module selection:</b> the smallest module that reaches the target level for the skill, preferring the employee's track; semantic retrieval when no skill maps.",
        "<b>Prerequisite closure:</b> add missing prerequisites, but skip any whose skills the learner already holds (e.g. Case 1 skips M-DE-110 and M-DE-101; Case 2 "
        "skips M-OPS-150 and M-BEH-130), so experienced people are not sent to basics. Catalogue prerequisites follow real dependencies: the FastAPI wrapper "
        "(M-GA-450) exposes the RAG chain, so it requires M-GA-430; the demo dry-run (M-GA-460) needs a working chain, so it requires M-GA-430 too.",
        "<b>Evaluation criteria:</b> each module carries a practical task, the active rubric version with weighted criteria and evidence types, a pass threshold, a "
        "named reviewer (SME by skill family, reporting manager, mentor or PoC lead), a 10% L&amp;D spot-check and a contest window. The rubric type matches the "
        "task: interview shadowing (M-LD-330) uses the shadow / reverse-shadow rubric; the cost-saving proposal (M-LD-360) uses the written-artifact rubric.",
        "<b>Pass-first scheduling:</b> a module may start only <i>after</i> every prerequisite has passed its evaluation checkpoint. The scheduler is a list "
        "scheduler: modules are taken in priority order, and if the next one is waiting for an evaluation, the first independent module behind it is worked on "
        "instead (no idle time); if nothing is ready, the learner waits. Reviewer lead time depends on the assessment type: auto-graded knowledge checks the "
        "same day, labs the next working day, observed practice, shadowing, written artifacts and demos after 2 working days - never on leave or a holiday. "
        "A failed evaluation raises a remediation event and the dependants are re-timed. The invariant is enforced in code (PrerequisiteViolationError).",
        "<b>Deadline policy:</b> deadline risk is flagged. For PoC shifts, nice-to-haves that have not started move to a post-assignment backlog; must-haves are never "
        "dropped. Remaining risk is escalated with options; the budget option is found by <i>re-simulating</i> the schedule at increasing weekly budgets.",
    ]
)
for emp, label in [
    ("EMP1001", "Case 1 - New-hire onboarding (Ananya Rao, Data Engineer II)"),
    ("EMP1002", "Case 2 - Promotion (Rohan Mehta, SSE -> Engineering Lead)"),
    ("EMP1003", "Case 3 - PoC shift (Priya Nair, Java backend -> GenAI RAG PoC-117)"),
]:
    p = plans[emp]
    P(label, H3)
    P(
        f"Deadline {p['deadline']} | projected completion {p['projected_completion']} | {p['total_hours']} h | status {p['status']}. Gaps: "
        + "; ".join(f"{g['skill']} L{g['current']}->L{g['target']}" for g in p["gap_analysis"])
        + ".",
        SM,
    )
    story.append(Spacer(1, 3))
    table(
        [
            [
                "#",
                "Module",
                "h",
                "Dates (start - end; evaluation)",
                "Needs passed",
                "Evaluation task (rubric)",
                "Pass",
                "Reviewer",
            ]
        ]
        + [
            [
                it["seq"],
                f"{it['module_id']} {it['title']}" + ("" if it["must_have"] else " (nice)"),
                it["hours"],
                f"{it['start_date']} - {it['end_date']}; eval {it['checkpoint_date']}",
                ", ".join(q for q in it["prerequisites"] if q in {x["module_id"] for x in p["items"]}) or "-",
                f"{it['evaluation']['task']} ({it['evaluation']['rubric']})",
                f"{it['evaluation']['pass_threshold_pct']}%",
                it["evaluation"]["reviewer"],
            ]
            for it in p["items"]
        ],
        [6, 33, 6, 27, 17, 45, 9, 27],
        fs=6.3,
    )
    P(f"Final checkpoint: {p['final_checkpoint']}", SM)
    story.append(Spacer(1, 6))
P(
    "Pass-first in practice (Case 1): M-DE-201 is evaluated on "
    + next(i["checkpoint_date"] for i in plans["EMP1001"]["items"] if i["module_id"] == "M-DE-201")
    + " and M-DE-202 starts on "
    + next(i["start_date"] for i in plans["EMP1001"]["items"] if i["module_id"] == "M-DE-202")
    + "; the learner works on the independent Informatica KT module in between.",
    SM,
)


def full_rubric(emp: str, module_id: str, title: str) -> None:
    item = next(it for it in plans[emp]["items"] if it["module_id"] == module_id)
    ev = item["evaluation"]
    P(title, H3)
    table(
        [["Criterion", "Weight", "Evidence"]]
        + [[c["criterion"], c["weight"], c["evidence"]] for c in ev["criteria"]]
        + [
            ["Task", "", ev["task"]],
            ["Rubric / type", "", f"{ev['rubric']} ({ev['task_type']})"],
            ["Scale / threshold", "", f"{ev['scale']}; pass at {ev['pass_threshold_pct']}% weighted"],
            ["Reviewer / QA", "", f"{ev['reviewer']}; {ev['second_reviewer']}; {ev['sign_off']}"],
        ],
        [45, 15, 110],
        fs=7.2,
    )


full_rubric("EMP1001", "M-DE-202", "Complete rubric - Case 1, M-DE-202 Production Airflow")
full_rubric("EMP1002", "M-LD-310", "Complete rubric - Case 2, M-LD-310 Running design reviews and writing RFCs")
full_rubric("EMP1003", "M-GA-430", "Complete rubric - Case 3, M-GA-430 RAG patterns end-to-end")
if any(it["module_id"] == "M-GA-460" for it in plans["EMP1003"]["items"]):
    full_rubric("EMP1003", "M-GA-460", "Complete rubric - Case 3, M-GA-460 PoC demo dry-run")

P("Event-driven schedule recalculation", H2)
P(
    "Flow: event bus -> schema validation per event type -> idempotency check (event_inbox) -> entity resolution (quarantined or unknown employees are "
    "dead-lettered) -> apply the capacity or deadline override to the per-day calendar -> <b>freeze progress at the event time</b> -> re-run the scheduler "
    "on the open part of the plan -> persist a new version with parent and lineage -> store the timeline diff -> refresh online capacity features -> "
    "write notifications to the outbox."
)
P(
    "<b>Completed work is frozen.</b> The recalculation clock is the time the event is received. Modules whose learning ended before it are frozen as "
    "COMPLETED (evaluation passed) or AWAITING_EVALUATION; a module already under way is IN_PROGRESS - it keeps its start date and history, and only its "
    "remaining hours (from the per-day allocation log) are re-timed. Only modules not yet started can move, and nice-to-haves that have started are never "
    "deferred. The diff for Case 1 shows it:"
)
d1 = diffs["DIFF-PLAN-EMP1001-v1-v2"]
table(
    [["Module", "Change", "Old start", "New start", "Old evaluation", "New evaluation", "Shift (days)"]]
    + [
        [
            r["module_id"],
            r["change"],
            r.get("old_start", "-"),
            r.get("new_start", "-"),
            r.get("old_checkpoint", "-"),
            r.get("new_checkpoint", "-"),
            r.get("checkpoint_shift_days", "-"),
        ]
        for r in d1["modules"]
    ],
    [22, 44, 20, 20, 22, 22, 20],
    fs=6.9,
)
P(
    f"EVT-9001 was received on {d1['event']['emitted_at'][:10]}; completion moves {d1['old_completion']} -> {d1['new_completion']} "
    f"(probation checkpoint {d1['new_deadline']}).",
    SM,
)
ev_rows = []
for _, d in sorted(diffs.items()):
    moved = [r for r in d["modules"] if r["change"] not in ("UNCHANGED",) and not r["change"].startswith("FROZEN")]
    frozen_n = sum(r["change"].startswith("FROZEN") for r in d["modules"])
    ev_rows.append(
        [
            d["event"]["event_id"],
            d["event"]["employee_id"],
            d["event"]["event_type"]
            + (
                f" ({d['event'].get('weekly_learning_hours')} h/wk)"
                if "weekly_learning_hours" in d["event"]
                else f" (demo -> {d['event'].get('new_demo_date')})"
            ),
            d["event"]["emitted_at"][:10],
            f"{d['old_completion']} -> {d['new_completion']}",
            d["new_deadline"],
            f"{frozen_n} frozen, {len(moved)} re-timed"
            + (f"; backlog {', '.join(d['backlog'])}" if d["backlog"] else ""),
            "yes" if d["deadline_risk_after"] else "no",
            f"{d['latency_ms']}",
        ]
    )
table(
    [
        ["Event", "Emp", "Type", "Received", "Completion", "Deadline", "Modules", "Risk", "ms"],
        *ev_rows,
        ["EVT-9003 dup", "EMP1003", "same event delivered twice", "-", "-", "-", "ignored (idempotent)", "-", "-"],
        ["EVT-9004", "EMP1004", "approved_leave", "-", "-", "-", "dead-letter: employee quarantined", "-", "-"],
        ["EVT-9005", "EMP1001", "release_crunch, no dates", "-", "-", "-", "dead-letter: schema invalid", "-", "-"],
    ],
    [17, 14, 29, 17, 30, 17, 30, 8, 8],
    fs=6.4,
)
d3 = diffs.get("DIFF-PLAN-EMP1003-v1-v2", {})
if d3.get("escalation"):
    esc = d3["escalation"]
    P(
        f"<b>Case 3: escalation and the human decision.</b> On {d3['event']['emitted_at'][:10]} the customer moved the demo to {d3['new_deadline']} (EVT-9003). "
        f"The policy deferred the not-yet-started nice-to-have M-GA-460 to the post-assignment backlog, but the must-haves still missed the new date at "
        f"{esc['current_weekly_hours']} h/week. The engine did not drop must-haves; it escalated with options: "
        + "; ".join(esc["options"])
        + f". The budget option comes from re-simulating the schedule, not from dividing hours by weeks. The manager accepted "
        f"{esc['recommended_weekly_hours']} h/week the same day (EVT-9006, capacity_increase with approved_by), which produced v3 completing on "
        f"{diffs['DIFF-PLAN-EMP1003-v2-v3']['new_completion']} - on the demo date."
    )
for f_, cap in [
    (
        "gantt_EMP1001_EVT-9001.png",
        "Figure 5 - Case 1, release crunch (6 -> 1.5 h/week) received 28 Dec: completed and in-progress modules frozen (hatched); open modules re-timed; completion still before the probation checkpoint.",
    ),
    (
        "gantt_EMP1002_EVT-9002.png",
        "Figure 6 - Case 2, client travel (4 -> 1 h/week) received 18 Jan: three modules frozen as completed, one in progress; later leadership modules shift; completion before the panel.",
    ),
    (
        "gantt_EMP1003_EVT-9003.png",
        "Figure 7 - Case 3, demo pulled forward: the nice-to-have dry-run moves to the backlog; remaining risk is escalated to the manager.",
    ),
    (
        "gantt_EMP1003_EVT-9006.png",
        "Figure 8 - Case 3 after the manager approves the simulated budget: the plan meets the new demo date (v3).",
    ),
]:
    fig(OUT_DIR / "figures" / f_, cap, width_mm=128)

# ============================================================================ 6 versioning / orchestration / drift
P("6. Versioning, observability and pipeline orchestration", H1)
fig(
    OUT_DIR / "figures/dag.png",
    "Figure 9 - Orchestrated DAG. A failed task marks its dependants SKIPPED_UPSTREAM_FAILED; non-critical tasks (RBAC views, drift) cannot fail the run.",
)
P(
    "The runner validates the graph before execution (unknown dependencies and cycles fail fast), retries each task with backoff, and "
    "isolates failures: dependants of a failed task are marked SKIPPED_UPSTREAM_FAILED, upstream outputs are kept, and a failure in a "
    "non-critical task downgrades the run to PARTIAL instead of FAILED. This behaviour is pinned by <font face='DVM'>tests/test_planner_and_dag.py</font>. "
    "The reported run is SUCCESS for all 12 tasks (<font face='DVM'>outputs/logs/</font>)."
)
ts = {rec["task"]: rec["duration_ms"] for rec in loglines if rec["event"] == "task_succeeded"}
table([["Task", "Status", "Duration (ms)"]] + [[k, "SUCCESS", v] for k, v in ts.items()], [70, 30, 30], fs=7.4)
P("Versioning and reproducibility", H2)
v = manifest["versions"]
table(
    [
        ["Artefact", "How it is versioned", "This run"],
        ["Raw sources", "SHA-256 of every file -> tree hash (DVC-style manifest)", manifest["dataset"]["raw_sources"]],
        ["Silver tables", "Tree hash of all Silver tables", manifest["dataset"]["silver_tables"]],
        ["Code", "Tree hash of src/**/*.py", v["code_hash"]],
        ["Feature definitions", "Registry version + transform-code hash + registry hash", v["feature_set_version"]],
        ["Scoring rules ('prompts')", "Semantic version + file hash", v["plan_rules"]],
        ["Taxonomy / RBAC", "Semantic version + file hash", f"{v['skills_taxonomy']} / {v['rbac_policy']}"],
        [
            "Catalogue / rubrics",
            "Content hash; rubric versions carried into each module's evaluation",
            f"{v['catalog']} / {v['rubrics']}",
        ],
        [
            "Plans",
            "OLTP plan_versions: version, parent, trigger, content hash, payload, lineage; rollback creates a new version",
            "v1 per case + v2/v3 from events",
        ],
    ],
    [32, 80, 58],
    fs=7.2,
)
P(
    "Rollback is non-destructive: <font face='DVM'>ldp rollback EMP1002 --to 1</font> writes a new version whose content equals v1, with parent = current version, "
    "so the history stays intact. Re-running the pipeline on the same manifest reproduces identical plans: hashes are deterministic and run_date is pinned in config."
)
P("Monitoring, drift and continual-learning triggers", H2)
table(
    [
        ["Signal", "Method", "Threshold", "This run", "Action"],
        [
            "Feature data drift",
            "PSI, baseline vs current cohort",
            f"warn {0.10}, retrain {0.25}",
            "; ".join(f"{k} {v_['psi']} ({v_['status']})" for k, v_ in drift["feature_psi"].items()),
            "Review ticket; retrain readiness model on a refreshed window at >= 0.25",
        ],
        [
            "Evolving JDs (concept drift)",
            "Jaccard change in skill set between JD versions",
            ">= 0.20",
            f"JD-DE2 v2->v3: {drift['jd_concept_drift']['JD-DE2 v2->v3 skill-set change']}",
            "Re-run gap analysis for all DE2 holders; review catalogue mapping",
        ],
        [
            "Changing promotion bar",
            "Diff of competency-matrix target levels across target-JD versions",
            "any change",
            "JD-EL v4 only (baseline)",
            "Re-baseline readiness labels; recalibrate model",
        ],
        [
            "Label-rate shift",
            "Promotion rate baseline vs current",
            "+/- 5 pp",
            f"{drift['label_rate']['baseline']} vs {drift['label_rate']['current']}",
            "Check calibration",
        ],
        [
            "New stacks / PoCs",
            "Brief skills without a catalogue module at the required level; unmapped unsaid items",
            "> 0",
            f"{drift['unmapped_unsaid_items']} unmapped (resolved by retrieval)",
            "L&amp;D partner adds module / alias",
        ],
        [
            "Recurring schedule slippage",
            "Events per plan; completion slip days",
            ">= 2 events per plan",
            "; ".join(
                f"{k}: {v_['events']} events, {v_['completion_slip_days']} d"
                for k, v_ in drift["schedule_slippage"].items()
            ),
            "Lower default weekly budget for the team",
        ],
    ],
    [28, 42, 20, 45, 35],
    fs=6.8,
)
P(
    "Operational observability in production: stage latency and failure rate per task, quarantine rate by source and gate, dead-letter queue depth, p95 schedule-update "
    "latency, notification delivery, RBAC access anomalies, and evaluation pass rate per module (a sudden fall signals a bad module or rubric)."
)

# ============================================================================ 7 trade-offs
P("Engineering practices", H2)
table(
    [
        ["Practice", "Implementation"],
        [
            "Packaging",
            "pyproject.toml (setuptools, src layout), installable <font face='DVM'>ldp</font> console script, optional extras for dev and report tooling",
        ],
        [
            "Tests",
            "51 pytest tests: unit (PII policy, parsers, pass-first scheduling, freezing, simulated escalation, ordering, DAG semantics, feature guards, point-in-time and PoC fitment) and end-to-end assertions (labelled gate outcomes, Bronze minimisation, erasure, frozen diffs)",
        ],
        [
            "Static checks",
            "ruff (pyflakes, pycodestyle, isort, bugbear, pyupgrade, simplify) and mypy; both clean; enforced in GitHub Actions on Python 3.10 and 3.12",
        ],
        [
            "Error model",
            "Typed domain exceptions (<font face='DVM'>ldp.errors</font>) map one-to-one to operational responses: retry, quarantine, dead-letter, fail the run",
        ],
        [
            "Abstractions",
            "SilverRepository protocol for storage-agnostic feature contexts; CapacityCursor for scheduling; frozen PiiRule dataclasses for the privacy policy",
        ],
        [
            "Purity",
            "Transforms, schedule, timeline diff and event application are pure functions; side effects live at the edges (stores, logs, outbox)",
        ],
        [
            "Observability",
            "Structured JSONL audit trail per run plus a human-readable console stream via the logging module",
        ],
        [
            "Design records",
            "docs/adr/0001-0004: deterministic extraction, parity by construction, human ownership of decisions, fairness controls",
        ],
    ],
    [30, 140],
    fs=7.3,
)
P("7. Trade-offs, limitations and path to production", H1)
table(
    [
        ["Decision", "Chosen", "Alternative", "Why / trade-off"],
        [
            "Skill extraction",
            "Deterministic taxonomy aliases with evidence spans",
            "LLM extraction",
            "Fully auditable and reproducible, but misses paraphrases. Production: LLM extractor behind the same interface, with output validated against the taxonomy and spans kept.",
        ],
        [
            "Semantic retrieval",
            "TF-IDF",
            "Dense embeddings",
            "Zero-cost and deterministic; weaker on synonyms. A drop-in swap for embeddings in pgvector / Azure AI Search.",
        ],
        [
            "Plan generation",
            "Rules + retrieval + graph sort",
            "LLM-generated plans",
            "Explainable, versioned and safe for HR decisions; less fluent rationale text. An LLM can write narrative over the fixed plan.",
        ],
        [
            "Readiness model",
            "Logistic regression, advisory only",
            "GBM / deep model",
            "Interpretable contributions for the committee; small AUC cost is acceptable.",
        ],
        [
            "Fairness mitigation",
            "Proxy blocking + reweighing",
            "Group thresholds",
            "No group-specific decision rules; residual label bias is monitored.",
        ],
        [
            "Infrastructure",
            "Embedded engines (DuckDB, SQLite, files)",
            "Cloud services",
            "Runs anywhere for evaluation; same layer boundaries and interfaces as production.",
        ],
        [
            "Schedule changes",
            "Re-time without restructuring (except the PoC compression policy)",
            "Full re-plan",
            "Stable plans that people trust; structure changes need human approval.",
        ],
    ],
    [26, 38, 26, 80],
    fs=7.2,
)
P("Limitations", H2)
bullets(
    [
        "Synthetic data: four hand-built cases and a generated cohort, so absolute metric values are illustrative and the method is what matters.",
        "Skill lift is demonstrated only on simulated rubric scores; real values need real post-training assessments (post_training_score is already modelled and leakage-blocked).",
        "Single learner thread: modules run sequentially; parallel tracks per learner would need a resource-constrained scheduler.",
        "Event ordering is per employee; production needs partitioned topics (by pseudonymous ID) and an outbox relay.",
    ]
)
P("Path to production", H2)
bullets(
    [
        "Swap the embedded engines for Delta/Iceberg, Snowflake, pgvector and PostgreSQL + Redis behind the same interfaces; Feast for the registry.",
        "Airflow for batch DAGs and Kafka consumers for events; Great Expectations suites generated from the gate catalogue; Presidio for PII.",
        "Manager approval UI on the OLTP store; LMS integration for rubric sign-off; SSO-backed RBAC with attribute-based rules.",
        "Quarterly fairness review, DPIA under DPDP, and a model card for the readiness model.",
    ]
)
P("Appendix A - how to run and what is in the bundle", H2)
code("""pip install -e ".[dev,report]"           # installs the `ldp` command
make test lint typecheck                  # 51 tests, ruff, mypy (also run in CI)
ldp run                                   # full DAG on a fresh lakehouse (-q for warnings only)
ldp gates | ldp plan EMP1002 | ldp history EMP1003 | ldp features EMP1003 | ldp view-as sme_assessor
ldp event EMP1001 approved_leave 2027-01-18 2027-01-22 --hours 0   # live schedule change
ldp rollback EMP1002 --to 1
ldp erase EMP1002 --sandbox               # DPDP erasure worked example (or --dry-run, or in place)
make report                               # figures + this report, regenerated from run outputs""")
table(
    [
        ["Folder", "Pipeline stage / content"],
        ["src/ldp/stage1_ingestion", "Connectors, retry/backoff, ledger, Bronze envelopes, dead-letter"],
        ["src/ldp/stage2_quality", "Gates G01-G11 + C01-C03, PII scrubbing, quarantine + fallback, RBAC views"],
        ["src/ldp/stage3_storage", "Silver parsing/reconciliation, DuckDB OLAP, vector store, SQLite OLTP"],
        [
            "src/ldp/stage4_features",
            "Transforms, feature store (offline/online, skew check, guards), readiness backtest",
        ],
        [
            "src/ldp/stage5_engine",
            "Planner + rubric mapping, scheduler + compression, event listener, versioning/rollback",
        ],
        ["src/ldp/stage6_orchestration", "DAG runner, versioning manifests, drift monitoring"],
        ["src/ldp/cli.py, errors.py", "argparse CLI (<font face='DVM'>ldp</font>), typed domain exceptions"],
        ["tests/", "unit + end-to-end pytest suite"],
        ["docs/adr/", "architecture decision records"],
        ["config/", "pipeline, feature registry, plan rules, skills taxonomy, RBAC policy (all versioned)"],
        ["data/sources/", "Synthetic raw inputs for the 4 cases, catalogue, schedules, ad hoc docs, events, cohort"],
        [
            "outputs/",
            "plans (v1/v2/v3 JSON + Markdown), diffs, figures, quality, features, governance, monitoring, metrics, versions, logs",
        ],
        [
            "lakehouse/",
            "Bronze, Silver, quarantine, dead-letter, warehouse_olap.duckdb, vector_store, operational_oltp.sqlite",
        ],
    ],
    [45, 125],
    fs=7.4,
)

P("Appendix B - revision log (changes after review)", H2)
table(
    [
        ["Feedback", "Change", "Where"],
        ["Cover: names, IDs, date, video link", "Group 91 team table, submission date, video-link field", "Cover"],
        [
            "Logs truncated",
            "One complete JSONL record each for retry, dead-letter, quarantine, plan creation, recalculation",
            "Section 2",
        ],
        [
            "Bronze vs 'never stored' contradiction",
            "PII minimised inside the connector before Bronze; Bronze holds no IDs or health data; tested",
            "Sections 2-3; ingest.py",
        ],
        [
            "Quarantine recall on one record",
            "Labelled set of 10 records (7 malformed, one defect each): 7/7 caught, 7/7 right reason, 0/3 false",
            "Section 3",
        ],
        [
            "Erasure example",
            "ldp erase by pseudonymous ID across Bronze, ledger, Silver, OLAP, OLTP, outputs; verification scan",
            "Section 3",
        ],
        [
            "Case 3 module order",
            "M-GA-450 FastAPI now requires M-GA-430 RAG; demo dry-run also requires RAG; plans, dates, charts regenerated",
            "Section 5",
        ],
        ["Case 2 rubrics", "M-LD-330 -> shadow rubric; M-LD-360 -> written-artifact rubric", "Section 5"],
        [
            "Start before evaluation",
            "Pass-first list scheduling enforced in code; per-assessment reviewer lead time",
            "Section 5",
        ],
        [
            "Frozen completed work",
            "Recalculation freezes completed / awaiting-evaluation / in-progress work; shown in the Case 1 diff",
            "Section 5",
        ],
        ["Full rubrics for Cases 2 and 3", "Complete rubric tables for M-LD-310, M-GA-430 and M-GA-460", "Section 5"],
        ["Skill lift had no result", "Worked example on clearly labelled SIMULATED rubric scores", "Section 1"],
        [
            "Latency 6.6 ms vs 745 ms",
            "Per-event SLA time vs batch task time incl. rendering, explained with a breakdown",
            "Section 1",
        ],
        ["Case 3 fitment", "Fitment measured against the PoC stack for work-stack shifts", "Section 4"],
        ["Presentation", "DAG redrawn; tables wrap; figure sizes reduced to remove blank areas", "Sections 2, 5, 6"],
    ],
    [42, 98, 30],
    fs=7,
)

doc = SimpleDocTemplate(
    str(ROOT / "Architecture_and_Pipeline_Report.pdf"),
    pagesize=A4,
    leftMargin=18 * mm,
    rightMargin=18 * mm,
    topMargin=16 * mm,
    bottomMargin=16 * mm,
    title="L&D Competency Pipeline - Architecture & Pipeline Report",
    author="[Student name]",
)
doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
print("report written")

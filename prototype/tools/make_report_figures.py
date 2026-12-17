"""Architecture / CONOPS / DAG / fairness figures for the report (matplotlib, validated default palette)."""

import itertools
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})
INK, INK2, BLUE, BLUE_L, ORANGE, AQUA, GREY = (
    "#191919",
    "#666666",
    "#257de0",
    "#cce3fd",
    "#f47230",
    "#00b894",
    "#efefef",
)
ORANGE_L, AQUA_L = "#fde3d5", "#ccf1e9"


def box(ax, x, y, w, h, text, fc=GREY, ec=INK2, fs=7.5, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.01,rounding_size=0.012", fc=fc, ec=ec, lw=0.8))
    ax.text(
        x + w / 2,
        y + h / 2,
        text,
        ha="center",
        va="center",
        fontsize=fs,
        color=INK,
        wrap=True,
        fontweight="bold" if bold else "normal",
    )


def arrow(ax, x1, y1, x2, y2, label=None, color=INK2):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=color, lw=0.9))
    if label:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.008, label, fontsize=6.5, color=INK2, ha="center")


def canvas(w=11, h=6.5):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    return fig, ax


# 1 ------------------------------------------------------------------ end-to-end architecture
fig, ax = canvas(11.5, 7)
ax.text(
    0.0,
    0.98,
    "End-to-end architecture: sources -> governed layers -> features -> plan engine -> event loop",
    fontsize=10,
    fontweight="bold",
    color=INK,
)
srcs = [
    "HRMS master, leave, shift",
    "ATS resumes + scorecards",
    "Week-1 check-in notes",
    "Appraisals, 360, projects",
    "PoC / assignment briefs",
    "JD repo + competency matrix",
    "LMS catalogue + rubrics",
    "Calendars / Jira releases",
    "Adhoc: KT, transcripts, notes",
]
for i, s in enumerate(srcs):
    box(ax, 0.01, 0.86 - i * 0.085, 0.14, 0.065, s, fc="#ffffff", fs=6.5)
box(
    ax,
    0.19,
    0.42,
    0.12,
    0.4,
    "STAGE 1\nIngestion\n\nconnectors\nretry + backoff\nidempotent ledger\ndead-letter\nPII minimised\nBEFORE landing",
    fc=BLUE_L,
    ec=BLUE,
    bold=False,
)
for i in range(9):
    arrow(ax, 0.15, 0.892 - i * 0.085, 0.19, 0.62)
box(
    ax,
    0.34,
    0.62,
    0.12,
    0.2,
    "RAW / BRONZE\nminimised JSON\nenvelopes (no IDs,\nno health data)",
    fc="#ffffff",
    ec=BLUE,
)
arrow(ax, 0.31, 0.72, 0.34, 0.72)
box(
    ax,
    0.34,
    0.30,
    0.12,
    0.26,
    "STAGE 2\nQuality gates\nG01-G11 + C01-C03\nPII re-scan (G10b)\nconsent check",
    fc=BLUE_L,
    ec=BLUE,
)
arrow(ax, 0.40, 0.62, 0.40, 0.56)
box(
    ax,
    0.34,
    0.06,
    0.12,
    0.17,
    "QUARANTINE\nreason codes, steward\nticket, provisional\nfallback (no metrics)",
    fc=ORANGE_L,
    ec=ORANGE,
)
arrow(ax, 0.40, 0.30, 0.40, 0.23, "HARD fail")
box(
    ax,
    0.50,
    0.30,
    0.13,
    0.26,
    "SILVER\nparsed + reconciled\nskill evidence,\nunsaid deltas, briefs,\nper-day capacity",
    fc="#ffffff",
    ec=BLUE,
)
arrow(ax, 0.46, 0.43, 0.50, 0.43, "PASS")
for j, (t, fc) in enumerate(
    [
        ("OLAP warehouse\n(DuckDB)", "#ffffff"),
        ("Vector / doc store\n(TF-IDF index)", "#ffffff"),
        ("OLTP operational\n(SQLite)", "#ffffff"),
    ]
):
    box(ax, 0.67, 0.66 - j * 0.16, 0.12, 0.12, t, fc=fc, ec=BLUE)
    arrow(ax, 0.63, 0.43, 0.67, 0.72 - j * 0.16)
box(
    ax,
    0.83,
    0.70,
    0.16,
    0.2,
    "STAGE 4\nUnified feature store\nregistry + one transform lib\noffline (PIT) = online\nleakage / fairness guards",
    fc=BLUE_L,
    ec=BLUE,
)
box(
    ax,
    0.83,
    0.42,
    0.16,
    0.22,
    "STAGE 5\nPlan + evaluation engine\ngaps -> rules -> retrieval\n-> prereq order -> rubric\n-> capacity scheduler",
    fc=BLUE_L,
    ec=BLUE,
)
box(
    ax,
    0.83,
    0.14,
    0.16,
    0.22,
    "STAGE 5c\nSchedule event listener\nvalidate, dedupe,\nre-time, diff, version,\nnotify (SLA 2 s)",
    fc=BLUE_L,
    ec=BLUE,
)
arrow(ax, 0.79, 0.72, 0.83, 0.80)
arrow(ax, 0.91, 0.70, 0.91, 0.64)
arrow(ax, 0.79, 0.56, 0.83, 0.52)
arrow(ax, 0.91, 0.42, 0.91, 0.36)
arrow(ax, 0.83, 0.25, 0.79, 0.40, "plan versions")
box(
    ax,
    0.50,
    0.06,
    0.29,
    0.17,
    "HUMAN-IN-THE-LOOP\nmanager approves drafts & escalations\nSME / mentor score rubrics and sign off\npromotion committee decides (AI = evidence)\nsteward fixes quarantined records",
    fc=AQUA_L,
    ec=AQUA,
    fs=6.6,
)
ax.text(
    0.0,
    0.945,
    "STAGE 6 orchestrator (DAG) wraps every stage: stage logs, retries, versioned run manifests, drift monitors",
    fontsize=7.5,
    color=INK2,
)
ax.text(
    0.83,
    0.03,
    "Run modes: batch (pre-joining, promotion sweep)\n| on-demand (Week-1, nomination, PoC tag)\n| event-driven (schedule change)",
    fontsize=6.5,
    color=INK2,
)
fig.savefig(OUT / "arch_end_to_end.png", dpi=170, bbox_inches="tight")
plt.close(fig)

# 2 ------------------------------------------------------------------ storage layers
fig, ax = canvas(11, 5.2)
ax.text(
    0.0, 0.97, "Multi-layer storage layout (prototype engine -> production equivalent)", fontsize=10, fontweight="bold"
)
layers = [
    (
        "Raw / Bronze",
        "lakehouse/bronze/<category>/*.json",
        "Envelope (minimised at landing): bronze_id, source,\ncontent_hash, subjects, value-free redaction log,\nmasked payload - no Aadhaar/PAN/DOB/health",
        "S3 / ADLS + Delta/Iceberg",
    ),
    (
        "Cleansed / Silver",
        "lakehouse/silver/tables/*.json",
        "dim_employee, skill_evidence, improvements,\ncurrent_levels, jd_requirements, unsaid_items,\nadhoc_links, appraisal_cycles, schedule_days",
        "Delta Silver tables",
    ),
    (
        "Analytical OLAP",
        "warehouse_olap.duckdb",
        "silver_* tables, offline_features (point-in-time),\ncohort_history / cohort_current for backtest\n+ drift baselines",
        "Snowflake / BigQuery / Synapse",
    ),
    (
        "Vector / Document",
        "vector_store/ (npz + metadata)",
        "59 chunks: JDs, modules, rubrics, PoC brief,\nKT docs & transcripts; each chunk keeps\nprov_bronze_id + version + status",
        "pgvector / Azure AI Search",
    ),
    (
        "Operational OLTP",
        "operational_oltp.sqlite",
        "plans, plan_versions, plan_items, timeline_diffs,\nonline_features, event_inbox (idempotency),\nnotification_outbox, access_audit",
        "PostgreSQL + Redis (online FS)",
    ),
    (
        "Quarantine / DLQ",
        "quarantine/, dead_letter/",
        "masked record + reason codes + steward ticket;\nunparseable uploads; invalid / orphan events",
        "S3 quarantine + Kafka DLQ",
    ),
    (
        "Restricted vault",
        "restricted_pii_vault/",
        "token -> original for email/phone/address only;\nAadhaar/PAN/DOB/health dropped before Bronze",
        "KMS-encrypted vault, DPO-only",
    ),
]
cols = [0.0, 0.17, 0.42, 0.78]
for k, h in enumerate(["Layer", "Prototype location", "Contents", "Production equivalent"]):
    ax.text(cols[k], 0.89, h, fontsize=8, fontweight="bold", color=INK)
for i, (a, b, c, d) in enumerate(layers):
    y = 0.80 - i * 0.115
    fc = ORANGE_L if "Quarantine" in a else (AQUA_L if "vault" in a else (BLUE_L if i % 2 == 0 else "#ffffff"))
    ax.add_patch(FancyBboxPatch((0, y - 0.045), 1, 0.1, boxstyle="round,pad=0.002", fc=fc, ec="none"))
    ax.text(cols[0] + 0.005, y, a, fontsize=7.5, fontweight="bold", va="center")
    ax.text(cols[1], y, b, fontsize=7, va="center", family="DejaVu Sans Mono")
    ax.text(cols[2], y, c, fontsize=6.8, va="center")
    ax.text(cols[3], y, d, fontsize=7, va="center")
fig.savefig(OUT / "storage_layers.png", dpi=170, bbox_inches="tight")
plt.close(fig)

# 3 ------------------------------------------------------------------ CONOPS human-AI flow
fig, ax = canvas(11.5, 5.6)
ax.text(
    0.0,
    0.97,
    "CONOPS: personas and the human-AI interaction posture (AI recommends & drafts, humans approve)",
    fontsize=10,
    fontweight="bold",
)
lanes = [
    "Employee",
    "Manager (hiring /\nreporting / PoC)",
    "L&D partner",
    "SME / mentor\nassessor",
    "System (AI + pipeline)",
]
for i, lane in enumerate(lanes):
    y = 0.80 - i * 0.17
    ax.add_patch(
        FancyBboxPatch(
            (0, y - 0.07),
            1,
            0.15,
            boxstyle="square,pad=0",
            fc=BLUE_L if i == 4 else ("#ffffff" if i % 2 else GREY),
            ec="none",
        )
    )
    ax.text(0.005, y, lane, fontsize=7.5, fontweight="bold", va="center")
steps = [
    (4, 0.14, "Ingest + gate\nrecord"),
    (1, 0.14, "Week-1 notes /\nnomination /\nPoC tag"),
    (4, 0.28, "Draft plan +\nrubrics + timeline"),
    (1, 0.42, "APPROVE / edit\ndraft"),
    (2, 0.42, "Curate catalogue,\nunmapped items"),
    (0, 0.56, "Learns; submits\nevidence"),
    (3, 0.56, "Scores rubric,\nsigns off"),
    (4, 0.70, "Schedule event ->\nre-time + diff"),
    (1, 0.70, "ACK risk /\nchoose option"),
    (0, 0.84, "Sees updated\ntimeline"),
    (4, 0.84, "Evidence pack\n(no verdict)"),
    (1, 0.95, "Probation /\npromotion\ndecision (human)"),
]
for lane, x, t in steps:
    y = 0.80 - lane * 0.17
    x = 0.2 + x * 0.74
    box(
        ax,
        x - 0.042,
        y - 0.05,
        0.084,
        0.1,
        t,
        fc=AQUA_L if lane in (1, 3) else "#ffffff",
        ec=AQUA if lane in (1, 3) else BLUE,
        fs=6.4,
    )
ax.text(
    0.0,
    -0.01,
    "Must-not-do: auto-approve promotions | fail probation | rate performance | expose interview / committee notes outside RBAC | "
    "use leave, shift, health or demographic data as readiness signals",
    fontsize=6.6,
    color=ORANGE,
    fontweight="bold",
)
fig.savefig(OUT / "conops_flow.png", dpi=170, bbox_inches="tight")
plt.close(fig)

# 4 ------------------------------------------------------------------ DAG (two rows, nothing clipped)
fig, ax = canvas(11.5, 4.2)
ax.text(
    0.0,
    0.95,
    "Orchestrated DAG: validated graph, retries with backoff, failure isolation, run manifest",
    fontsize=9.5,
    fontweight="bold",
)
row1 = ["ingestion", "quality_gates", "silver_layer", "multi_layer\n_stores", "feature_store", "readiness\n_backtest"]
row2 = [
    "plan_and_evaluation\n_generation",
    "schedule_event\n_listener",
    "drift_monitoring\n(non-critical)",
    "metrics_and\n_versioning",
    "erasure_worked\n_example (non-crit.)",
]
w, h = 0.13, 0.2
x1 = [0.01 + i * 0.165 for i in range(len(row1))]
for name, x in zip(row1, x1, strict=True):
    box(ax, x, 0.68, w, h, name, fc=BLUE_L, ec=BLUE, fs=7)
for a, b in itertools.pairwise(x1):
    arrow(ax, a + w, 0.78, b, 0.78)
x2 = [0.01 + i * 0.2 for i in range(len(row2))]
for name, x in zip(row2, x2, strict=True):
    critical = "non-crit" not in name
    box(ax, x, 0.36, w + 0.03, h, name, fc=BLUE_L if critical else "#ffffff", ec=BLUE, fs=7)
for a, b in itertools.pairwise(x2):
    arrow(ax, a + w + 0.03, 0.46, b, 0.46)
arrow(ax, x1[-1] + w / 2, 0.68, x2[0] + w / 2, 0.56)
box(ax, x2[1] + 0.03, 0.06, w, 0.15, "rbac_views\n(non-critical)", fc="#ffffff", ec=BLUE, fs=7)
arrow(ax, x2[0] + w / 2, 0.36, x2[1] + 0.03, 0.13)
arrow(ax, x2[1] + 0.03 + w, 0.13, x2[3] + 0.05, 0.36)
fig.savefig(OUT / "dag.png", dpi=170, bbox_inches="tight")
plt.close(fig)

# 5 ------------------------------------------------------------------ fairness + leakage
bt = json.loads((ROOT / "outputs" / "features" / "readiness_backtest.json").read_text())
fig, axes = plt.subplots(1, 2, figsize=(10, 3.4), gridspec_kw={"width_ratios": [2, 1.1]})
ax = axes[0]
groups = ["Approved leave vs none", "Rotational shift vs day"]
naive = [bt["naive"]["parity_leave"], bt["naive"]["parity_shift"]]
fair = [bt["fair"]["parity_leave"], bt["fair"]["parity_shift"]]
y = range(len(groups))
ax.barh([i + 0.18 for i in y], naive, height=0.34, color=ORANGE, label="Naive (proxy features)")
ax.barh([i - 0.18 for i in y], fair, height=0.34, color=BLUE, label="Fair (registry features + reweighing)")
for i in y:
    ax.text(naive[i] + 0.01, i + 0.18, f"{naive[i]:.2f}", va="center", fontsize=8, color=INK)
    ax.text(fair[i] + 0.01, i - 0.18, f"{fair[i]:.2f}", va="center", fontsize=8, color=INK)
ax.axvline(0.8, color=INK2, ls="--", lw=0.9)
ax.text(0.805, -0.42, "4/5ths rule (0.8)", fontsize=7, color=INK2)
ax.set_yticks(list(y))
ax.set_yticklabels(groups)
ax.set_xlim(0, 1.15)
ax.invert_yaxis()
ax.set_title("Selection-rate parity (top-30% flagged ready), test window", fontsize=9, loc="left")
ax.legend(fontsize=7, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2)
ax.spines[["top", "right"]].set_visible(False)
ax.grid(axis="x", alpha=0.25)
ax = axes[1]
vals = [
    ("Fair", bt["fair"]["auc"], BLUE),
    ("Naive", bt["naive"]["auc"], ORANGE),
    ("Leaky\n(blocked)", bt["leaky"]["auc_if_allowed"], "#84b9f3"),
]
ax.bar([v[0] for v in vals], [v[1] for v in vals], color=[v[2] for v in vals], width=0.55)
for i, v in enumerate(vals):
    ax.text(i, v[1] + 0.01, f"{v[1]:.3f}", ha="center", fontsize=8)
ax.set_ylim(0.5, 1.05)
ax.set_title("Backtest AUC", fontsize=9, loc="left")
ax.spines[["top", "right"]].set_visible(False)
ax.text(2, 0.55, "post_training_score\nleaks the outcome", ha="center", fontsize=6.5, color=INK2)
fig.tight_layout()
fig.savefig(OUT / "fairness_leakage.png", dpi=170)
plt.close(fig)
print("figures written to", OUT)

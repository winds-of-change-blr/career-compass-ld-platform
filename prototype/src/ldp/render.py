"""Human-readable plan rendering (Markdown) and before/after Gantt charts."""

from __future__ import annotations

import datetime as dt

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt


def render_plan_md(p: dict, label: str, diff: dict | None = None) -> str:
    L = [
        f"# {label}",
        "",
        f"**Employee:** {p['display_name']} (`{p['pid']}`) | **Track:** {p['track']} | **Role:** {p['role']}"
        + (f" -> {p['target_role']}" if p.get("target_role") else "")
        + (f" | **Assignment:** {p['assignment_id']}" if p.get("assignment_id") else ""),
        f"**Plan:** {p.get('plan_id', '')} v{p.get('version', 1)} | **Status:** {p['status']} | **Rules:** {p['rules_version']}",
        f"**Deadline:** {p['deadline']} | **Projected completion:** {p['projected_completion']} | **Deadline risk:** {p['deadline_risk']} | "
        f"**Total hours:** {p['total_hours']}",
        "",
    ]
    if p.get("advisory_readiness"):
        a = p["advisory_readiness"]
        L += [f"> Advisory readiness (promotion committee only): {a['readiness_probability']} - {a['decision']}", ""]
    L += ["## Gap analysis", "", "| Skill | Current | Target | Priority | Evidence / source |", "|---|---|---|---|---|"]
    for g in p["gap_analysis"]:
        L.append(
            f"| {g['skill']} | {g['current']} | {g['target']} | {g['priority']} | "
            + "; ".join(sorted({s["source"] for s in g["sources"]}))
            + " |"
        )
    L += [
        "",
        "## Ordered plan with evaluation criteria",
        "",
        "| # | Module | Hrs | Start | End | Checkpoint | Prereqs | Evaluation task | Pass | Reviewer |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for it in p["items"]:
        e = it["evaluation"]
        L.append(
            f"| {it['seq']} | {it['module_id']} {it['title']}{'' if it['must_have'] else ' (nice)'} | {it['hours']} | {it['start_date']} | {it['end_date']} | "
            f"{it['checkpoint_date']} | {', '.join(it['prerequisites']) or '-'} | {e['task']} ({e['rubric']}) | {e['pass_threshold_pct']}% | {e['reviewer']} |"
        )
    if p.get("backlog"):
        L += ["", "## Post-assignment backlog", ""] + [
            f"- {b['module_id']} {b['title']} - {b['status']}" for b in p["backlog"]
        ]
    if p.get("escalation"):
        e = p["escalation"]
        L += [
            "",
            "## Escalation (human decision required)",
            "",
            f"Must-have hours outstanding {e['must_have_hours']} at {e['current_weekly_hours']} h/week; "
            f"simulated minimum budget to meet the deadline: {e['recommended_weekly_hours']} h/week.",
            "",
        ] + [f"- Option: {o}" for o in e["options"]]
    realigned = [it["module_id"] for it in p["items"] if it.get("study_slot", "").startswith("pre-shift")]
    if realigned:
        L += [
            "",
            f"**Shift realignment (fairness policy - budget unchanged, slot moved):** {', '.join(realigned)} end in night-shift weeks; "
            "study slot moved to pre-shift 16:00-18:00.",
        ]
    L += ["", f"**Final checkpoint:** {p['final_checkpoint']}", ""]
    notes = [(it["module_id"], n) for it in p["items"] for n in it["on_the_job_notes"]]
    if notes:
        L += (
            ["## Week-1 unsaid expectations attached as on-the-job notes", ""]
            + [f"- {m}: {n}" for m, n in notes]
            + [""]
        )
    if diff:
        L += [
            "## Timeline diff vs previous version",
            "",
            "| Module | Change | Old checkpoint | New checkpoint | Shift (days) |",
            "|---|---|---|---|---|",
        ]
        for r in diff["modules"]:
            L.append(
                f"| {r['module_id']} | {r['change']} | {r.get('old_checkpoint', '-')} | {r.get('new_checkpoint', '-')} | {r.get('checkpoint_shift_days', '-')} |"
            )
        L += [
            "",
            f"Completion {diff['old_completion']} -> {diff['new_completion']}; deadline {diff['old_deadline']} -> {diff['new_deadline']}; "
            f"prerequisites preserved: {diff['prerequisites_preserved']}",
        ]
    return "\n".join(L) + "\n"


def gantt_before_after(old, new, label, event_id, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(
        2, 1, figsize=(11, 0.27 * max(len(old["items"]), len(new["items"]), 4) * 2 + 1.4), sharex=True
    )

    def D(iso: str) -> float:
        return mdates.date2num(dt.date.fromisoformat(iso))

    for ax, p, title, col in [
        (axes[0], old, f"Before (v{old.get('version', 1)})", "#257de0"),
        (axes[1], new, f"After {event_id} (v{new.get('version', '')})", "#f47230"),
    ]:
        names = [it["module_id"] for it in p["items"]]
        for k, it in enumerate(p["items"]):
            frozen = it.get("frozen", False)
            ax.barh(
                k,
                D(it["end_date"]) - D(it["start_date"]) + 1,
                left=D(it["start_date"]),
                color="#d9d9d9" if frozen else (col if it["must_have"] else "#84b9f3"),
                edgecolor="#666666" if frozen else "none",
                hatch="////" if frozen else None,
                height=0.6,
            )
            ax.plot(D(it["checkpoint_date"]) + 0.5, k, marker="D", color="#191919", ms=4)
            if frozen:
                names[k] += f"  [{it['status'].lower().replace('_', ' ')}]"
        if p.get("recalculated_as_of"):
            ax.axvline(D(p["recalculated_as_of"]), color="#191919", lw=1)
            ax.text(
                D(p["recalculated_as_of"]),
                len(p["items"]) - 0.55,
                " event received (history frozen to the left)",
                fontsize=7,
            )
        for b in p.get("backlog", []):
            names.append(b["module_id"] + " (backlog)")
        ax.set_yticks(range(len(names)))
        ax.set_yticklabels(names, fontsize=7.5)
        ax.invert_yaxis()
        if p.get("deadline"):
            ax.axvline(D(p["deadline"]), color="#666666", ls="--", lw=1)
            ax.text(D(p["deadline"]), -0.8, " deadline", color="#666666", fontsize=7)
        ax.set_title(f"{title}  - completion {p['projected_completion']}", fontsize=9, loc="left")
        ax.grid(axis="x", alpha=0.3)
    axes[1].xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ev = new.get("lineage", {}).get("trigger_event", "")
    fig.suptitle(f"{label}: timeline before/after schedule disruption ({ev})", fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)

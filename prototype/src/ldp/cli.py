"""Command-line interface.

ldp run                                         full DAG on a fresh lakehouse
ldp gates                                       quality-gate matrix + quarantine tickets
ldp plan EMP1002 [--version N]                  plan with evaluation criteria
ldp history EMP1003                             plan version lineage
ldp event EMP1001 approved_leave 2027-01-18 2027-01-22 --hours 0
ldp rollback EMP1002 --to 1                     non-destructive rollback
ldp view-as sme_assessor                        RBAC field-level view of the promotion bundle
ldp features EMP1003                            online feature vector
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import uuid
from collections.abc import Sequence

from .common import OUT, SILVER, AuditLog, configure_console, now_iso, read_json, write_json

CASE_LABELS = {
    "EMP1001": "Case 1 - New-hire onboarding",
    "EMP1002": "Case 2 - Internal promotion",
    "EMP1003": "Case 3 - Work-stack / PoC shift",
    "EMP1004": "Case 4 - Malformed record",
}


def _plan_id(employee_id: str) -> str:
    return f"PLAN-{employee_id}"


# ------------------------------------------------------------------------------------------ commands
def cmd_run(args: argparse.Namespace) -> int:
    from .pipeline import run

    _, result = run(fresh=not args.keep_state)
    print(f"\nDAG {result.status}: " + ", ".join(f"{k}={v}" for k, v in result.tasks.items()))
    return 0 if result.status in ("SUCCESS", "PARTIAL") else 1


def cmd_gates(_: argparse.Namespace) -> int:
    report = read_json(OUT / "quality" / "quality_report.json")
    matrix, status = report["gate_matrix"], report["status"]
    gates = sorted({g for row in matrix.values() for g in row})
    print(f"{'gate':<36}" + "".join(f"{e:>13}" for e in matrix))
    for gate in gates:
        print(f"{gate:<36}" + "".join(f"{matrix[e].get(gate, '-'):>13}" for e in matrix))
    print(f"{'RESULT':<36}" + "".join(f"{status[e]:>13}"[-13:] for e in status))
    for ticket in report["tickets"]:
        print(
            f"\nQuarantine ticket {ticket['ticket_id']} -> {ticket['assigned_to']} (SLA {ticket['sla_hours']}h); "
            f"fallback: {ticket['fallback']['route']}"
        )
        for failed in ticket["failed_gates"]:
            print(f"   - {failed['gate']} [{failed['severity']}] {failed['detail']}")
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    from .stage5_engine.scheduler import load_version

    plan = load_version(_plan_id(args.employee), args.version)
    print(
        f"{CASE_LABELS[args.employee]} | {_plan_id(args.employee)} v{plan['version']} | {plan['status']} | "
        f"deadline {plan['deadline']} | completion {plan['projected_completion']} | risk {plan['deadline_risk']}"
    )
    for item in plan["items"]:
        ev = item["evaluation"]
        print(
            f" {item['seq']:>2}. {item['module_id']:<10} {item['title'][:44]:<44} {item['hours']:>3}h  "
            f"{item['start_date']} -> {item['end_date']}  eval {item['checkpoint_date']}  "
            f"pass>={ev['pass_threshold_pct']}%  reviewer: {ev['reviewer']}"
        )
    for item in plan.get("backlog", []):
        print(f"     backlog: {item['module_id']} {item['title']}")
    print(f" Final: {plan['final_checkpoint']}")
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    from .stage3_storage.stores import oltp

    con = oltp()
    try:
        rows = con.execute(
            "select version, parent_version, trigger, content_hash, created_at from plan_versions "
            "where plan_id = ? order by version",
            (_plan_id(args.employee),),
        ).fetchall()
    finally:
        con.close()
    for version, parent, trigger, digest, created in rows:
        print(f" v{version}  parent=v{parent}  trigger={trigger:<45} hash={digest}  {created}")
    return 0


def cmd_event(args: argparse.Namespace) -> int:
    from .render import gantt_before_after, render_plan_md
    from .stage5_engine.events import handle
    from .stage5_engine.scheduler import load_version

    AuditLog.start("live-" + uuid.uuid4().hex[:6])
    store_path = SILVER / "tables" / "schedule_days_current.json"
    capacity = read_json(store_path)
    event = {
        "event_id": "EVT-LIVE-" + uuid.uuid4().hex[:6].upper(),
        "employee_id": args.employee,
        "event_type": args.event_type,
        "start": args.start,
        "end": args.end,
        "weekly_learning_hours": args.hours,
        "emitted_at": now_iso(),
        "source": "cli",
    }
    print(f"Emitting {json.dumps(event)}\n")
    before = load_version(_plan_id(args.employee))
    result = handle(event, capacity)
    if result["status"] != "PROCESSED":
        print(json.dumps(result, indent=2))
        return 1
    write_json(store_path, capacity)

    diff = result["diff"]
    label = CASE_LABELS[args.employee]
    print(f"\n{label}: v{before['version']} -> v{result['version']} in {result['latency_ms']} ms (SLA 2000 ms)")
    print(f"{'module':<11}{'change':<18}{'old checkpoint':<16}{'new checkpoint':<16}shift")
    for row in diff["modules"]:
        print(
            f"{row['module_id']:<11}{row['change']:<18}{row.get('old_checkpoint', '-')!s:<16}"
            f"{row.get('new_checkpoint', '-')!s:<16}{row.get('checkpoint_shift_days', '-')}"
        )
    print(
        f"completion {diff['old_completion']} -> {diff['new_completion']} | deadline {diff['new_deadline']} | "
        f"risk {diff['deadline_risk_after']} | prerequisites preserved {diff['prerequisites_preserved']}"
    )

    (OUT / "plans" / f"{args.employee}_v{result['version']}.md").write_text(
        render_plan_md(result["plan"], f"{label} (after {event['event_id']})", diff=diff)
    )
    gantt_before_after(
        before,
        result["plan"],
        label,
        event["event_id"],
        OUT / "figures" / f"gantt_{args.employee}_{event['event_id']}.png",
    )
    return 0


def cmd_rollback(args: argparse.Namespace) -> int:
    from .stage5_engine.scheduler import rollback

    AuditLog.start("rollback-" + uuid.uuid4().hex[:6])
    version = rollback(_plan_id(args.employee), args.to)
    print(f"{_plan_id(args.employee)} rolled back to the content of v{args.to} as new v{version} (history preserved)")
    return cmd_history(args)


def cmd_view_as(args: argparse.Namespace) -> int:
    print(json.dumps(read_json(OUT / "governance" / "rbac_views_case2.json")[args.role], indent=2))
    return 0


def cmd_features(args: argparse.Namespace) -> int:
    from .stage4_features.store import get_online_features

    employees = read_json(SILVER / "tables" / "dim_employee.json")
    pid = next(e["pid"] for e in employees if e["employee_id"] == args.employee)
    print(json.dumps(get_online_features(pid), indent=2))
    return 0


def cmd_erase(args: argparse.Namespace) -> int:
    if args.sandbox:
        from .stage2_quality.erasure import erase_in_sandbox

        cert = erase_in_sandbox(args.employee)
    else:
        from .stage2_quality.erasure import erase

        AuditLog.start("erasure-" + uuid.uuid4().hex[:6])
        cert = erase(args.employee, dry_run=args.dry_run)
    print(json.dumps(cert, indent=2))
    return 0 if cert.get("verified", True) else 1


# ------------------------------------------------------------------------------------------ parser
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ldp", description="L&D competency pipeline")
    parser.add_argument("-q", "--quiet", action="store_true", help="only warnings and errors on the console")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("run", help="run the full pipeline DAG")
    p.add_argument("--keep-state", action="store_true", help="do not wipe the lakehouse before running")
    p.set_defaults(func=cmd_run)

    sub.add_parser("gates", help="show the quality-gate matrix").set_defaults(func=cmd_gates)

    employee = argparse.ArgumentParser(add_help=False)
    employee.add_argument("employee", choices=sorted(CASE_LABELS))

    p = sub.add_parser("plan", parents=[employee], help="show a plan version")
    p.add_argument("--version", type=int, default=None)
    p.set_defaults(func=cmd_plan)

    sub.add_parser("history", parents=[employee], help="plan version lineage").set_defaults(func=cmd_history)

    p = sub.add_parser("event", parents=[employee], help="emit a schedule-change event")
    p.add_argument(
        "event_type",
        choices=[
            "release_crunch",
            "client_travel",
            "approved_leave",
            "shift_change",
            "quarter_close",
            "audit",
            "capacity_increase",
        ],
    )
    p.add_argument("start", help="YYYY-MM-DD")
    p.add_argument("end", help="YYYY-MM-DD")
    p.add_argument("--hours", type=float, required=True, help="weekly learning hours during the window")
    p.set_defaults(func=cmd_event)

    p = sub.add_parser("rollback", parents=[employee], help="restore an earlier plan version")
    p.add_argument("--to", type=int, required=True)
    p.set_defaults(func=cmd_rollback)

    p = sub.add_parser("view-as", help="RBAC field-level view of the promotion bundle")
    p.add_argument(
        "role",
        choices=["employee", "reporting_manager", "ld_partner", "sme_assessor", "promotion_committee", "data_steward"],
    )
    p.set_defaults(func=cmd_view_as)

    sub.add_parser("features", parents=[employee], help="online feature vector").set_defaults(func=cmd_features)

    p = sub.add_parser("erase", parents=[employee], help="DPDP erasure of one data principal across all layers")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="list locations holding the subject; change nothing")
    mode.add_argument("--sandbox", action="store_true", help="run against a copy of the lakehouse and outputs")
    p.set_defaults(func=cmd_erase)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    configure_console(logging.WARNING if args.quiet else logging.INFO)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

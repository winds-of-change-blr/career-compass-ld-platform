# ADR 0003: Humans own every consequential decision

Status: accepted

## Decision
The system drafts plans, timelines and evidence; it never approves a promotion, fails probation or rates
performance. Concretely:
- new plans are `DRAFT_PENDING_MANAGER_APPROVAL`;
- a re-timed plan with deadline risk becomes `UPDATED_PENDING_MANAGER_ACK`;
- the PoC compression policy may defer nice-to-haves but never drops a must-have; residual risk is escalated with
  costed options, and the manager's choice re-enters the system as an event (`capacity_increase`, `approved_by`);
- the readiness model is advisory, visible to the promotion committee only (RBAC), with per-feature contributions.

## Consequences
Every decision point leaves an auditable trail: plan version, trigger, lineage, notification.

# KT: Nightly settlement batch handoff (Pune -> Bengaluru data-platform)
Owner: Pune data ops. Recorded 2026-12-02.
The nightly settlement batch must finish by 06:00 IST. On-call engineer watches the Airflow SLA dashboard.
When the upstream bank file lands late, restart the two Informatica PowerCenter recon workflows (wf_recon_card, wf_recon_upi)
in order. Escalate Sev2 to the finance ops lead if the reconciliation summary cannot be produced by 09:30 Monday.
Contact: on-call rota sheet; phone bridge +91 80 4000 1234.

"""Generate the realistic synthetic dataset for the L&D pipeline (deterministic, seed=42).

Company: "Nimbus Fintech Pvt Ltd" (fictional), Bengaluru.
Cases:
  EMP1001 Ananya Rao   - Case 1 New-hire onboarding (Data Engineer II)
  EMP1002 Rohan Mehta  - Case 2 Promotion (Senior Software Engineer -> Engineering Lead)
  EMP1003 Priya Nair   - Case 3 Work-stack shift (Java backend -> 6-week GenAI RAG PoC on Azure)
  EMP1004 Karthik S    - Case 4 Malformed record (missing JD version, exposed Aadhaar/PAN,
                         contradictory experience, conflicting interview feedback, no HRMS feed)
All names, IDs, numbers are fictional.
"""

import csv
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "sources"
random.seed(42)


def w(path, content):
    p = SRC / path
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, (dict, list)):
        p.write_text(json.dumps(content, indent=2, ensure_ascii=False))
    else:
        p.write_text(content.strip() + "\n")


# ------------------------------------------------------------------ HRMS master
employees = [
    {
        "employee_id": "EMP1001",
        "full_name": "Ananya Rao",
        "email": "ananya.rao@nimbusfin.example",
        "phone": "+91 98450 11223",
        "track": "onboarding",
        "current_role": "Data Engineer II",
        "target_role": None,
        "jd_id": "JD-DE2",
        "jd_version": 2,
        "team": "data-platform",
        "date_of_joining": "2026-11-30",
        "probation_checkpoint": "2027-02-26",
        "years_experience_declared": 3.5,
        "manager_id": "MGR-201",
        "manager_name": "Sandeep Kulkarni",
        "location": "Bengaluru",
        "shift_type": "general",
        "consent": {
            "purpose": "learning_and_development",
            "notice_version": "dpdp-notice-v2",
            "granted_at": "2026-11-30T10:05:00+05:30",
        },
    },
    {
        "employee_id": "EMP1002",
        "full_name": "Rohan Mehta",
        "email": "rohan.mehta@nimbusfin.example",
        "phone": "+91 99001 44556",
        "track": "promotion",
        "current_role": "Senior Software Engineer",
        "target_role": "Engineering Lead",
        "jd_id": "JD-SSE",
        "jd_version": 2,
        "target_jd_id": "JD-EL",
        "target_jd_version": 4,
        "team": "payments-core",
        "date_of_joining": "2019-07-15",
        "nomination_date": "2026-12-01",
        "promotion_panel_date": "2027-03-22",
        "years_experience_declared": 7,
        "manager_id": "MGR-305",
        "manager_name": "Sunita Rao",
        "location": "Bengaluru",
        "shift_type": "general",
        "consent": {
            "purpose": "learning_and_development",
            "notice_version": "dpdp-notice-v2",
            "granted_at": "2024-04-01T09:00:00+05:30",
        },
    },
    {
        "employee_id": "EMP1003",
        "full_name": "Priya Nair",
        "email": "priya.nair@nimbusfin.example",
        "phone": "+91 97400 77889",
        "track": "workstack_shift",
        "current_role": "Backend Engineer II",
        "target_role": None,
        "jd_id": "JD-BE2",
        "jd_version": 1,
        "assignment_id": "POC-117",
        "team": "claims-platform",
        "date_of_joining": "2021-02-01",
        "years_experience_declared": 5,
        "manager_id": "MGR-410",
        "manager_name": "Rahul Menon",
        "location": "Kochi",
        "shift_type": "rotational",
        "consent": {
            "purpose": "learning_and_development",
            "notice_version": "dpdp-notice-v2",
            "granted_at": "2024-04-01T09:00:00+05:30",
        },
    },
    {
        "employee_id": "EMP1004",
        "full_name": "Karthik S",
        "email": "karthik.s@nimbusfin.example",
        "phone": "+91 90080 12345",
        "track": "onboarding",
        "current_role": "Data Engineer II",
        "target_role": None,
        "jd_id": "JD-DE2",
        "jd_version": None,
        "team": "data-platform",
        "date_of_joining": "2026-12-07",
        "probation_checkpoint": "2027-03-05",
        "years_experience_declared": 2,
        "manager_id": "MGR-201",
        "manager_name": "Sandeep Kulkarni",
        "location": "Bengaluru",
        "shift_type": "general",
        "consent": {
            "purpose": "learning_and_development",
            "notice_version": "dpdp-notice-v2",
            "granted_at": "2026-12-07T11:00:00+05:30",
        },
    },
]
w("hrms/employee_master.json", employees)

# ------------------------------------------------------------------ JDs (versioned)
jds = [
    {
        "jd_id": "JD-DE2",
        "version": 2,
        "status": "superseded",
        "effective_from": "2025-04-01",
        "superseded_on": "2026-09-15",
        "title": "Data Engineer II",
        "summary": "Build and operate batch data pipelines on AWS and Spark; maintain Informatica jobs; write SQL for analytics.",
        "requirements": [
            {"skill": "python", "level": 3, "priority": "must"},
            {"skill": "sql", "level": 3, "priority": "must"},
            {"skill": "spark", "level": 2, "priority": "must"},
            {"skill": "airflow", "level": 2, "priority": "should"},
            {"skill": "informatica", "level": 2, "priority": "should"},
            {"skill": "data_quality", "level": 2, "priority": "should"},
            {"skill": "aws", "level": 2, "priority": "should"},
        ],
    },
    {
        "jd_id": "JD-DE2",
        "version": 3,
        "status": "active",
        "effective_from": "2026-09-15",
        "title": "Data Engineer II",
        "summary": "Own production Airflow pipelines on AWS with automated data quality gates, dbt models and Spark jobs; "
        "partner with finance stakeholders on reconciliation datasets.",
        "requirements": [
            {"skill": "python", "level": 3, "priority": "must"},
            {"skill": "sql", "level": 3, "priority": "must"},
            {"skill": "airflow", "level": 3, "priority": "must"},
            {"skill": "data_quality", "level": 3, "priority": "must"},
            {"skill": "spark", "level": 2, "priority": "must"},
            {"skill": "dbt", "level": 2, "priority": "should"},
            {"skill": "aws", "level": 2, "priority": "should"},
            {"skill": "git", "level": 2, "priority": "should"},
            {"skill": "data_modeling", "level": 2, "priority": "should"},
            {"skill": "stakeholder_communication", "level": 2, "priority": "should"},
        ],
    },
    {
        "jd_id": "JD-SSE",
        "version": 2,
        "status": "active",
        "effective_from": "2025-04-01",
        "title": "Senior Software Engineer",
        "summary": "Design and deliver payment services in Java/Spring; participate in on-call; mentor engineers.",
        "requirements": [
            {"skill": "java", "level": 4, "priority": "must"},
            {"skill": "sql", "level": 3, "priority": "must"},
            {"skill": "incident_management", "level": 3, "priority": "must"},
            {"skill": "design_reviews", "level": 2, "priority": "should"},
            {"skill": "coaching_mentoring", "level": 2, "priority": "should"},
            {"skill": "git", "level": 3, "priority": "should"},
        ],
    },
    {
        "jd_id": "JD-EL",
        "version": 4,
        "status": "active",
        "effective_from": "2026-07-01",
        "title": "Engineering Lead",
        "summary": "Lead a team of 6-8 engineers: set technical direction, run design reviews and RFCs, coach and delegate, "
        "hire, own roadmap and estimation, act as incident commander and manage cloud cost.",
        "requirements": [
            {"skill": "technical_leadership", "level": 3, "priority": "must"},
            {"skill": "design_reviews", "level": 3, "priority": "must"},
            {"skill": "coaching_mentoring", "level": 3, "priority": "must"},
            {"skill": "roadmap_estimation", "level": 3, "priority": "must"},
            {"skill": "stakeholder_communication", "level": 4, "priority": "must"},
            {"skill": "incident_management", "level": 4, "priority": "must"},
            {"skill": "hiring_interviewing", "level": 2, "priority": "should"},
            {"skill": "cost_optimization", "level": 2, "priority": "should"},
            {"skill": "java", "level": 3, "priority": "should"},
        ],
        "competency_matrix": {
            "technical_leadership": 3,
            "design_reviews": 3,
            "coaching_mentoring": 3,
            "roadmap_estimation": 3,
            "stakeholder_communication": 4,
            "incident_management": 4,
            "hiring_interviewing": 2,
            "cost_optimization": 2,
            "java": 3,
        },
    },
    {
        "jd_id": "JD-BE2",
        "version": 1,
        "status": "active",
        "effective_from": "2024-01-01",
        "title": "Backend Engineer II",
        "summary": "Build Java/Spring Boot microservices on Oracle and Kubernetes for the claims platform.",
        "requirements": [
            {"skill": "java", "level": 3, "priority": "must"},
            {"skill": "oracle", "level": 3, "priority": "must"},
            {"skill": "sql", "level": 3, "priority": "must"},
            {"skill": "kubernetes", "level": 2, "priority": "should"},
            {"skill": "git", "level": 2, "priority": "should"},
        ],
    },
]
for jd in jds:
    w(f"jds/{jd['jd_id']}_v{jd['version']}.json", jd)

# ------------------------------------------------------------------ Resumes (unstructured, contain PII)
w(
    "resumes/EMP1001_resume.txt",
    """
ANANYA RAO
Bengaluru | ananya.rao.personal@gmail.com | +91 98450 11223

SUMMARY
Data engineer with 3.5 years of experience building batch pipelines in Python and SQL on AWS.

EXPERIENCE
Data Engineer, Larkspur Analytics (Jan 2024 - Nov 2026)
- Built PySpark pipelines on Databricks processing 40M rows/day into S3 and Redshift.
- Designed a star schema for the merchant analytics mart; tuned Postgres queries (query tuning cut runtime 60%).
- Scheduled jobs with cron and shell scripts; wrote basic row-count checks.
- Worked with Git pull requests and code reviews.
Data Analyst, Larkspur Analytics (Jun 2023 - Dec 2023)
- SQL reporting for business users; pandas automation.

SKILLS
Python, pandas, SQL, PostgreSQL, Spark, Databricks, AWS S3, Glue, Redshift, Git, data modeling
""",
)
w(
    "resumes/EMP1002_resume.txt",
    """
ROHAN MEHTA - Senior Software Engineer, Nimbus Fintech (internal profile export)
7 years of experience in Java and Spring Boot payment systems.
- Led the UPI refunds service rewrite (Java, Spring, Postgres); on-call primary for payments-core; handled 14 Sev1 incidents.
- Informally mentoring two junior engineers; participated in interview panel for SDE-1 hiring.
- Contributed to two design reviews; authored one RFC on idempotency keys.
- Git, SQL, Kubernetes deployments.
""",
)
w(
    "resumes/EMP1003_resume.txt",
    """
PRIYA NAIR
Kochi | priya.n.dev@gmail.com | +91 97400 77889
Backend Engineer with 5 years of experience.
- Built Java / Spring Boot microservices for claims intake on Oracle (PL/SQL) and Kubernetes (AKS).
- Designed REST APIs consumed by 3 partner insurers; Git-based CI/CD.
- Basic Python scripting for log parsing.
Skills: Java, Spring Boot, Oracle, PL/SQL, SQL, Kubernetes, Git, REST APIs
""",
)
w(
    "resumes/EMP1004_resume.txt",
    """
KARTHIK S
DOB: 14/03/1994 | Aadhaar: 4521 8890 2231 | PAN: ABCPK1234F
Mobile: +91 90080 12345 | Address: 12, 4th Cross, Jakkur, Bengaluru 560064
Data Engineer with 9 years of experience in Spark, Airflow and SQL.
- Led a team migrating 300 Airflow DAGs; Spark performance tuning on EMR.
""",
)

# ------------------------------------------------------------------ Interview feedback (semi-structured)
w(
    "interview_feedback/EMP1001.json",
    {
        "employee_id": "EMP1001",
        "jd_ref": {"jd_id": "JD-DE2", "version": 2},
        "event_time": "2026-10-28T16:00:00+05:30",
        "panel": [
            {
                "panelist": "P-17",
                "round": "technical",
                "recommendation": "hire",
                "positives": [
                    {"skill": "sql", "rating": 5, "note": "Excellent SQL and query tuning"},
                    {"skill": "spark", "rating": 4, "note": "Good PySpark fundamentals"},
                ],
                "improvements": [
                    {
                        "skill": "airflow",
                        "severity": "medium",
                        "note": "Has only used cron; orchestration concepts shaky",
                    },
                    {
                        "skill": "data_quality",
                        "severity": "high",
                        "note": "No systematic data quality testing experience",
                    },
                ],
            },
            {
                "panelist": "P-22",
                "round": "hiring_manager",
                "recommendation": "hire",
                "positives": [
                    {"skill": "python", "rating": 4, "note": "Clean pandas code"},
                    {"skill": "sql", "rating": 4, "note": "Strong"},
                ],
                "improvements": [
                    {
                        "skill": "stakeholder_communication",
                        "severity": "low",
                        "note": "Should structure updates for non-technical finance users",
                    }
                ],
            },
        ],
    },
)
w(
    "interview_feedback/EMP1004.json",
    {
        "employee_id": "EMP1004",
        "jd_ref": {"jd_id": "JD-DE2", "version": None},
        "event_time": "2026-11-20T15:00:00+05:30",
        "panel": [
            {
                "panelist": "P-17",
                "round": "technical",
                "recommendation": "strong_hire",
                "positives": [{"skill": "spark", "rating": 5, "note": "Excellent Spark tuning"}],
                "improvements": [],
            },
            {
                "panelist": "P-31",
                "round": "technical",
                "recommendation": "no_hire",
                "positives": [{"skill": "spark", "rating": 1, "note": "Could not explain partitioning"}],
                "improvements": [{"skill": "spark", "severity": "high", "note": "Weak Spark fundamentals"}],
            },
        ],
    },
)

# ------------------------------------------------------------------ Week-1 unsaid expectation notes
w(
    "week1_notes/EMP1001_week1.md",
    """
---
employee_id: EMP1001
author_role: reporting_manager
author_id: MGR-201
captured_at: 2026-12-04T17:30:00+05:30
source: week1_checkin_form
---
- Ananya will take over the on-call handoff for the nightly settlement batch from the Pune team from week 3; this is not in the JD.
- Two legacy Informatica PowerCenter recon jobs still run every night and someone has to restart them when the upstream file lands late.
- Finance controllers expect a reconciliation summary in their inbox every Monday by 9:30 am and escalate to the CFO office if it is late.
- The Airflow DAG naming convention is undocumented; ask Vikram before creating new DAGs.
- Team expects PR reviews within 24 hours on GitHub.
- Expect to present pipeline health at the fortnightly ops review with the payments platform group.
- Manager note: she had a back surgery last year, may need an ergonomic chair.
""",
)

# ------------------------------------------------------------------ Case 2 appraisals / 360 / projects
w(
    "appraisals/EMP1002.json",
    {
        "employee_id": "EMP1002",
        "cycles": [
            {
                "cycle": "FY2024-25",
                "cycle_end": "2025-03-31",
                "finalised_at": "2025-05-10",
                "rating": 4,
                "active_months": 12,
                "competencies": {
                    "technical_leadership": 2,
                    "design_reviews": 2,
                    "coaching_mentoring": 2,
                    "incident_management": 3,
                    "stakeholder_communication": 3,
                    "java": 4,
                },
            },
            {
                "cycle": "FY2025-26",
                "cycle_end": "2026-03-31",
                "finalised_at": "2026-05-12",
                "rating": 4,
                "active_months": 9,
                "note": "Approved parental leave Oct-Dec 2025; rating based on active months.",
                "competencies": {
                    "technical_leadership": 2,
                    "design_reviews": 2,
                    "coaching_mentoring": 2,
                    "roadmap_estimation": 2,
                    "incident_management": 3,
                    "stakeholder_communication": 3,
                    "hiring_interviewing": 1,
                    "cost_optimization": 1,
                    "java": 4,
                },
            },
            {
                "cycle": "H1 FY2026-27 mid-year",
                "cycle_end": "2026-09-30",
                "finalised_at": "2026-12-10",
                "rating": 5,
                "active_months": 6,
                "note": "Finalised AFTER the 2026-12-01 nomination cut-off; must be excluded from nomination-time features.",
                "competencies": {"technical_leadership": 3, "design_reviews": 3},
            },
        ],
    },
)
w(
    "feedback_360/EMP1002.json",
    {
        "employee_id": "EMP1002",
        "collected_at": "2026-11-20T12:00:00+05:30",
        "responses": [
            {
                "rater_role": "peer",
                "strengths": ["incident handling under pressure", "deep Java expertise"],
                "improvements": [
                    {
                        "skill": "coaching_mentoring",
                        "severity": "high",
                        "note": "Takes over hard tickets himself instead of delegating",
                    }
                ],
            },
            {
                "rater_role": "direct_report_informal",
                "strengths": ["patient mentor in pairing sessions"],
                "improvements": [
                    {
                        "skill": "design_reviews",
                        "severity": "medium",
                        "note": "Rarely writes RFCs; decisions stay in his head",
                    }
                ],
            },
            {
                "rater_role": "product_manager",
                "strengths": ["reliable delivery"],
                "improvements": [
                    {
                        "skill": "stakeholder_communication",
                        "severity": "medium",
                        "note": "Needs to explain trade-offs to product in business terms",
                    },
                    {"skill": "roadmap_estimation", "severity": "medium", "note": "Estimates slip on multi-team work"},
                ],
            },
        ],
    },
)
w(
    "project_history/EMP1002.csv",
    """project_id,project,role,start,end,delivered_on_time,scope_team_size
PRJ-881,UPI refunds rewrite,tech owner,2025-01-06,2025-06-30,true,4
PRJ-902,Card tokenisation migration,senior engineer,2025-07-01,2025-09-30,true,6
PRJ-944,Payments idempotency RFC,author,2026-01-12,2026-03-20,false,3
PRJ-967,Settlement latency reduction,tech owner,2026-04-01,2026-10-15,true,5
""",
)

# ------------------------------------------------------------------ Case 3 PoC brief (semi-structured)
w(
    "assignment_briefs/POC-117.md",
    """
---
assignment_id: POC-117
type: proof_of_concept
title: Claims Document Q&A Assistant (GenAI RAG PoC)
employee_id: EMP1003
poc_lead: Dr. Meera Krishnan
start_date: 2026-12-14
demo_date: 2027-01-29
target_stack_must: [python, azure, azure_openai, prompt_engineering, embeddings_vector_search, azure_ai_search, rag, responsible_ai, fastapi]
target_stack_nice: [llm_evaluation, demo_storytelling, kubernetes]
---
Build a retrieval-augmented generation assistant that answers adjusters' questions over policy wordings and claim
documents using Azure OpenAI (GPT-4o) and Azure AI Search vector indexes, exposed through a FastAPI service.
The demo must show grounded answers with citations, an evaluation harness reporting groundedness, and PII redaction
guardrails so customer data never leaves the tenant. Tight window: 6 weeks including the year-end change freeze.
""",
)

# ------------------------------------------------------------------ HRMS leave + shift feeds, work calendar
w(
    "hrms/leave_feed.csv",
    """employee_id,leave_type,start,end,status,recorded_at
EMP1002,parental,2025-10-01,2025-12-31,approved,2025-09-10
EMP1001,casual,2026-12-31,2026-12-31,approved,2026-12-08
EMP1003,earned,2027-01-01,2027-01-02,approved,2026-12-01
""",
)
rows = ["employee_id,week_start,shift"]
for wk in [
    "2026-12-14",
    "2026-12-21",
    "2026-12-28",
    "2027-01-04",
    "2027-01-11",
    "2027-01-18",
    "2027-01-25",
    "2027-02-01",
]:
    rows.append(f"EMP1003,{wk},{'night' if wk in ('2026-12-21', '2027-01-11') else 'day'}")
for emp in ["EMP1001", "EMP1002"]:
    rows.append(f"{emp},2026-12-14,general")
w("hrms/shift_roster.csv", "\n".join(rows))
w(
    "calendars/work_calendar.csv",
    """employee_or_team,event_type,start,end,load_factor,source
team:data-platform,quarter_close_freeze,2026-12-29,2026-12-31,0.5,finance_calendar
team:data-platform,sprint_release,2027-02-08,2027-02-12,0.5,jira_release_calendar
team:payments-core,sprint_release,2027-01-18,2027-01-22,0.5,jira_release_calendar
team:payments-core,audit,2027-02-22,2027-02-26,0.5,compliance_calendar
EMP1003,poc_milestone_review,2027-01-08,2027-01-08,1.0,poc_tracker
EMP1003,poc_demo,2027-01-29,2027-01-29,0.0,poc_tracker
""",
)

# ------------------------------------------------------------------ Learning catalogue + rubric templates
SME = {
    "data": "Vikram Iyer (Staff Data Engineer)",
    "engineering": "Vikram Iyer (Staff Data Engineer)",
    "operations": "Arjun Das (SRE Lead)",
    "legacy": "Joseph Mathew (ETL SME)",
    "domain": "Neha Kapoor (Finance Ops Lead)",
    "behavioural": "Farah Ali (L&D Partner)",
    "leadership": "Sunita Rao (Director, Engineering)",
    "genai": "Dr. Meera Krishnan (AI Architect)",
    "cloud": "Dr. Meera Krishnan (AI Architect)",
    "platform": "Arjun Das (SRE Lead)",
}
w("catalog/sme_directory.json", SME)


def M(mid, title, skills, hours, prereq, rubric, rv, reviewer, task, desc, tracks, fam):
    return {
        "module_id": mid,
        "title": title,
        "skills": skills,
        "hours": hours,
        "prerequisites": prereq,
        "rubric_template": rubric,
        "rubric_version": rv,
        "reviewer_role": reviewer,
        "evaluation_task": task,
        "description": desc,
        "tracks": tracks,
        "skill_family": fam,
        "version": 1,
        "status": "active",
    }


modules = [
    M(
        "M-ENG-105",
        "Git & pull-request workflow at Nimbus",
        {"git": 2},
        2,
        [],
        "RB-KC",
        1,
        "manager",
        "Open, review and merge a PR following the 24h review SLA",
        "Branching, PR templates, review etiquette, CI checks.",
        ["onboarding"],
        "engineering",
    ),
    M(
        "M-DE-110",
        "Python data engineering essentials",
        {"python": 3},
        4,
        [],
        "RB-LAB",
        2,
        "sme",
        "Refactor a pandas job into a tested, typed module",
        "Packaging, typing, testing, logging for data jobs.",
        ["onboarding", "workstack_shift"],
        "data",
    ),
    M(
        "M-DE-101",
        "SQL performance for analytics",
        {"sql": 3},
        4,
        [],
        "RB-LAB",
        2,
        "sme",
        "Tune 3 slow warehouse queries with explain plans",
        "Indexes, partitions, explain plans.",
        ["onboarding"],
        "data",
    ),
    M(
        "M-DE-201",
        "Airflow fundamentals",
        {"airflow": 2},
        5,
        ["M-DE-110"],
        "RB-LAB",
        2,
        "sme",
        "Build a 4-task DAG with sensors and XCom",
        "DAGs, operators, sensors, scheduling, the Nimbus DAG naming convention.",
        ["onboarding"],
        "data",
    ),
    M(
        "M-DE-202",
        "Production Airflow: SLAs, retries, backfills",
        {"airflow": 3},
        6,
        ["M-DE-201"],
        "RB-LAB",
        2,
        "sme",
        "Ship the nightly settlement extract DAG with SLA-miss alerts, 3 retries and a documented backfill",
        "SLA misses, retries, idempotent tasks, backfills, alerting.",
        ["onboarding"],
        "data",
    ),
    M(
        "M-DE-210",
        "Data quality testing with Great Expectations",
        {"data_quality": 3},
        5,
        ["M-DE-110"],
        "RB-LAB",
        2,
        "sme",
        "Add an expectation suite (>=12 checks) gating the recon dataset; show a failing batch quarantined",
        "Expectation suites, checkpoints, data docs, quarantine patterns.",
        ["onboarding"],
        "data",
    ),
    M(
        "M-DE-220",
        "dbt modelling on the warehouse",
        {"dbt": 2, "data_modeling": 3},
        6,
        ["M-DE-101"],
        "RB-LAB",
        2,
        "sme",
        "Model the settlement mart in dbt with tests and docs",
        "Sources, models, tests, snapshots.",
        ["onboarding"],
        "data",
    ),
    M(
        "M-DE-230",
        "Spark performance tuning",
        {"spark": 3},
        6,
        ["M-DE-110"],
        "RB-LAB",
        1,
        "sme",
        "Cut a skewed join job runtime by 40%",
        "Partitioning, skew, AQE, caching.",
        ["onboarding"],
        "data",
    ),
    M(
        "M-OPS-150",
        "On-call & incident handling (Nimbus runbook)",
        {"incident_management": 3},
        3,
        [],
        "RB-SHADOW",
        1,
        "sme",
        "Shadow 2 on-call shifts then reverse-shadow 1 with a clean handoff note",
        "Paging, severity matrix, runbooks, handoffs, post-incident review for the nightly settlement batch.",
        ["onboarding", "promotion"],
        "operations",
    ),
    M(
        "M-LEG-160",
        "Legacy Informatica recon jobs: KT & reverse-shadow",
        {"informatica": 2},
        4,
        [],
        "RB-SHADOW",
        1,
        "sme",
        "Restart a late-file recon workflow in the lower environment unaided",
        "PowerCenter workflows, restart on late upstream file, known quirks of the legacy recon jobs.",
        ["onboarding"],
        "legacy",
    ),
    M(
        "M-DOM-120",
        "Finance reconciliation & settlement domain basics",
        {"finance_recon_domain": 2},
        3,
        [],
        "RB-KC",
        1,
        "sme",
        "Pass a 20-question domain check (>=80%)",
        "Settlement cycles, ledgers, breaks, quarter-end close freeze.",
        ["onboarding"],
        "domain",
    ),
    M(
        "M-BEH-130",
        "Stakeholder communication for data teams",
        {"stakeholder_communication": 3},
        3,
        [],
        "RB-WRITTEN",
        2,
        "manager",
        "Write two Monday reconciliation summaries accepted by finance controllers without rework",
        "Writing for non-technical finance stakeholders, status reports, presenting pipeline health at ops reviews.",
        ["onboarding", "promotion"],
        "behavioural",
    ),
    M(
        "M-LD-301",
        "Technical leadership foundations",
        {"technical_leadership": 3},
        6,
        [],
        "RB-LEAD",
        1,
        "mentor",
        "Lead one sprint's technical planning observed by mentor",
        "Setting direction, decision records, influence without authority.",
        ["promotion"],
        "leadership",
    ),
    M(
        "M-LD-310",
        "Running design reviews & writing RFCs",
        {"design_reviews": 3},
        5,
        ["M-LD-301"],
        "RB-LEAD",
        1,
        "mentor",
        "Author an RFC and facilitate its design review end-to-end",
        "RFC templates, review facilitation, trade-off records.",
        ["promotion"],
        "leadership",
    ),
    M(
        "M-LD-320",
        "Coaching, mentoring & delegation",
        {"coaching_mentoring": 3},
        5,
        ["M-LD-301"],
        "RB-LEAD",
        1,
        "mentor",
        "Delegate 3 hard tickets with coaching plans; reports rate support >=4/5",
        "GROW model, delegation ladder, feedback.",
        ["promotion"],
        "leadership",
    ),
    M(
        "M-LD-330",
        "Structured hiring interviews (panel certification)",
        {"hiring_interviewing": 2},
        4,
        [],
        "RB-SHADOW",
        1,
        "sme",
        "Shadow 2 + reverse-shadow 1 panel with calibrated scorecard",
        "Structured interviews, bias mitigation, scorecards.",
        ["promotion"],
        "leadership",
    ),
    M(
        "M-LD-340",
        "Roadmapping & estimation",
        {"roadmap_estimation": 3},
        5,
        ["M-LD-301"],
        "RB-LEAD",
        1,
        "mentor",
        "Produce a 2-quarter roadmap with confidence-ranged estimates reviewed by PM",
        "Estimation, dependencies, roadmap trade-offs.",
        ["promotion"],
        "leadership",
    ),
    M(
        "M-LD-350",
        "Incident commander certification",
        {"incident_management": 4},
        4,
        ["M-OPS-150"],
        "RB-SHADOW",
        1,
        "sme",
        "Act as incident commander in a game-day drill",
        "Incident command, comms, blameless post-mortems.",
        ["promotion"],
        "operations",
    ),
    M(
        "M-LD-360",
        "Cloud cost (FinOps) for leads",
        {"cost_optimization": 2},
        4,
        [],
        "RB-WRITTEN",
        2,
        "sme",
        "Write a cost-saving proposal memo for one service (baseline, levers, projected saving) and defend it to the SRE lead",
        "Cost allocation, rightsizing, unit economics.",
        ["promotion"],
        "platform",
    ),
    M(
        "M-LD-370",
        "Executive stakeholder management",
        {"stakeholder_communication": 4},
        4,
        ["M-BEH-130"],
        "RB-WRITTEN",
        2,
        "mentor",
        "Write and present a trade-off memo to product leadership",
        "Business framing, trade-offs, escalation.",
        ["promotion"],
        "behavioural",
    ),
    M(
        "M-GA-401",
        "Python for Java engineers",
        {"python": 2},
        5,
        [],
        "RB-LAB",
        2,
        "sme",
        "Port a small Java utility to idiomatic, tested Python",
        "Python idioms, venvs, typing, pytest for Java developers.",
        ["workstack_shift"],
        "genai",
    ),
    M(
        "M-GA-405",
        "Azure fundamentals (AZ-900 path)",
        {"azure": 2},
        4,
        [],
        "RB-KC",
        1,
        "sme",
        "Pass AZ-900 practice test >=80%",
        "Subscriptions, resource groups, identity, networking basics.",
        ["workstack_shift"],
        "cloud",
    ),
    M(
        "M-GA-410",
        "Azure OpenAI service essentials",
        {"azure_openai": 2},
        4,
        ["M-GA-405", "M-GA-401"],
        "RB-LAB",
        2,
        "sme",
        "Call GPT-4o via Azure OpenAI with managed identity and token budgeting",
        "Deployments, quotas, content filters, SDKs.",
        ["workstack_shift"],
        "genai",
    ),
    M(
        "M-GA-415",
        "Prompt engineering patterns",
        {"prompt_engineering": 3},
        3,
        ["M-GA-410"],
        "RB-LAB",
        2,
        "sme",
        "Write a versioned prompt set with 10 test cases",
        "System prompts, few-shot, structured output, prompt versioning.",
        ["workstack_shift"],
        "genai",
    ),
    M(
        "M-GA-420",
        "Embeddings & vector search",
        {"embeddings_vector_search": 3},
        4,
        ["M-GA-410"],
        "RB-LAB",
        2,
        "sme",
        "Embed 500 policy chunks and report recall@5",
        "Chunking, embeddings, similarity, hybrid search.",
        ["workstack_shift"],
        "genai",
    ),
    M(
        "M-GA-425",
        "Azure AI Search for RAG",
        {"azure_ai_search": 3},
        4,
        ["M-GA-420"],
        "RB-LAB",
        2,
        "sme",
        "Build a vector + keyword hybrid index with semantic ranker",
        "Indexes, skillsets, vector fields, semantic ranking.",
        ["workstack_shift"],
        "genai",
    ),
    M(
        "M-GA-430",
        "RAG patterns end-to-end (build lab)",
        {"rag": 3},
        6,
        ["M-GA-425", "M-GA-415"],
        "RB-LAB",
        2,
        "sme",
        "Answer 20 claims questions with citations",
        "Retrieval, grounding, citations, failure modes.",
        ["workstack_shift"],
        "genai",
    ),
    M(
        "M-GA-440",
        "LLM evaluation & groundedness testing",
        {"llm_evaluation": 3},
        4,
        ["M-GA-430"],
        "RB-LAB",
        2,
        "sme",
        "Ship an eval harness reporting groundedness >=0.8",
        "Eval sets, groundedness, regression tests.",
        ["workstack_shift"],
        "genai",
    ),
    M(
        "M-GA-445",
        "Responsible AI: PII guardrails & content safety",
        {"responsible_ai": 3},
        3,
        ["M-GA-410"],
        "RB-LAB",
        2,
        "sme",
        "Demonstrate PII redaction before prompts leave the tenant",
        "PII detection, content safety, data residency.",
        ["workstack_shift"],
        "genai",
    ),
    M(
        "M-GA-450",
        "FastAPI service wrapper for the PoC",
        {"fastapi": 2},
        3,
        ["M-GA-430"],
        "RB-LAB",
        2,
        "sme",
        "Expose the RAG chain as an authenticated FastAPI endpoint",
        "FastAPI, pydantic, auth, OpenAPI.",
        ["workstack_shift"],
        "genai",
    ),
    M(
        "M-GA-460",
        "Demo storytelling for PoCs",
        {"demo_storytelling": 3},
        2,
        ["M-GA-430"],
        "RB-POCDEMO",
        1,
        "poc_lead",
        "Run the PoC demo dry-run scored by PoC lead and architect",
        "Narrative, live-demo risk management, success metrics.",
        ["workstack_shift"],
        "behavioural",
    ),
    M(
        "M-PL-470",
        "AKS deployment basics",
        {"kubernetes": 2},
        5,
        [],
        "RB-LAB",
        2,
        "sme",
        "Deploy the FastAPI service to AKS with health probes",
        "Deployments, services, probes, secrets.",
        ["workstack_shift"],
        "platform",
    ),
]
w("catalog/modules.json", modules)

rubrics = [
    {
        "rubric_id": "RB-LAB",
        "version": 1,
        "status": "superseded",
        "task_type": "hands_on_lab",
        "criteria": [{"name": "Correctness", "weight": 0.6}, {"name": "Code quality", "weight": 0.4}],
        "pass_threshold_pct": 60,
    },
    {
        "rubric_id": "RB-LAB",
        "version": 2,
        "status": "active",
        "task_type": "hands_on_lab",
        "criteria": [
            {"name": "Functional correctness", "weight": 0.4, "evidence": "task output / test run"},
            {"name": "Code quality & readability", "weight": 0.2, "evidence": "PR diff"},
            {"name": "Testing & validation", "weight": 0.2, "evidence": "tests / checks added"},
            {"name": "Explanation of design choices", "weight": 0.2, "evidence": "5-min walkthrough"},
        ],
        "scale": "1-4 (1 not yet, 2 developing, 3 meets, 4 exceeds)",
        "pass_threshold_pct": 70,
    },
    {
        "rubric_id": "RB-SHADOW",
        "version": 1,
        "status": "active",
        "task_type": "shadow_and_reverse_shadow",
        "criteria": [
            {"name": "Follows runbook steps", "weight": 0.4, "evidence": "shift log"},
            {"name": "Correct escalation decisions", "weight": 0.3, "evidence": "reviewer observation"},
            {"name": "Handoff note quality", "weight": 0.3, "evidence": "handoff note"},
        ],
        "scale": "1-4",
        "pass_threshold_pct": 75,
    },
    {
        "rubric_id": "RB-KC",
        "version": 1,
        "status": "active",
        "task_type": "knowledge_check",
        "criteria": [{"name": "Quiz score", "weight": 1.0, "evidence": "LMS quiz"}],
        "scale": "percent",
        "pass_threshold_pct": 80,
    },
    {
        "rubric_id": "RB-WRITTEN",
        "version": 2,
        "status": "active",
        "task_type": "written_artifact",
        "criteria": [
            {"name": "Clarity & structure", "weight": 0.35, "evidence": "artifact"},
            {"name": "Accuracy", "weight": 0.35, "evidence": "artifact vs source data"},
            {"name": "Audience fit", "weight": 0.3, "evidence": "stakeholder acceptance"},
        ],
        "scale": "1-4",
        "pass_threshold_pct": 70,
    },
    {
        "rubric_id": "RB-LEAD",
        "version": 1,
        "status": "active",
        "task_type": "observed_leadership_practice",
        "criteria": [
            {"name": "Outcome achieved", "weight": 0.35, "evidence": "artifact / decision record"},
            {"name": "Process & facilitation", "weight": 0.35, "evidence": "mentor observation"},
            {"name": "Stakeholder / team feedback", "weight": 0.3, "evidence": "pulse survey"},
        ],
        "scale": "1-4",
        "pass_threshold_pct": 75,
    },
    {
        "rubric_id": "RB-POCDEMO",
        "version": 1,
        "status": "active",
        "task_type": "poc_demo",
        "criteria": [
            {"name": "Working end-to-end demo", "weight": 0.35, "evidence": "live demo"},
            {"name": "Groundedness >= 0.8 on eval set", "weight": 0.25, "evidence": "eval report"},
            {"name": "PII guardrails demonstrated", "weight": 0.2, "evidence": "redaction test"},
            {"name": "Narrative & success metrics", "weight": 0.2, "evidence": "panel scoring"},
        ],
        "scale": "1-4",
        "pass_threshold_pct": 75,
    },
]
w("catalog/rubric_templates.json", rubrics)

# ------------------------------------------------------------------ Adhoc documents
w(
    "adhoc/KT_settlement_batch_handoff.md",
    """
# KT: Nightly settlement batch handoff (Pune -> Bengaluru data-platform)
Owner: Pune data ops. Recorded 2026-12-02.
The nightly settlement batch must finish by 06:00 IST. On-call engineer watches the Airflow SLA dashboard.
When the upstream bank file lands late, restart the two Informatica PowerCenter recon workflows (wf_recon_card, wf_recon_upi)
in order. Escalate Sev2 to the finance ops lead if the reconciliation summary cannot be produced by 09:30 Monday.
Contact: on-call rota sheet; phone bridge +91 80 4000 1234.
""",
)
w(
    "adhoc/transcript_POC117_kickoff.txt",
    """
[00:00] Rahul (manager): Priya moves to POC-117 from Monday; her L2 support rota continues on the night weeks.
[02:10] Meera (PoC lead): Customer wants grounded answers with citations; groundedness above 0.8 on our eval set.
[03:45] Customer: No customer PII can leave our Azure tenant. Redact before the prompt.
[05:20] Meera: We will use Azure AI Search hybrid vector index and GPT-4o. FastAPI for the service.
[07:02] Rahul: Year-end change freeze from 29 Dec to 31 Dec, plan around it. Call me on 98470 55555 if blocked.
""",
)
w(
    "adhoc/meeting_notes_payments_leads_sync.md",
    """
# Payments leads sync - 2026-11-26
- Rohan to co-facilitate the Q1 roadmap planning with Sunita (shadow, then lead in Q2).
- Rohan to take incident commander role in the January game-day.
- Hiring: Rohan to join SDE-2 panels after panel certification.
""",
)

# ------------------------------------------------------------------ Schedule change events (event-driven feed)
events = [
    {
        "event_id": "EVT-9001",
        "employee_id": "EMP1001",
        "event_type": "release_crunch",
        "start": "2027-01-04",
        "end": "2027-01-15",
        "weekly_learning_hours": 1.5,
        "reason": "Settlement platform v4 release crunch",
        "emitted_at": "2026-12-28T10:00:00+05:30",
        "source": "jira_release_calendar",
    },
    {
        "event_id": "EVT-9002",
        "employee_id": "EMP1002",
        "event_type": "client_travel",
        "start": "2027-01-25",
        "end": "2027-02-05",
        "weekly_learning_hours": 1.0,
        "reason": "On-site with acquiring bank partner",
        "emitted_at": "2027-01-18T10:00:00+05:30",
        "source": "travel_desk",
    },
    {
        "event_id": "EVT-9003",
        "employee_id": "EMP1003",
        "event_type": "poc_deadline_shift",
        "new_demo_date": "2027-01-19",
        "reason": "Customer steering committee moved earlier",
        "emitted_at": "2026-12-21T11:00:00+05:30",
        "source": "poc_tracker",
    },
    {
        "event_id": "EVT-9003",
        "employee_id": "EMP1003",
        "event_type": "poc_deadline_shift",
        "new_demo_date": "2027-01-19",
        "reason": "DUPLICATE DELIVERY (at-least-once bus)",
        "emitted_at": "2026-12-21T11:00:00+05:30",
        "source": "poc_tracker",
    },
    {
        "event_id": "EVT-9004",
        "employee_id": "EMP1004",
        "event_type": "approved_leave",
        "start": "2027-01-05",
        "end": "2027-01-06",
        "weekly_learning_hours": 0,
        "reason": "Personal",
        "emitted_at": "2026-12-28T11:00:00+05:30",
        "source": "hrms",
    },
    {
        "event_id": "EVT-9005",
        "employee_id": "EMP1001",
        "event_type": "release_crunch",
        "emitted_at": "2026-12-28T11:05:00+05:30",
        "source": "jira_release_calendar",
    },
    {
        "event_id": "EVT-9006",
        "employee_id": "EMP1003",
        "event_type": "capacity_increase",
        "start": "2026-12-21",
        "end": "2027-01-19",
        "weekly_learning_hours": 12,
        "approved_by": "MGR-410 (Rahul Menon)",
        "reason": "Manager accepted escalation option 1 after EVT-9003",
        "emitted_at": "2026-12-21T17:00:00+05:30",
        "source": "plan_approval_ui",
    },
]
w("events/schedule_events.jsonl", "\n".join(json.dumps(e) for e in events))


# ------------------------------------------------------------------ Historical cohort for readiness-model backtest, fairness & drift
def cohort(n, seed, genai_shift=0.0, label_bias=True):
    rnd = random.Random(seed)
    out = []
    for i in range(n):
        shift = rnd.random() < 0.3
        leave = rnd.random() < 0.25
        active_months = 12 - (rnd.choice([2, 3, 4]) if leave else 0)
        true_comp = rnd.gauss(0, 1)
        appraisal_prorated = min(1, max(0.2, 0.7 + 0.12 * true_comp + rnd.gauss(0, 0.05)))
        appraisal_zero_filled = appraisal_prorated * active_months / 12  # the unfair legacy calculation
        readiness_gap = min(1, max(0, 0.45 - 0.15 * true_comp + rnd.gauss(0, 0.06)))
        jd_cov = min(1, max(0, 0.72 + 0.1 * true_comp - genai_shift + rnd.gauss(0, 0.07)))
        hours_logged = max(0, 480 - (110 if leave else 0) - (60 if shift else 0) + rnd.gauss(0, 30) + 20 * true_comp)
        logit = 1.6 * true_comp - (0.9 if (label_bias and leave) else 0) - (0.5 if (label_bias and shift) else 0) - 0.2
        p = 1 / (1 + 2.718281828 ** (-logit))
        promoted = 1 if rnd.random() < p else 0
        post_score = min(100, max(0, 62 + 18 * promoted + 6 * true_comp + rnd.gauss(0, 4)))
        nom = f"2025-{rnd.randint(1, 12):02d}-01"
        out.append(
            {
                "employee_pid": f"C{seed}-{i:04d}",
                "as_of": nom,
                "rotational_shift": int(shift),
                "had_leave": int(leave),
                "appraisal_strength": round(appraisal_prorated, 4),
                "appraisal_strength_zero_filled": round(appraisal_zero_filled, 4),
                "promotion_readiness_gap": round(readiness_gap, 4),
                "jd_skill_coverage": round(jd_cov, 4),
                "improvement_severity": round(min(1, max(0, 0.4 - 0.1 * true_comp + rnd.gauss(0, 0.08))), 4),
                "hours_logged_last_quarter": round(hours_logged, 1),
                "promotion_outcome": promoted,
                "post_training_score": round(post_score, 1),
                "outcome_time": f"2026-{rnd.randint(1, 6):02d}-15",
            }
        )
    return out


for name, rows_ in [
    ("cohort_history.csv", cohort(6000, 7)),
    ("cohort_current.csv", cohort(1500, 11, genai_shift=0.05)),
]:
    p = SRC / "cohort" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows_[0].keys()))
        wr.writeheader()
        wr.writerows(rows_)

print(f"Synthetic dataset written to {SRC}")

# ------------------------------------------------------------------ A corrupt partner upload (proves dead-letter handling)
(SRC / "catalog" / "partner_modules_upload.json").write_text(
    '[{"module_id": "EXT-01", "title": "Vendor course", "hours": 4,'
)
print("Corrupt partner upload written (expected to be dead-lettered)")


# ------------------------------------------------------------------ Additional malformed records (quarantine-recall test set)
# Each record is valid except for ONE injected defect, so the expected reason code is unambiguous.
def _bad(eid, name, defect, **override):
    base = {
        "employee_id": eid,
        "full_name": name,
        "email": f"{name.split()[0].lower()}@nimbusfin.example",
        "phone": None,
        "track": "onboarding",
        "current_role": "Data Engineer II",
        "target_role": None,
        "jd_id": "JD-DE2",
        "jd_version": 3,
        "team": "data-platform",
        "date_of_joining": "2026-12-01",
        "probation_checkpoint": "2027-03-01",
        "years_experience_declared": 4,
        "manager_id": "MGR-201",
        "manager_name": "Sandeep Kulkarni",
        "location": "Bengaluru",
        "shift_type": "general",
        "consent": {
            "purpose": "learning_and_development",
            "notice_version": "dpdp-notice-v2",
            "granted_at": "2026-12-01T10:00:00+05:30",
        },
        "_injected_defect": defect,
    }
    base.update(override)
    return base


bad_records = [
    _bad("EMP1005", "Meera Joshi", "no DPDP consent for the L&D purpose", consent=None),
    _bad("EMP1006", "Arjun Pillai", "date of joining in the future", date_of_joining="2027-02-01"),
    _bad("EMP1007", "Sneha Reddy", "wrong data type for experience", years_experience_declared="five"),
    _bad("EMP1008", "Imran Shaikh", "references a retired JD version not in the repository", jd_version=1),
    _bad(
        "EMP1009",
        "Lakshmi Iyer",
        "promotion record without the mandatory 360 feedback",
        track="promotion",
        current_role="Senior Software Engineer",
        target_role="Engineering Lead",
        jd_id="JD-SSE",
        jd_version=2,
        target_jd_id="JD-EL",
        target_jd_version=4,
        team="payments-core",
        nomination_date="2026-12-01",
        promotion_panel_date="2027-03-22",
        probation_checkpoint=None,
        years_experience_declared=6,
        manager_id="MGR-305",
        manager_name="Sunita Rao",
    ),
    _bad("EMP1010", "Rahul Bose", "unknown track value", track="secondment"),
]
master = json.loads((SRC / "hrms" / "employee_master.json").read_text())
master = [m for m in master if m["employee_id"] not in {b["employee_id"] for b in bad_records}]
w("hrms/employee_master.json", master + [{k: v for k, v in b.items() if k != "_injected_defect"} for b in bad_records])

roster = (SRC / "hrms" / "shift_roster.csv").read_text().strip().splitlines()
roster += [
    f"{b['employee_id']},2026-12-14,general"
    for b in bad_records
    if f"{b['employee_id']},2026-12-14,general" not in roster
]
w("hrms/shift_roster.csv", "\n".join(roster))

for b in bad_records:
    first = b["full_name"].split()[0]
    years = b["years_experience_declared"] if isinstance(b["years_experience_declared"], (int, float)) else 5
    w(
        f"resumes/{b['employee_id']}_resume.txt",
        f"""
{b["full_name"].upper()}
Engineer with {years} years of experience.
- Built Python and SQL batch pipelines on AWS; Git pull requests.
Skills: Python, SQL, Spark, AWS, Git
""",
    )
    if b["track"] != "promotion":
        w(
            f"interview_feedback/{b['employee_id']}.json",
            {
                "employee_id": b["employee_id"],
                "jd_ref": {"jd_id": "JD-DE2", "version": 3},
                "event_time": "2026-11-15T15:00:00+05:30",
                "panel": [
                    {
                        "panelist": "P-17",
                        "round": "technical",
                        "recommendation": "hire",
                        "positives": [{"skill": "sql", "rating": 4, "note": f"{first}: solid SQL"}],
                        "improvements": [{"skill": "airflow", "severity": "medium", "note": "limited orchestration"}],
                    }
                ],
            },
        )
    else:
        w(
            f"appraisals/{b['employee_id']}.json",
            {
                "employee_id": b["employee_id"],
                "cycles": [
                    {
                        "cycle": "FY2025-26",
                        "cycle_end": "2026-03-31",
                        "finalised_at": "2026-05-12",
                        "rating": 4,
                        "active_months": 12,
                        "competencies": {"technical_leadership": 2, "design_reviews": 2},
                    }
                ],
            },
        )

# Ground-truth labels for the quality-gate evaluation (NOT ingested; lives outside data/sources).
labels = {
    "EMP1001": {"expected": "PASS_WITH_WARNINGS"},
    "EMP1002": {"expected": "PASS"},
    "EMP1003": {"expected": "PASS"},
    "EMP1004": {
        "expected": "QUARANTINED",
        "reasons": [
            "G01_mandatory_fields",
            "G04_jd_version",
            "G05_experience_consistency",
            "G06_feedback_conflict",
            "G07_schedule_feed_present",
        ],
        "defect": "missing JD version, contradictory experience, conflicting feedback, no roster feed, Aadhaar/PAN in resume",
    },
}
reason_for = {
    "EMP1005": ["G08_dpdp_consent_purpose"],
    "EMP1006": ["G09_date_sanity"],
    "EMP1007": ["G02_schema_types"],
    "EMP1008": ["G04_jd_version"],
    "EMP1009": ["G03_required_documents"],
    "EMP1010": ["G02_schema_types"],
}
for b in bad_records:
    labels[b["employee_id"]] = {
        "expected": "QUARANTINED",
        "reasons": reason_for[b["employee_id"]],
        "defect": b["_injected_defect"],
    }
lp = ROOT / "data" / "labels" / "expected_gate_outcomes.json"
lp.parent.mkdir(parents=True, exist_ok=True)
lp.write_text(json.dumps(labels, indent=2))

# ------------------------------------------------------------------ SIMULATED post-training evaluations (clearly synthetic)
# Used ONLY to demonstrate the skill-lift metric; never ingested, never a feature (post_training_score is leakage-blocked).
sim = {
    "_notice": "SYNTHETIC - simulated rubric scores to illustrate the skill-lift metric; not real assessment data",
    "employee_id": "EMP1001",
    "scores": {
        "M-OPS-150": {"Follows runbook steps": 4, "Correct escalation decisions": 3, "Handoff note quality": 3},
        "M-LEG-160": {"Follows runbook steps": 3, "Correct escalation decisions": 3, "Handoff note quality": 3},
        "M-DOM-120": {"Quiz score": 3.5},
        "M-BEH-130": {"Clarity & structure": 3, "Accuracy": 4, "Audience fit": 3},
        "M-DE-201": {
            "Functional correctness": 3,
            "Code quality & readability": 3,
            "Testing & validation": 3,
            "Explanation of design choices": 3,
        },
        "M-DE-202": {
            "Functional correctness": 4,
            "Code quality & readability": 3,
            "Testing & validation": 3,
            "Explanation of design choices": 3,
        },
        "M-DE-210": {
            "Functional correctness": 2,
            "Code quality & readability": 3,
            "Testing & validation": 2,
            "Explanation of design choices": 3,
        },
        "M-DE-220": {
            "Functional correctness": 3,
            "Code quality & readability": 3,
            "Testing & validation": 3,
            "Explanation of design choices": 4,
        },
    },
}
sp = ROOT / "data" / "simulated" / "post_training_evaluations_SYNTHETIC.json"
sp.parent.mkdir(parents=True, exist_ok=True)
sp.write_text(json.dumps(sim, indent=2))
print("Extended malformed set, labels and simulated evaluations written")

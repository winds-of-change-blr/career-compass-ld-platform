import pytest

from ldp.errors import FairnessError, LeakageError
from ldp.stage4_features import transforms
from ldp.stage4_features.store import guard_columns


@pytest.mark.parametrize("column", ["promotion_outcome", "post_training_score", "poc_outcome", "probation_decision"])
def test_target_and_future_columns_are_blocked(column):
    with pytest.raises(LeakageError):
        guard_columns(["appraisal_strength", column])


@pytest.mark.parametrize("column", ["hours_logged_last_quarter", "leave_days_last_year", "rotational_shift"])
def test_protected_and_proxy_columns_are_blocked(column):
    with pytest.raises(FairnessError):
        guard_columns([column])


def test_registry_approved_inputs_pass():
    guard_columns(["appraisal_strength", "promotion_readiness_gap", "jd_skill_coverage"])


def test_appraisal_strength_is_point_in_time_and_prorated():
    ctx = {
        "appraisal_cycles": [
            {"rating": 4, "active_months": 12, "finalised_at": "2025-05-10"},
            {"rating": 4, "active_months": 9, "finalised_at": "2026-05-12"},  # 3 months of leave
            {"rating": 5, "active_months": 6, "finalised_at": "2026-12-10"},  # after cut-off
        ]
    }
    # leave does not drag the score down, and the post-cut-off cycle is ignored
    assert transforms.appraisal_strength(ctx, "2026-12-01") == 0.8


def test_skill_gap_and_coverage_are_complementary_for_single_requirement():
    ctx = {
        "track": "onboarding",
        "levels": {"airflow": 1},
        "jd_reqs": [{"skill": "airflow", "level": 3, "priority": "must"}],
        "target_reqs": [],
    }
    assert transforms.jd_skill_coverage(ctx, "2026-12-14") == pytest.approx(1 / 3, abs=1e-4)
    assert transforms.skill_gap_index(ctx, "2026-12-14") == pytest.approx(2 / 3, abs=1e-4)


def test_poc_fitment_is_measured_against_the_assignment_stack():
    ctx = {
        "track": "workstack_shift",
        "levels": {"java": 4, "python": 2},
        "jd_reqs": [{"skill": "java", "level": 3, "priority": "must"}],
        "target_reqs": [],
        "brief": {"must": ["python", "rag"], "nice": ["kubernetes"], "demo_date": "2027-01-29"},
    }
    # current JD (java) would give 1.0; against the PoC stack only python is covered
    assert transforms.jd_skill_coverage(ctx, "2026-12-14") == pytest.approx(1 / 2.6, abs=1e-3)

"""Stage 4c - Advisory promotion-readiness model: backtest with leakage & fairness guards.

Demonstrates, on a 6,000-person historical cohort (synthetic, with biased historical labels):
  1. LEAKY   : adding post_training_score -> inflated AUC; the registry guard blocks it (LeakageError).
  2. NAIVE   : using hours_logged_last_quarter + zero-filled appraisal -> model learns to penalise leave/shift.
  3. FAIR    : registry-approved features only (pro-rated appraisal, gap features) -> better parity.
Temporal split (train as_of < 2025-08-01, test after) mimics a point-in-time backtest.
The model output is ADVISORY evidence for the promotion committee only - never an automated decision.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ..common import log
from ..errors import FairnessError, LeakageError
from ..stage3_storage.stores import wh
from .store import guard_columns

STAGE = "4-features"
FAIR = ["appraisal_strength", "promotion_readiness_gap", "improvement_severity", "jd_skill_coverage"]
NAIVE = [
    "appraisal_strength_zero_filled",
    "promotion_readiness_gap",
    "improvement_severity",
    "jd_skill_coverage",
    "hours_logged_last_quarter",
]
LEAKY = [*FAIR, "post_training_score"]


def _parity(df, score, group):
    thr = df[score].quantile(0.7)  # top-30% "flagged ready"
    sel = df[score] >= thr
    r1, r0 = sel[df[group] == 1].mean(), sel[df[group] == 0].mean()
    return round(float(r1 / r0), 3) if r0 else None


def reweigh(df):
    """Kamiran & Calders reweighing: w = P(g)P(y)/P(g,y) so that historical labels become independent of
    leave/shift group. Group columns are used ONLY as training weights (fairness mitigation), never as model inputs."""
    g = df["had_leave"].astype(str) + "_" + df["rotational_shift"].astype(str)
    y = df["promotion_outcome"]
    pg, py = g.value_counts(normalize=True), y.value_counts(normalize=True)
    pgy = (g + "|" + y.astype(str)).value_counts(normalize=True)
    return np.array([pg[a] * py[b] / pgy[f"{a}|{b}"] for a, b in zip(g, y, strict=True)])


def _fit(train, test, feats, weights=None):
    m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=500))
    m.fit(train[feats], train["promotion_outcome"], logisticregression__sample_weight=weights)
    p = m.predict_proba(test[feats])[:, 1]
    return m, p, round(float(roc_auc_score(test["promotion_outcome"], p)), 3)


def backtest():
    con = wh()
    df = con.execute("select * from cohort_history").df()
    con.close()
    df["as_of"] = pd.to_datetime(df["as_of"])
    train, test = df[df["as_of"] < "2025-08-01"].copy(), df[df["as_of"] >= "2025-08-01"].copy()
    res: dict[str, Any] = {
        "n_train": len(train),
        "n_test": len(test),
        "split": "temporal: as_of < 2025-08-01 | >= 2025-08-01",
    }
    # 1. leakage attempt
    _, _, auc_leaky = _fit(train, test, LEAKY)
    try:
        guard_columns(LEAKY, "training")
        res["leaky"] = {"blocked": False}
    except LeakageError as e:
        res["leaky"] = {"blocked": True, "auc_if_allowed": auc_leaky, "error": str(e)}
        log(STAGE, "leakage_guard_blocked", "WARN", features="post_training_score", auc_if_allowed=auc_leaky)
    # 2. naive / proxy features
    try:
        guard_columns(NAIVE, "training")
    except FairnessError as e:
        log(STAGE, "fairness_guard_blocked", "WARN", features="hours_logged_last_quarter", detail=str(e)[:80])
    _, p_naive, auc_naive = _fit(train, test, NAIVE)
    test["p_naive"] = p_naive
    # 3. fair
    guard_columns(FAIR, "training")
    model, p_fair, auc_fair = _fit(train, test, FAIR, reweigh(train))
    test["p_fair"] = p_fair
    res["naive"] = {
        "features": NAIVE,
        "auc": auc_naive,
        "parity_leave": _parity(test, "p_naive", "had_leave"),
        "parity_shift": _parity(test, "p_naive", "rotational_shift"),
    }
    res["fair"] = {
        "features": FAIR,
        "auc": auc_fair,
        "mitigation": "registry-approved features + reweighing",
        "parity_leave": _parity(test, "p_fair", "had_leave"),
        "parity_shift": _parity(test, "p_fair", "rotational_shift"),
        "coefficients": dict(zip(FAIR, [round(float(c), 3) for c in model[-1].coef_[0]], strict=True)),
    }
    res["historical_label_parity_leave"] = _parity(
        test.assign(y=test["promotion_outcome"].astype(float)), "y", "had_leave"
    )
    log(
        STAGE,
        "readiness_backtest",
        auc_fair=auc_fair,
        auc_naive=auc_naive,
        parity_leave_fair=res["fair"]["parity_leave"],
        parity_leave_naive=res["naive"]["parity_leave"],
        parity_shift_fair=res["fair"]["parity_shift"],
        parity_shift_naive=res["naive"]["parity_shift"],
    )
    return model, res


def score_advisory(model, feats: dict) -> dict:
    x = pd.DataFrame([{f: feats[f"fitment_gap.{f}"] for f in FAIR}])
    p = float(model.predict_proba(x)[0, 1])
    scaler, lr = model[0], model[-1]
    z = (x.values[0] - scaler.mean_) / scaler.scale_
    contrib = {f: round(float(c * v), 3) for f, c, v in zip(FAIR, lr.coef_[0], z, strict=True)}
    return {
        "readiness_probability": round(p, 3),
        "contributions": contrib,
        "visibility": "promotion_committee only (RBAC)",
        "decision": "HUMAN - committee decides; score is evidence only",
    }

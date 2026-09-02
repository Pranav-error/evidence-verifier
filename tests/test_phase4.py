"""Tests for conformal calibration and the glass-box additive model."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from verifier.conformal import abstention_rate, calibrate, sweep  # noqa: E402
from verifier.score import AdditiveModel, auc, label_for  # noqa: E402


# ------------------------------------------------------------------- conformal

def test_threshold_bounds_the_false_positive_rate():
    scores = [i / 1000 for i in range(1000)]
    c = calibrate(scores, alpha=0.05)
    assert c.achievable
    assert abstention_rate(scores, c) <= 0.05


@pytest.mark.parametrize("alpha", [0.01, 0.02, 0.05, 0.10, 0.25])
def test_bound_holds_across_alphas(alpha):
    scores = [i / 500 for i in range(500)]
    c = calibrate(scores, alpha=alpha)
    assert abstention_rate(scores, c) <= alpha


def test_alpha_below_the_finite_sample_limit_is_refused():
    """With n calibration points no threshold can promise alpha < 1/(n+1).

    Saying so is the point of the method. Silently returning a threshold that
    cannot honour the promise would be worse than no guarantee at all.
    """
    c = calibrate([0.1, 0.2, 0.3], alpha=0.001)
    assert not c.achievable
    assert c.threshold == float("inf")
    assert "NOT ACHIEVABLE" in str(c)


def test_an_unachievable_threshold_flags_nothing():
    c = calibrate([0.1, 0.2], alpha=0.0001)
    assert not c.flags(0.99)


def test_empty_calibration_set_promises_nothing():
    assert not calibrate([], alpha=0.05).achievable


def test_tighter_promises_need_higher_thresholds():
    scores = [i / 800 for i in range(800)]
    achievable = [c for c in sweep(scores) if c.achievable]
    thresholds = [c.threshold for c in achievable]
    assert thresholds == sorted(thresholds, reverse=True)


@pytest.mark.parametrize("alpha", [0, 1, -0.1, 1.5])
def test_invalid_alpha_rejected(alpha):
    with pytest.raises(ValueError):
        calibrate([0.1, 0.2], alpha=alpha)


# ----------------------------------------------------------------------- AUC

def test_auc_of_perfect_separation():
    assert auc([0.1, 0.2, 0.8, 0.9], [0, 0, 1, 1]) == 1.0


def test_auc_of_random_scores_is_half():
    assert auc([0.5, 0.5, 0.5, 0.5], [0, 0, 1, 1]) == 0.5


def test_auc_undefined_with_one_class():
    import math
    assert math.isnan(auc([0.1, 0.2], [0, 0]))


# ------------------------------------------------------------- additive model

def _toy():
    """One decisive feature, one irrelevant one."""
    X, y = [], []
    for _ in range(60):
        X.append([1.0, 0.0]); y.append(1)      # contradicted -> tampered
        X.append([0.0, 0.0]); y.append(0)      # passed       -> authentic
        X.append([-1.0, 1.0]); y.append(0)     # could not run
    return X, y, ["decisive", "noise"]


def test_model_learns_the_decisive_feature():
    X, y, names = _toy()
    m = AdditiveModel().fit(X, y, names)
    assert m.weights["decisive"][1] > m.weights["decisive"][0]
    assert auc(m.score_all(X), y) > 0.9


def test_explanation_ranks_by_absolute_contribution():
    X, y, names = _toy()
    m = AdditiveModel().fit(X, y, names)
    parts = m.explain([1.0, 0.0])
    assert parts[0][0] == "decisive"
    assert abs(parts[0][2]) >= abs(parts[-1][2])


def test_shape_function_covers_all_three_states():
    X, y, names = _toy()
    m = AdditiveModel().fit(X, y, names)
    assert set(m.shape("decisive")) == {"could not run", "passed", "contradicted"}


def test_derived_features_are_not_labelled_as_checks():
    """REGRESSION: 'has_external_anchor: contradicted' is a false statement.

    A glass box that prints a wrong explanation is worse than a black box.
    """
    assert label_for("has_external_anchor", 1) == "anchored"
    assert label_for("coverage", -1) == "few checks ran"
    assert label_for("qr_total_matches_printed", 1) == "contradicted"


def test_regularisation_keeps_a_separating_feature_finite():
    """A perfectly separating feature must not run its weight to infinity."""
    X = [[1.0], [1.0], [0.0], [0.0]] * 40
    y = [1, 1, 0, 0] * 40
    m = AdditiveModel().fit(X, y, ["sep"])
    assert all(abs(w) < 25 for w in m.weights["sep"].values())


def test_scores_stay_in_range():
    X, y, names = _toy()
    m = AdditiveModel().fit(X, y, names)
    assert all(0.0 <= s <= 1.0 for s in m.score_all(X))

"""A glass-box additive model over the check outcomes.

WHY A GAM, AND WHY NOT A GRADIENT-BOOSTED ENSEMBLE
--------------------------------------------------
The fraud-detection literature is uniformly XGBoost / LightGBM / CatBoost with
*post-hoc* SHAP attribution (see arXiv:2505.10050). Post-hoc SHAP explains a black
box's guess. Here the inputs are already facts -- "the GSTIN check digit failed",
"the signed QR says a different total" -- so an additive model's contribution IS the
explanation, not an approximation of one.

WHY IT IS HAND-ROLLED
---------------------
Every feature takes three values: -1 could not run, 0 passed, 1 contradicted. For a
three-valued feature an Explainable Boosting Machine's shape function degenerates to
a three-entry lookup table. So the model is exactly:

    score = sigmoid( intercept + sum_f  w[f][value_of_f] )

which is what an EBM would learn on this feature space, written out. It trains in
milliseconds, needs no dependency in the shipped package, and the learned weights are
directly readable. InterpretML is a drop-in replacement if a richer shape function is
ever wanted; on three-valued inputs there is nothing richer to learn.

WHAT THE MODEL IS FOR
---------------------
Not detection -- the deterministic cascade already decides FLAGGED / INSUFFICIENT /
CLEARED, and does it without training. The model adds two things the cascade cannot:

  1. a **ranking**, so a reviewer facing 500 flagged documents knows which to open
     first, weighted by how much evidence each failure actually carries;
  2. a **continuous score**, which is what conformal calibration needs to derive a
     threshold with a bounded false-positive rate (see verifier/conformal.py).

A single contradiction from the signed QR is near-conclusive. A lone tax-slab miss is
weak. The cascade treats both as "flagged"; the model learns the difference and shows
its working.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

VALUES = (-1, 0, 1)

# Check features carry check semantics. Two derived features do not, and labelling
# their buckets "contradicted" would put a false statement on the verdict card --
# the exact failure a glass box exists to avoid.
VALUE_LABEL = {-1: "could not run", 0: "passed", 1: "contradicted"}
DERIVED_LABEL = {
    "coverage": {-1: "few checks ran", 0: "some checks ran", 1: "most checks ran"},
    "has_external_anchor": {-1: "no anchor", 0: "no anchor", 1: "anchored"},
}


def label_for(feature: str, value: int) -> str:
    return DERIVED_LABEL.get(feature, VALUE_LABEL)[value]


@dataclass
class AdditiveModel:
    """score = sigmoid(intercept + sum of per-feature, per-value contributions)."""

    feature_names: list[str] = field(default_factory=list)
    # weights[feature][value] -> contribution in log-odds
    weights: dict[str, dict[int, float]] = field(default_factory=dict)
    intercept: float = 0.0

    # ---------------------------------------------------------------- training

    def fit(self, X: list[list[float]], y: list[int], names: list[str],
            epochs: int = 400, lr: float = 0.35, l2: float = 1e-3) -> "AdditiveModel":
        """Logistic regression over one-hot (feature, value) pairs.

        L2 keeps a feature that is perfectly separating on this corpus from running
        its weight to infinity -- a real risk here, because the deterministic checks
        separate cleanly and an unregularised fit would report a confidence the data
        does not support.
        """
        self.feature_names = list(names)
        self.weights = {n: {v: 0.0 for v in VALUES} for n in names}
        self.intercept = 0.0

        rows = [self._bucket(row) for row in X]
        n = len(rows) or 1

        for _ in range(epochs):
            g_int = 0.0
            grads = {name: {v: 0.0 for v in VALUES} for name in names}

            for buckets, target in zip(rows, y):
                err = self._sigmoid(self._logit(buckets)) - target
                g_int += err
                for name, value in buckets:
                    grads[name][value] += err

            self.intercept -= lr * g_int / n
            for name in names:
                for v in VALUES:
                    grad = grads[name][v] / n + l2 * self.weights[name][v]
                    self.weights[name][v] -= lr * grad

        return self

    # --------------------------------------------------------------- inference

    def _bucket(self, row: list[float]) -> list[tuple[str, int]]:
        out = []
        for name, raw in zip(self.feature_names, row):
            # Continuous extras (coverage) are bucketed onto the same 3-way scale
            # so every feature shares one readable vocabulary.
            if raw <= -0.5:
                v = -1
            elif raw >= 0.5:
                v = 1
            else:
                v = 0
            out.append((name, v))
        return out

    def _logit(self, buckets: list[tuple[str, int]]) -> float:
        return self.intercept + sum(self.weights[n][v] for n, v in buckets)

    @staticmethod
    def _sigmoid(z: float) -> float:
        if z >= 0:
            return 1.0 / (1.0 + math.exp(-min(z, 60.0)))
        e = math.exp(max(z, -60.0))
        return e / (1.0 + e)

    def score(self, row: list[float]) -> float:
        return self._sigmoid(self._logit(self._bucket(row)))

    def score_all(self, X: list[list[float]]) -> list[float]:
        return [self.score(r) for r in X]

    # ------------------------------------------------------------- explanation

    def explain(self, row: list[float], top: int = 5) -> list[tuple[str, str, float]]:
        """The contributions behind one score, largest first.

        Returns (feature, what happened, log-odds contribution). This is the verdict
        card: every line is a fact a reviewer can re-check by hand.
        """
        parts = [
            (name, label_for(name, v), self.weights[name][v])
            for name, v in self._bucket(row)
            if abs(self.weights[name][v]) > 1e-6
        ]
        parts.sort(key=lambda p: -abs(p[2]))
        return parts[:top]

    def shape(self, name: str) -> dict[str, float]:
        """The learned shape function for one feature — its whole behaviour."""
        return {label_for(name, v): self.weights[name][v] for v in VALUES}


def auc(scores: list[float], labels: list[int]) -> float:
    """Rank-based AUC (Mann-Whitney), ties handled by averaging ranks."""
    pairs = sorted(zip(scores, labels))
    ranks: list[float] = [0.0] * len(pairs)
    i = 0
    while i < len(pairs):
        j = i
        while j + 1 < len(pairs) and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[k] = avg
        i = j + 1

    pos = sum(1 for _, lab in pairs if lab == 1)
    neg = len(pairs) - pos
    if not pos or not neg:
        return float("nan")

    rank_sum = sum(r for r, (_, lab) in zip(ranks, pairs) if lab == 1)
    return (rank_sum - pos * (pos + 1) / 2) / (pos * neg)

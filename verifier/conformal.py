"""Split-conformal calibration — a false-positive rate you can promise.

Track 02 asks for "honest metrics including false-positive cost". The weak version
of that is to pick a threshold, measure the false-positive rate it happened to give,
and report the number. It describes one run on one dataset and guarantees nothing.

The strong version is to invert it: choose the false-positive rate you can live
with, and derive the threshold that provably achieves it.

Given scores on n calibration documents that are known authentic, set

    tau = the ceil((n+1)(1-alpha))-th smallest calibration score

Then for a genuinely new authentic document, P(score > tau) <= alpha. The guarantee
is **distribution-free** and **finite-sample**: it assumes only that calibration and
test documents are exchangeable, nothing about the model, the score distribution or
the corpus. Miscoverage is bounded before you have seen the test set.

This matters here because DocForge-Bench (arXiv:2603.01433v2) measured the field's
actual failure to be *calibration, not discrimination* -- Pixel-AUC 0.76-0.99 while
Pixel-F1 collapses below 0.05 at a fixed threshold. Models that separate fine are
thresholded wrongly. Deriving the threshold instead of assuming it is the fix.

No dependencies: this is an order statistic.

Reference: Angelopoulos et al., "Conformal Risk Control" (arXiv:2208.02814).
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Calibration:
    """A threshold with a proven bound on its false-positive rate."""

    alpha: float           # the false-positive rate promised
    threshold: float       # flag when score > threshold
    n_calibration: int
    achievable: bool       # False when n is too small to promise this alpha
    empirical_fpr: float   # on the calibration set itself — a sanity check, not the guarantee

    def flags(self, score: float) -> bool:
        return score > self.threshold

    def __str__(self) -> str:
        if not self.achievable:
            return (f"alpha={self.alpha:.3f} NOT ACHIEVABLE with n={self.n_calibration} "
                    f"(needs n >= {math.ceil(1 / self.alpha) - 1})")
        return (f"alpha={self.alpha:.3f} -> threshold {self.threshold:.4f} "
                f"(n={self.n_calibration}, empirical FPR {self.empirical_fpr:.2%})")


def calibrate(authentic_scores: list[float], alpha: float = 0.02) -> Calibration:
    """Derive the threshold that bounds the false-positive rate at `alpha`.

    `authentic_scores` must come from documents held out of training. Reusing
    training documents breaks exchangeability and silently voids the guarantee --
    the same class of mistake as reporting accuracy on the training set.
    """
    if not 0 < alpha < 1:
        raise ValueError(f"alpha must be in (0, 1), got {alpha}")

    scores = sorted(authentic_scores)
    n = len(scores)
    if n == 0:
        return Calibration(alpha, float("inf"), 0, False, 0.0)

    # The finite-sample correction. With n calibration points the smallest
    # achievable alpha is 1/(n+1); below that, no threshold can honour the promise
    # and saying so is the whole point of using this method.
    k = math.ceil((n + 1) * (1 - alpha))
    if k > n:
        return Calibration(alpha, float("inf"), n, False, 0.0)

    threshold = scores[k - 1]
    empirical = sum(1 for s in scores if s > threshold) / n
    return Calibration(alpha, threshold, n, True, empirical)


def sweep(authentic_scores: list[float], alphas=(0.001, 0.005, 0.01, 0.02, 0.05, 0.10)):
    """Thresholds across a range of promised false-positive rates.

    This is the table to show a merchant: pick your tolerance for wrongly accusing
    a real customer, and read off what it costs you.
    """
    return [calibrate(authentic_scores, a) for a in alphas]


def abstention_rate(scores: list[float], calibration: Calibration) -> float:
    """Share of documents that would be flagged at this threshold."""
    if not scores:
        return 0.0
    return sum(1 for s in scores if calibration.flags(s)) / len(scores)

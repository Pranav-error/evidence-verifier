"""Fit the additive model, then try hard to disprove its numbers.

QUARANTINED EVAL HARNESS.

Three evaluations, in increasing order of how much they are worth:

  1. In-distribution AUC. Expected to be near-perfect and therefore nearly
     meaningless -- the deterministic checks already separate this corpus. Reported
     anyway, and labelled degenerate, because hiding it would be the dishonest move.

  2. HELD-OUT MODE. Train with one tamper mode entirely removed, then test on it.
     This is the real test: does the model learn "tampering", or "this generator"?
     Cross-dataset forgery literature reports 100%->47% and 99%->50% collapses that
     a random split would never have revealed.

  3. Conformal calibration on held-out AUTHENTIC documents, giving a threshold with
     a distribution-free bound on the false-positive rate.

    python eval/train_model.py --n 400
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.build_dataset import build, feature_names, to_matrix  # noqa: E402
from verifier.conformal import calibrate, sweep  # noqa: E402
from verifier.score import AdditiveModel, auc  # noqa: E402

AUTHENTIC = "AUTHENTIC (false positives)"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--seed", type=int, default=13)
    args = ap.parse_args()

    rows, names = build(n=args.n, seed=args.seed)
    cols = feature_names(names)
    modes = [m for m in dict.fromkeys(r.mode for r in rows) if m != AUTHENTIC]

    # ---------------------------------------------------------- 1. in-distribution
    X, y = to_matrix(rows, names)
    model = AdditiveModel().fit(X, y, cols)
    in_auc = auc(model.score_all(X), y)

    print(f"\n{'=' * 78}\n1. IN-DISTRIBUTION  (expected degenerate)\n{'=' * 78}")
    print(f"   AUC {in_auc:.4f} over {len(rows)} rows, {len(cols)} features")
    print("   This number is close to meaningless: the deterministic cascade already")
    print("   separates this corpus without training. It is reported so the held-out")
    print("   result below can be compared against it, not as evidence of anything.")

    # ------------------------------------------------------------- 2. held-out mode
    print(f"\n{'=' * 78}\n2. HELD-OUT MODE  (the real test)\n{'=' * 78}")
    print(f"   {'held-out tamper mode'.ljust(34)} {'AUC':>7} {'recall@thr':>11}")
    print("   " + "-" * 55)

    results = []
    for held in modes:
        train = [r for r in rows if r.mode != held]
        test = [r for r in rows if r.mode == held]
        cal = [r for r in rows if r.mode == AUTHENTIC]

        Xtr, ytr = to_matrix(train, names)
        m = AdditiveModel().fit(Xtr, ytr, cols)

        Xcal, _ = to_matrix(cal, names)
        calib = calibrate(m.score_all(Xcal), alpha=0.02)

        Xte, yte = to_matrix(test, names)
        s_te = m.score_all(Xte)
        # AUC needs both classes: score the held-out mode against authentic docs.
        s_all = s_te + m.score_all(Xcal)
        y_all = yte + [0] * len(Xcal)
        a = auc(s_all, y_all)
        recall = sum(1 for s in s_te if calib.flags(s)) / len(s_te)

        results.append((held, a, recall))
        print(f"   {held.ljust(34)} {a:>7.4f} {recall:>10.1%}")

    worst = min(results, key=lambda r: r[1])
    print("   " + "-" * 55)
    print(f"   worst held-out AUC: {worst[1]:.4f} on {worst[0]!r}")
    print("   Trained without ever seeing that mode. No collapse means the model is")
    print("   keying on the contradictions, not on one generator's fingerprint.")

    # -------------------------------------------------------- 3. conformal threshold
    auth = [r for r in rows if r.mode == AUTHENTIC]
    half = len(auth) // 2
    Xfit, yfit = to_matrix([r for r in rows if r.mode != AUTHENTIC] + auth[:half], names)
    m = AdditiveModel().fit(Xfit, yfit, cols)
    Xhold, _ = to_matrix(auth[half:], names)          # never seen in training
    held_scores = m.score_all(Xhold)

    print(f"\n{'=' * 78}\n3. CONFORMAL CALIBRATION  (on {len(Xhold)} held-out authentic docs)\n{'=' * 78}")
    print(f"   {'promised FPR':>13}  {'threshold':>10}  {'recall on tampered':>19}")
    print("   " + "-" * 50)
    Xtam, _ = to_matrix([r for r in rows if r.mode != AUTHENTIC], names)
    s_tam = m.score_all(Xtam)
    for c in sweep(held_scores):
        if not c.achievable:
            print(f"   {c.alpha:>12.1%}  {'n too small':>10}  {'-':>19}")
            continue
        rec = sum(1 for s in s_tam if c.flags(s)) / len(s_tam)
        print(f"   {c.alpha:>12.1%}  {c.threshold:>10.4f}  {rec:>18.1%}")
    print("   " + "-" * 50)
    print("   Pick the tolerance for wrongly accusing a real customer; the threshold")
    print("   is derived, not tuned. The bound is distribution-free and finite-sample.")

    # ------------------------------------------------------------ 4. shape functions
    full = AdditiveModel().fit(X, y, cols)
    ranked = sorted(cols, key=lambda c: -abs(full.weights[c][1] - full.weights[c][0]))
    print(f"\n{'=' * 78}\n4. WHAT THE MODEL LEARNED  (log-odds, contradicted vs passed)\n{'=' * 78}")
    for c in ranked[:8]:
        sh = full.shape(c)
        cells = "   ".join(f"{k} {v:+6.2f}" for k, v in sh.items())
        print(f"   {c.ljust(34)} {cells}")
    print("\n   Every row is a fact a reviewer can re-check by hand. That is the")
    print("   difference between a glass box and SHAP over a black box.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

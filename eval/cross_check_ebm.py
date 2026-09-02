"""Cross-check the hand-rolled GAM against a real Explainable Boosting Machine.

QUARANTINED EVAL HARNESS. Requires `pip install interpret-core scikit-learn`, which
the shipped package deliberately does not.

`verifier/score.py` claims that on three-valued features an EBM's shape function
degenerates to a three-entry lookup, so a hand-rolled additive model captures the
same thing without the dependency. That is a claim, and claims get tested.

This fits both on identical data and compares:
  * AUC, in-distribution and on a held-out tamper mode
  * the ranking of features by importance

Agreement means the dependency-free implementation costs nothing. Disagreement means
the claim in score.py is wrong and should be corrected rather than defended.

    ./.venv/bin/python eval/cross_check_ebm.py --n 300
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.build_dataset import build, feature_names, to_matrix  # noqa: E402
from verifier.score import AdditiveModel, auc  # noqa: E402

AUTHENTIC = "AUTHENTIC (false positives)"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--holdout", default="coherent edit, rebuilt clean")
    args = ap.parse_args()

    try:
        import numpy as np
        from interpret.glassbox import ExplainableBoostingClassifier
    except ImportError:
        print("interpret-core not installed; skipping cross-check.")
        return 0

    rows, names = build(n=args.n)
    cols = feature_names(names)

    X, y = to_matrix(rows, names)
    train = [r for r in rows if r.mode != args.holdout]
    test = [r for r in rows if r.mode in (args.holdout, AUTHENTIC)]
    Xtr, ytr = to_matrix(train, names)
    Xte, yte = to_matrix(test, names)

    ours_full = AdditiveModel().fit(X, y, cols)
    ours_held = AdditiveModel().fit(Xtr, ytr, cols)

    # feature_names must be passed, or term_names_ come back as "feature_0000" and
    # every importance lookup silently returns 0.0 -- which looked like a total
    # ranking disagreement on first run rather than the wiring bug it was.
    ebm_full = ExplainableBoostingClassifier(
        interactions=0, random_state=0, feature_names=cols)
    ebm_full.fit(np.array(X), np.array(y))
    ebm_held = ExplainableBoostingClassifier(
        interactions=0, random_state=0, feature_names=cols)
    ebm_held.fit(np.array(Xtr), np.array(ytr))

    def ebm_scores(m, data):
        return list(m.predict_proba(np.array(data))[:, 1])

    print(f"\n{'=' * 72}\nHAND-ROLLED GAM  vs  InterpretML EBM   (n={args.n}, {len(cols)} features)\n{'=' * 72}")
    print(f"{'evaluation'.ljust(38)} {'ours':>8} {'EBM':>8} {'delta':>8}")
    print("-" * 66)

    a1, b1 = auc(ours_full.score_all(X), y), auc(ebm_scores(ebm_full, X), y)
    print(f"{'in-distribution AUC'.ljust(38)} {a1:>8.4f} {b1:>8.4f} {a1 - b1:>+8.4f}")

    a2, b2 = auc(ours_held.score_all(Xte), yte), auc(ebm_scores(ebm_held, Xte), yte)
    print(f"{('held out: ' + args.holdout)[:38].ljust(38)} {a2:>8.4f} {b2:>8.4f} {a2 - b2:>+8.4f}")
    print("-" * 66)

    ours_rank = sorted(cols, key=lambda c: -abs(ours_full.weights[c][1] - ours_full.weights[c][0]))
    imp = dict(zip(ebm_full.term_names_, ebm_full.term_importances()))
    missing = [c for c in cols if c not in imp]
    if missing:
        raise SystemExit(f"EBM term names do not match columns; {len(missing)} missing "
                         f"(first: {missing[:3]}). Ranking comparison would be meaningless.")
    ebm_rank = sorted(cols, key=lambda c: -imp[c])

    print("\ntop features by importance")
    print(f"{'#':>2}  {'ours'.ljust(34)} {'EBM'.ljust(34)}")
    for i, (o, e) in enumerate(zip(ours_rank[:6], ebm_rank[:6]), 1):
        mark = "  <-- same" if o == e else ""
        print(f"{i:>2}  {o.ljust(34)} {e.ljust(34)}{mark}")

    overlap = len(set(ours_rank[:6]) & set(ebm_rank[:6]))
    print(f"\ntop-6 overlap: {overlap}/6")
    print("\nIf the AUCs and the ranking agree, the dependency-free implementation in")
    print("verifier/score.py costs nothing and the claim in its docstring stands.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

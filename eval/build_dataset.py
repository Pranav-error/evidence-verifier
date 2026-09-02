"""Build the feature matrix for the model layer.

QUARANTINED EVAL HARNESS. Not part of the shipped package.

Each row is one document rendered to real PDF bytes and pushed through the full
L0-L3 cascade. Features are the check outcomes encoded as:

    -1  the check could not run     (its own signal, not an imputed pass)
     0  the check passed
     1  the check contradicted something

Every row also carries its tamper mode, because the generalisation test is
**hold out a mode**, not hold out random rows. Random splits measure whether the
model memorised this generator; mode splits measure whether it learned tampering.
Cross-dataset forgery literature reports 100%->47% and 99%->50% collapses precisely
because the first question was asked and the second was not.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.generate_authentic import generate  # noqa: E402
from eval.pdf_coverage import MODES  # noqa: E402
from verifier import verify  # noqa: E402


@dataclass
class Row:
    features: dict[str, int]
    coverage: float
    anchored: int          # 1 if any external anchor was available
    label: int             # 1 = tampered
    mode: str


def build(n: int = 400, seed: int = 13) -> tuple[list[Row], list[str]]:
    """Return rows plus the ordered check names."""
    invoices = generate(n, seed=seed)
    rows: list[Row] = []

    for label, make, is_tamper in MODES:
        for inv in invoices:
            shown, pdf = make(inv)
            verdict = verify(shown, pdf_bytes=pdf)
            rows.append(Row(
                features=verdict.feature_vector(),
                coverage=verdict.coverage,
                anchored=1 if verdict.anchors_present() else 0,
                label=1 if is_tamper else 0,
                mode=label,
            ))

    names = sorted(rows[0].features)
    return rows, names


def to_matrix(rows, names):
    X = [[float(r.features.get(k, -1)) for k in names] + [r.coverage, float(r.anchored)]
         for r in rows]
    y = [r.label for r in rows]
    return X, y


def feature_names(names):
    return [*names, "coverage", "has_external_anchor"]


if __name__ == "__main__":
    from collections import Counter
    rows, names = build(n=100)
    print(f"{len(rows)} rows, {len(feature_names(names))} features")
    print("labels:", dict(Counter(r.label for r in rows)))
    print("modes:")
    for m in sorted({r.mode for r in rows}):
        print("  ", m)

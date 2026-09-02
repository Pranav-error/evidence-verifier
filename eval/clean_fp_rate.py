"""Clean-document false-positive rate — the highest-information experiment.

Run the verifier against AUTHENTIC documents only. Every FAIL here is a false
accusation, and no amount of downstream calibration rescues a detector whose base
signal misfires on genuine paperwork.

This runs before a single forgery is built. If a check has a high clean-document
FP rate it needs a tolerance band or a NOT_APPLICABLE guard, and it is far cheaper
to learn that now than the night before the video.

Reports per check:
  fp_rate      failures / times the check actually ran
  coverage     times it ran / documents seen  (a check that never runs is dead weight)

    python eval/clean_fp_rate.py --n 500
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.generate_authentic import generate          # noqa: E402
from verifier import verify                           # noqa: E402
from verifier.models import Outcome                   # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=500, help="authentic documents to generate")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--show", type=int, default=3, help="example false positives to print")
    args = ap.parse_args()

    invoices = generate(args.n, seed=args.seed)

    ran: dict[str, int] = defaultdict(int)
    failed: dict[str, int] = defaultdict(int)
    examples: dict[str, list[str]] = defaultdict(list)
    dirty_docs = 0

    for inv in invoices:
        verdict = verify(inv)
        if verdict.failures:
            dirty_docs += 1
        for r in verdict.results:
            if r.outcome is not Outcome.NOT_APPLICABLE:
                ran[r.check] += 1
            if r.failed:
                failed[r.check] += 1
                if len(examples[r.check]) < args.show:
                    examples[r.check].append(f"{inv.source_path}: {r.detail}")

    names = sorted({*ran, *failed})
    width = max((len(n) for n in names), default=10)

    print(f"\nCLEAN-DOCUMENT FALSE-POSITIVE RATE   n={args.n} authentic invoices, seed={args.seed}\n")
    print(f"{'check'.ljust(width)}  {'ran':>6} {'cover':>7} {'fails':>6} {'FP rate':>8}")
    print("-" * (width + 32))

    for name in names:
        r, f = ran[name], failed[name]
        fp = f / r if r else 0.0
        cover = r / args.n
        flag = "  <-- FIX" if fp > 0.01 else ("  (never runs)" if r == 0 else "")
        print(f"{name.ljust(width)}  {r:>6} {cover:>6.1%} {f:>6} {fp:>7.2%}{flag}")

    print("-" * (width + 32))
    doc_fp = dirty_docs / args.n
    print(f"\nDocument-level FP rate: {dirty_docs}/{args.n} = {doc_fp:.2%}")
    print("  (an authentic invoice flagged by ANY check)\n")

    for name in names:
        if examples[name]:
            print(f"  {name}:")
            for e in examples[name]:
                print(f"    {e}")
            print()

    # Non-zero exit if the base signal is unusable, so this can gate CI later.
    if doc_fp > 0.02:
        print(f"FAIL: document-level FP rate {doc_fp:.2%} exceeds the 2% budget.")
        return 1
    print(f"OK: document-level FP rate {doc_fp:.2%} within the 2% budget.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

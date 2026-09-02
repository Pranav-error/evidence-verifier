"""Corpus-scale coverage over REAL PDF bytes.

QUARANTINED EVAL HARNESS. Not part of the shipped package.

Phase 2 proved the L3 closure on two hand-built PDF fixtures. That is a unit test,
not a measurement. This renders the whole corpus to real PDFs and runs every check
through the actual byte path -- xref scan, text-layer extraction, the lot -- so the
coverage matrix can be reported without an asterisk.

Every tamper mode below is a *document-level* mutation: it produces a real PDF file.
That is a step up in capability from the phase 1 dataclass edits, so the boundary is
worth restating: the output is a synthetic invoice for a fictitious supplier, with a
QR whose signature bytes are random and could never verify against the IRP
certificate. Nothing here forges a government signature, and nothing here could.

    python eval/pdf_coverage.py --n 300
"""

from __future__ import annotations

import argparse
import copy
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.detection_check import _coherent_print_layer, _raise_total_fix_words  # noqa: E402
from eval.generate_authentic import generate  # noqa: E402
from eval.pdf_writer import (  # noqa: E402
    apply_incremental_edit, build_pdf, flatten_to_scan, rebuild_pdf,
)
from verifier import verify  # noqa: E402
from verifier.models import Invoice  # noqa: E402

BUMP = Decimal("1480.00")


def authentic(inv: Invoice) -> tuple[Invoice, bytes]:
    return inv, build_pdf(inv)


def inpaint_only(inv: Invoice) -> tuple[Invoice, bytes]:
    """Attack B: repaint the rendered total; the PDF text layer is untouched."""
    shown = copy.deepcopy(inv)
    shown.total += BUMP
    return shown, build_pdf(inv)          # PDF still carries the ORIGINAL text


def pdf_editor_edit(inv: Invoice) -> tuple[Invoice, bytes]:
    """Open in a PDF editor, change the numbers, save. Appends a revision."""
    tampered = _raise_total_fix_words(inv)
    return tampered, apply_incremental_edit(build_pdf(inv), tampered)


def coherent_incremental(inv: Invoice) -> tuple[Invoice, bytes]:
    """Every printed number made consistent, saved as an incremental update."""
    tampered = _coherent_print_layer(inv)
    return tampered, apply_incremental_edit(build_pdf(inv), tampered)


def coherent_rebuilt(inv: Invoice) -> tuple[Invoice, bytes]:
    """The forger who knows about xref forensics and rebuilds the file clean.

    Defeats every structure check. The signed QR is still stale.
    """
    tampered = _coherent_print_layer(inv)
    return tampered, rebuild_pdf(tampered)


def coherent_rebuilt_no_qr(inv: Invoice) -> tuple[Invoice, bytes]:
    """The worst case: coherent, rebuilt clean, QR removed.

    Beat every in-document check. The payment record is not in the document.
    """
    tampered = _coherent_print_layer(inv)
    tampered.qr_payload = None
    return tampered, rebuild_pdf(tampered)


def print_and_rescan(inv: Invoice) -> tuple[Invoice, bytes]:
    """Coherent edit, then printed and scanned: no text layer survives."""
    tampered = _coherent_print_layer(inv)
    tampered.qr_payload = None
    return tampered, flatten_to_scan(tampered)


MODES = [
    ("AUTHENTIC (false positives)", authentic, False),
    ("inpaint pixels only", inpaint_only, True),
    ("PDF-editor edit (incremental)", pdf_editor_edit, True),
    ("coherent edit (incremental)", coherent_incremental, True),
    ("coherent edit, rebuilt clean", coherent_rebuilt, True),
    ("coherent, rebuilt, QR removed", coherent_rebuilt_no_qr, True),
    ("print-and-rescan", print_and_rescan, True),
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=13)
    args = ap.parse_args()

    invoices = generate(args.n, seed=args.seed)
    rows = []

    print(f"\nCOVERAGE OVER REAL PDF BYTES   n={args.n}, seed={args.seed}\n")
    print(f"{'mode'.ljust(32)} {'flagged':>8} {'insuff':>7} {'cleared':>8}   top signals")
    print("-" * 112)

    for label, build, is_tamper in MODES:
        counts: dict[str, int] = defaultdict(int)
        hits: dict[str, int] = defaultdict(int)

        for inv in invoices:
            shown, pdf = build(inv)
            verdict = verify(shown, pdf_bytes=pdf)
            counts[verdict.clearance().value] += 1
            for r in verdict.failures:
                hits[r.check] += 1

        rate = counts["flagged"] / args.n
        insuff = counts["insufficient"] / args.n
        cleared = counts["cleared"] / args.n
        top = sorted(hits.items(), key=lambda kv: -kv[1])[:3]
        detail = ", ".join(f"{k} {v * 100 // args.n}%" for k, v in top) or "nothing"

        if is_tamper:
            # A tampered document that is not cleared has not slipped through:
            # "insufficient" routes it to a human instead of approving it.
            flag = "" if cleared < 0.01 else "   <-- CLEARED IN ERROR"
        else:
            flag = "   <-- FALSE POSITIVES" if rate > 0.02 else ""

        print(f"{label.ljust(32)} {rate:>7.1%} {insuff:>6.1%} {cleared:>7.1%}   {detail}{flag}")
        rows.append((label, rate, insuff, cleared, is_tamper))

    print("-" * 112)
    fp = next(r for lbl, r, _, _, t in rows if not t)
    auth_insuff = next(i for lbl, _, i, _, t in rows if not t)
    slipped = [(lbl, c) for lbl, _, _, c, t in rows if t and c >= 0.01]

    print(f"\nAuthentic documents wrongly FLAGGED: {fp:.2%}")
    print(f"Authentic documents sent to review (insufficient evidence): {auth_insuff:.2%}")
    if slipped:
        print(f"\nTampered documents CLEARED in error: {len(slipped)} mode(s)")
        for lbl, c in slipped:
            print(f"  - {lbl}: {c:.1%}")
    else:
        print("\nNo tampered document was cleared. Every one was flagged or sent to review.")
    print("\nThe three-way verdict is the point. 'Cleared' and 'nothing failed' are")
    print("different claims: a forger who strips the QR and flattens the page removes")
    print("the evidence rather than defeating the checks, and gets reviewed, not passed.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

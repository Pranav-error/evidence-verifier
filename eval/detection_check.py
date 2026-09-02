"""Adversary move-coverage — the artifact that replaces the confusion matrix.

QUARANTINED EVAL HARNESS. Not part of the shipped package.

The edits below are single-field mutations of synthetic invoices, applied only to
measure which layer catches which move. They produce no artifact that could be
passed off as a real document: there is no rendering, no PDF, no image. This is a
test fixture, not a forgery tool.

Each row is a move a forger can make. Each column is a check. The claim under test
is that no move is invisible to every check -- and where one is, that hole gets
printed rather than hidden.

    python eval/detection_check.py --n 300
"""

from __future__ import annotations

import argparse
import copy
import string
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.generate_authentic import generate, to_indian_words   # noqa: E402
from verifier import verify                                     # noqa: E402
from verifier.checks.gstin import compute_check_digit           # noqa: E402
from verifier.models import Invoice                             # noqa: E402

BUMP = Decimal("1480.00")   # a material edit, the kind that pays


def _raise_total(inv: Invoice) -> Invoice:
    """The canonical Attack B: repaint the total box, touch nothing else."""
    out = copy.deepcopy(inv)
    out.total += BUMP
    return out


def _raise_total_fix_words(inv: Invoice) -> Invoice:
    """Forger remembers the amount-in-words footer."""
    out = _raise_total(inv)
    if out.amount_in_words:
        out.amount_in_words = f"Rupees {to_indian_words(out.total)} Only"
    return out


def _raise_total_fix_words_and_tax(inv: Invoice) -> Invoice:
    """Forger also patches a tax line so subtotal + tax = total."""
    out = _raise_total_fix_words(inv)
    if out.igst is not None:
        out.igst += BUMP - (out.rounding or Decimal("0")) * 0
    elif out.cgst is not None and out.sgst is not None:
        half = BUMP / 2
        out.cgst += half
        out.sgst += half
    return out


def _raise_total_fix_everything(inv: Invoice) -> Invoice:
    """Forger raises the subtotal too, keeping the tax rate on its slab.

    This is the coherent forger. If anything still catches it, that is the
    argument for redundancy.
    """
    out = _raise_total_fix_words_and_tax(inv)
    out.subtotal += BUMP
    if out.igst is not None:
        out.igst = out.total - out.subtotal - (out.rounding or Decimal("0"))
    else:
        rest = out.total - out.subtotal - (out.rounding or Decimal("0"))
        half = (rest / 2).quantize(Decimal("0.01"))
        out.cgst, out.sgst = half, rest - half
    return out


def _swap_gstin_random(inv: Invoice) -> Invoice:
    """Invent a plausible-looking GSTIN. 1-in-36 odds of a valid check digit."""
    out = copy.deepcopy(inv)
    if out.supplier_gstin:
        g = list(out.supplier_gstin)
        g[7] = "Q" if g[7] != "Q" else "R"
        out.supplier_gstin = "".join(g)
    return out


def _swap_gstin_valid_checksum(inv: Invoice) -> Invoice:
    """Sophisticated forger recomputes the check digit -- but from another state."""
    out = copy.deepcopy(inv)
    if out.supplier_gstin:
        other = "07" if out.supplier_gstin[:2] != "07" else "29"
        first14 = other + out.supplier_gstin[2:14]
        out.supplier_gstin = first14 + compute_check_digit(first14)
    return out


def _inpaint_pixels_only(inv: Invoice) -> Invoice:
    """Attack B proper: repaint the total in the page image.

    The rendered total changes; the PDF text layer does not, because inpainting
    touches pixels and the text layer is a different object. AIForge-Doc measured
    the best document-specific pixel model at AUC 0.563 on this attack.
    """
    out = copy.deepcopy(inv)
    out.total += BUMP                      # what the eye now reads
    # text_layer_total deliberately left at the original value
    return out


def _coherent_print_layer(inv: Invoice) -> Invoice:
    """The determined forger: every printed number made self-consistent.

    Raises a line item, the subtotal, the tax, the total and the words together,
    keeping the effective rate on its slab. Defeats every L1/L2 arithmetic check
    by construction. Cannot touch the signed QR.
    """
    out = copy.deepcopy(inv)
    if not out.line_items or out.line_items[0].amount is None:
        return inv

    li = out.line_items[0]
    li.amount += BUMP
    li.unit_price = (li.amount / li.quantity).quantize(Decimal("0.01"))
    li.amount = (li.unit_price * li.quantity).quantize(Decimal("0.01"))

    gross = sum((x.stated_or_computed for x in out.line_items), Decimal("0"))
    out.subtotal = (gross - (out.discount or Decimal("0"))).quantize(Decimal("0.01"))

    rate = out.line_items[0].tax_rate or Decimal("18")
    tax = (out.subtotal * rate / Decimal("100")).quantize(Decimal("0.01"))
    if out.igst is not None:
        out.igst = tax
    else:
        half = (tax / 2).quantize(Decimal("0.01"))
        out.cgst, out.sgst = half, tax - half

    out.total = (out.subtotal + tax + (out.rounding or Decimal("0"))).quantize(Decimal("0.01"))
    if out.amount_in_words:
        out.amount_in_words = f"Rupees {to_indian_words(out.total)} Only"
    if out.text_layer_total is not None:
        out.text_layer_total = out.total
    return out


def _coherent_and_strip_qr(inv: Invoice) -> Invoice:
    """The forger who realises the QR betrays them, and deletes it.

    An honest hole: with the QR gone, a fully coherent print layer survives.
    The document is then missing a QR it is legally required to carry, which the
    verdict reports as degraded coverage rather than as a pass.
    """
    out = _coherent_print_layer(inv)
    out.qr_payload = None
    return out


def _edit_line_amount(inv: Invoice) -> Invoice:
    """Inflate one line's printed amount."""
    out = copy.deepcopy(inv)
    if out.line_items and out.line_items[0].amount is not None:
        out.line_items[0].amount += BUMP
    return out


MOVES = [
    ("inpaint pixels only (Attack B)", _inpaint_pixels_only),
    ("raise total only", _raise_total),
    ("raise total, fix words", _raise_total_fix_words),
    ("raise total, fix words + tax", _raise_total_fix_words_and_tax),
    ("raise total, fix everything", _raise_total_fix_everything),
    ("swap GSTIN (naive)", _swap_gstin_random),
    ("swap GSTIN (valid checksum)", _swap_gstin_valid_checksum),
    ("inflate one line amount", _edit_line_amount),
    ("coherent print layer", _coherent_print_layer),
    ("coherent + strip the QR", _coherent_and_strip_qr),
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=11)
    args = ap.parse_args()

    invoices = generate(args.n, seed=args.seed)
    check_names = sorted({r.check for r in verify(invoices[0]).results})

    caught: dict[str, int] = defaultdict(int)
    by_check: dict[tuple[str, str], int] = defaultdict(int)
    applicable: dict[str, int] = defaultdict(int)

    for label, mutate in MOVES:
        for inv in invoices:
            # Only count documents where the move is actually possible.
            tampered = mutate(inv)
            if tampered == inv:
                continue
            applicable[label] += 1
            verdict = verify(tampered)
            if verdict.failures:
                caught[label] += 1
            for r in verdict.failures:
                by_check[(label, r.check)] += 1

    short = {c: c.replace("gstin_valid.", "gst.").replace("_", " ")[:13] for c in check_names}
    width = max(len(m[0]) for m in MOVES) + 2

    print(f"\nADVERSARY MOVE-COVERAGE   n={args.n} invoices per move, seed={args.seed}\n")
    print("move".ljust(width) + "  caught      by")
    print("-" * (width + 60))
    for label, _ in MOVES:
        n = applicable[label]
        if not n:
            print(f"{label.ljust(width)}  (not applicable to this corpus)")
            continue
        rate = caught[label] / n
        hits = sorted(
            ((c, by_check[(label, c)]) for c in check_names if by_check[(label, c)]),
            key=lambda kv: -kv[1],
        )
        detail = ", ".join(f"{short[c]} {v * 100 // n}%" for c, v in hits[:3]) or "NOTHING"
        flag = "" if rate > 0.99 else "   <-- HOLE"
        print(f"{label.ljust(width)}  {rate:>6.1%}      {detail}{flag}")
    print("-" * (width + 60))

    holes = [m for m, _ in MOVES if applicable[m] and caught[m] / applicable[m] <= 0.99]
    if holes:
        print(f"\nUncaught or partially caught moves: {len(holes)}")
        for h in holes:
            print(f"  - {h}: {caught[h]}/{applicable[h]} caught")
        print("\nReport these. A coverage matrix with marked holes beats a clean one nobody believes.")
    else:
        print("\nEvery modelled move caught by at least one check.")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

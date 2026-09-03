"""Randomised adversarial search — does anything get through?

QUARANTINED EVAL HARNESS.

The coverage matrix in docs/10 tests six moves chosen by hand. That is closer to a
design document than an experiment: the same person wrote the attacks and the
checks, so of course they meet.

This searches instead. It composes mutations at random across every field a forger
could touch, at a range of magnitudes, and reports what survives. It will find
combinations nobody sat down and designed, which is the point.

A survivor is a document that is CLEARED — not merely one where no check fired.
"Nothing failed" and "this can be cleared" are different claims, and only the
second is a real escape.

    python eval/adversary.py --trials 3000
"""

from __future__ import annotations

import argparse
import copy
import random
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.generate_authentic import generate, to_indian_words  # noqa: E402
from verifier import verify  # noqa: E402
from verifier.models import Clearance, Invoice  # noqa: E402

# --------------------------------------------------------------------- mutations
# Each returns a description, or None when it cannot apply to this document.


def m_total(inv: Invoice, rng, mag: Decimal):
    if inv.total is None:
        return None
    inv.total += mag
    return f"total +{mag}"


def m_total_and_words(inv: Invoice, rng, mag: Decimal):
    if inv.total is None:
        return None
    inv.total += mag
    if inv.amount_in_words:
        inv.amount_in_words = f"Rupees {to_indian_words(inv.total)} Only"
    return f"total +{mag} & words"


def m_reconcile(inv: Invoice, rng, mag: Decimal):
    """Raise the total and repair the arithmetic behind it."""
    if inv.total is None or inv.subtotal is None:
        return None
    inv.total += mag
    inv.subtotal += mag
    if inv.amount_in_words:
        inv.amount_in_words = f"Rupees {to_indian_words(inv.total)} Only"
    if inv.line_items:
        li = inv.line_items[0]
        if li.amount is not None:
            li.amount += mag
            li.unit_price = (li.amount / li.quantity).quantize(Decimal("0.01"))
            li.amount = (li.unit_price * li.quantity).quantize(Decimal("0.01"))
            inv.subtotal = sum((x.stated_or_computed for x in inv.line_items), Decimal("0"))
            inv.total = (inv.subtotal + (inv.tax_total or Decimal(0)) + inv.cess_total
                         + (inv.other_charges or Decimal(0))
                         - (inv.discount or Decimal(0))
                         + (inv.rounding or Decimal(0)))
    return f"reconciled +{mag}"


def m_transpose_total(inv: Invoice, rng, mag):
    """Swap two digits — a forgery that leaves the magnitude plausible."""
    if inv.total is None:
        return None
    s = str(int(inv.total))
    if len(s) < 3:
        return None
    i = rng.randrange(len(s) - 1)
    if s[i] == s[i + 1]:
        return None
    swapped = s[:i] + s[i + 1] + s[i] + s[i + 2:]
    inv.total = Decimal(swapped) + (inv.total - int(inv.total))
    return "digit transposition"


def m_strip_qr(inv: Invoice, rng, mag):
    if not inv.qr_payload:
        return None
    inv.qr_payload = None
    return "strip QR"


def m_strip_words(inv: Invoice, rng, mag):
    if not inv.amount_in_words:
        return None
    inv.amount_in_words = None
    return "strip words"


def m_strip_payment(inv: Invoice, rng, mag):
    if inv.payment_amount is None:
        return None
    inv.payment_amount = None
    inv.payment_is_full_settlement = None
    return "strip payment link"


def m_partial_flag(inv: Invoice, rng, mag):
    """Claim the payment was partial, to dodge the overclaim comparison."""
    if inv.payment_amount is None:
        return None
    inv.payment_is_full_settlement = False
    return "claim part payment"


def m_date(inv: Invoice, rng, mag):
    if not inv.invoice_date:
        return None
    y, mth, d = inv.invoice_date.split("-")
    inv.invoice_date = f"{y}-{mth}-{max(1, (int(d) % 28) + 1):02d}"
    return "backdate"


def m_invoice_no(inv: Invoice, rng, mag):
    if not inv.invoice_number:
        return None
    inv.invoice_number = inv.invoice_number + "-A"
    return "alter invoice no"


def m_buyer_gstin(inv: Invoice, rng, mag):
    from eval.generate_authentic import make_gstin
    if not inv.buyer_gstin:
        return None
    inv.buyer_gstin = make_gstin(rng, "29")     # a DIFFERENT but VALID GSTIN
    return "swap buyer GSTIN (valid)"


def m_add_line(inv: Invoice, rng, mag):
    from verifier.models import LineItem
    if not inv.line_items:
        return None
    inv.line_items.append(LineItem("phantom", Decimal("1"), Decimal("0"), Decimal("0")))
    return "add phantom line"


def m_drop_line(inv: Invoice, rng, mag):
    if len(inv.line_items) < 2:
        return None
    inv.line_items.pop()
    return "drop a line"


def m_shift_tax(inv: Invoice, rng, mag):
    """Move money between the tax lines, keeping the total fixed."""
    if inv.cgst is None or inv.sgst is None:
        return None
    inv.cgst += mag
    inv.sgst -= mag
    return f"shift {mag} between CGST/SGST"


MUTATIONS = [
    m_total, m_total_and_words, m_reconcile, m_transpose_total,
    m_strip_qr, m_strip_words, m_strip_payment, m_partial_flag,
    m_date, m_invoice_no, m_buyer_gstin, m_add_line, m_drop_line, m_shift_tax,
]
MAGNITUDES = [Decimal(x) for x in ("0.50", "5", "100", "1480", "25000")]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--trials", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=99)
    ap.add_argument("--max-ops", type=int, default=4)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    pool = generate(200, seed=args.seed)

    cleared: Counter[str] = Counter()
    flagged = insufficient = escaped = applied = 0
    examples: list[tuple[str, str]] = []

    for _ in range(args.trials):
        base = rng.choice(pool)
        inv = copy.deepcopy(base)
        ops: list[str] = []
        for _ in range(rng.randint(1, args.max_ops)):
            mut = rng.choice(MUTATIONS)
            mag = rng.choice(MAGNITUDES)
            desc = mut(inv, rng, mag)
            if desc:
                ops.append(desc)
        if not ops:
            continue
        # A mutation that changed nothing observable is not an attack.
        if inv == base:
            continue
        applied += 1

        v = verify(inv)
        c = v.clearance()
        if c is Clearance.FLAGGED:
            flagged += 1
        elif c is Clearance.INSUFFICIENT:
            insufficient += 1
        else:
            escaped += 1
            key = " + ".join(sorted(set(ops)))
            cleared[key] += 1
            if len(examples) < 6:
                examples.append((key, f"total {base.total} -> {inv.total}"))

    print(f"\nADVERSARIAL SEARCH   {applied} tampered documents, "
          f"{len(MUTATIONS)} mutation types, up to {args.max_ops} composed\n")
    print(f"  flagged                {flagged:>6}  ({flagged/applied:.1%})")
    print(f"  insufficient (review)  {insufficient:>6}  ({insufficient/applied:.1%})")
    print(f"  CLEARED  (escaped)     {escaped:>6}  ({escaped/applied:.1%})")

    if cleared:
        print(f"\n  {escaped} escapes across {len(cleared)} distinct strategies:")
        for combo, n in cleared.most_common(12):
            print(f"    {n:>5}  {combo}")
        print("\n  examples:")
        for combo, detail in examples:
            print(f"    {combo}  |  {detail}")
    else:
        print("\n  Nothing was cleared.")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Arithmetic reconciliation — L2, the dominant forensic signal.

GPT4o-Receipt (arXiv:2603.11442v2) found arithmetic errors in 97.2% of AI-generated
receipts, and showed humans cannot perceive them. This is not the cheap tier; it is
the tier.

Tolerance is the entire false-positive story here. Genuine invoices routinely miss
an exact sum by a rupee or two: per-line GST rounding, a rounding-off line, discount
applied before or after tax. A check with zero tolerance fires on legitimate documents
constantly and the detector becomes worthless.

So every comparison runs against an explicit tolerance, and the tolerance is a
parameter you can sweep against authentic documents (see eval/clean_fp_rate.py).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from ..models import CheckResult, Invoice, Outcome

# Absolute rupee tolerance. One rupee absorbs ordinary per-line rounding without
# admitting a material edit -- forgeries move hundreds or thousands, not paise.
DEFAULT_TOLERANCE = Decimal("1.00")


def _close(a: Decimal, b: Decimal, tol: Decimal) -> bool:
    return abs(a - b) <= tol


def check_line_items_sum_to_subtotal(
    invoice: Invoice, tolerance: Decimal = DEFAULT_TOLERANCE
) -> CheckResult:
    name = "line_items_sum_to_subtotal"
    enc = ("printed", "arithmetic")

    if not invoice.line_items:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no line items parsed", enc)
    if invoice.subtotal is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no subtotal printed", enc)

    computed = sum((li.stated_or_computed for li in invoice.line_items), Decimal("0"))
    if invoice.discount:
        computed -= invoice.discount

    if _close(computed, invoice.subtotal, tolerance):
        return CheckResult(name, Outcome.PASS, f"{len(invoice.line_items)} items sum to {invoice.subtotal}", enc)

    return CheckResult(
        name, Outcome.FAIL,
        f"items sum to {computed}, subtotal printed as {invoice.subtotal} "
        f"(off by {abs(computed - invoice.subtotal)})",
        enc,
    )


def check_line_amounts_match_quantity_times_price(
    invoice: Invoice, tolerance: Decimal = DEFAULT_TOLERANCE
) -> CheckResult:
    """Each printed line total must equal quantity x unit price."""
    name = "line_amounts_internally_consistent"
    enc = ("printed", "arithmetic")

    checkable = [li for li in invoice.line_items if li.amount is not None and li.unit_price]
    if not checkable:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no line has both a stated amount and a unit price", enc)

    bad = [
        (i, li) for i, li in enumerate(checkable)
        if not _close(li.computed_amount, li.amount, tolerance)
    ]
    if not bad:
        return CheckResult(name, Outcome.PASS, f"{len(checkable)} lines consistent", enc)

    i, li = bad[0]
    return CheckResult(
        name, Outcome.FAIL,
        f"line {i + 1} ({li.description[:30]!r}): {li.quantity} x {li.unit_price} "
        f"= {li.computed_amount}, printed {li.amount}" + (f"; {len(bad) - 1} more" if len(bad) > 1 else ""),
        enc,
    )


def check_tax_reconciles(
    invoice: Invoice, tolerance: Decimal = DEFAULT_TOLERANCE
) -> CheckResult:
    """subtotal + tax (- discount + rounding) must equal the stated total."""
    name = "tax_reconciles_to_total"
    enc = ("printed", "arithmetic")

    if invoice.subtotal is None or invoice.total is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "subtotal or total absent", enc)

    tax = invoice.tax_total
    if tax is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no tax lines printed", enc)

    computed = invoice.subtotal + tax
    if invoice.rounding:
        computed += invoice.rounding

    if _close(computed, invoice.total, tolerance):
        return CheckResult(name, Outcome.PASS, f"{invoice.subtotal} + {tax} = {invoice.total}", enc)

    return CheckResult(
        name, Outcome.FAIL,
        f"{invoice.subtotal} + {tax} = {computed}, total printed as {invoice.total} "
        f"(off by {abs(computed - invoice.total)})",
        enc,
    )


def check_cgst_sgst_split_even(
    invoice: Invoice, tolerance: Decimal = DEFAULT_TOLERANCE
) -> CheckResult:
    """For intra-state supply CGST and SGST are equal halves, by law.

    A forger raising the total often adjusts one tax line and not the other.
    """
    name = "cgst_sgst_split_even"
    enc = ("printed", "arithmetic")

    if invoice.cgst is None or invoice.sgst is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "not an intra-state CGST/SGST invoice", enc)

    if _close(invoice.cgst, invoice.sgst, tolerance):
        return CheckResult(name, Outcome.PASS, f"CGST = SGST = {invoice.cgst}", enc)

    return CheckResult(
        name, Outcome.FAIL,
        f"CGST {invoice.cgst} != SGST {invoice.sgst}", enc,
    )


def check_tax_rate_plausible(
    invoice: Invoice, tolerance: Decimal = Decimal("0.6")
) -> CheckResult:
    """Effective tax rate must land on a real GST slab: 0, 0.25, 3, 5, 12, 18, 28."""
    name = "tax_rate_on_a_real_slab"
    enc = ("printed", "arithmetic")

    tax = invoice.tax_total
    if tax is None or invoice.subtotal is None or invoice.subtotal == 0:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "tax or subtotal absent", enc)

    rate = (tax / invoice.subtotal) * Decimal("100")
    slabs = [Decimal(s) for s in ("0", "0.25", "3", "5", "12", "18", "28")]
    nearest = min(slabs, key=lambda s: abs(s - rate))

    if abs(nearest - rate) <= tolerance:
        return CheckResult(name, Outcome.PASS, f"effective rate {rate:.2f}% ≈ {nearest}% slab", enc)

    return CheckResult(
        name, Outcome.FAIL,
        f"effective rate {rate:.2f}% is not near any GST slab (nearest {nearest}%)", enc,
    )


def check_date_weekday_consistent(invoice: Invoice) -> CheckResult:
    """If the document prints a weekday, it must match the printed date."""
    name = "date_weekday_consistent"
    enc = ("printed",)

    if not invoice.invoice_date or not invoice.stated_weekday:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "date or weekday absent", enc)

    try:
        parsed = date.fromisoformat(invoice.invoice_date)
    except ValueError:
        return CheckResult(name, Outcome.NOT_APPLICABLE, f"unparseable date {invoice.invoice_date!r}", enc)

    actual = parsed.strftime("%A").lower()
    if invoice.stated_weekday.strip().lower().startswith(actual[:3]):
        return CheckResult(name, Outcome.PASS, f"{invoice.invoice_date} is a {actual.title()}", enc)

    return CheckResult(
        name, Outcome.FAIL,
        f"{invoice.invoice_date} is a {actual.title()}, document says {invoice.stated_weekday}", enc,
    )


CHECKS = (
    check_line_items_sum_to_subtotal,
    check_line_amounts_match_quantity_times_price,
    check_tax_reconciles,
    check_cgst_sgst_split_even,
    check_tax_rate_plausible,
    check_date_weekday_consistent,
)

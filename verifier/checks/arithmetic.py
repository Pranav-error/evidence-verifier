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

    # The invoice-level discount is deliberately NOT subtracted here. Verified
    # against a real GSTN payload carrying both a line discount and an
    # invoice-level one: ValDtls.AssVal equals the plain sum of line AssAmt, and
    # ValDtls.Discount is applied AFTER tax, on the way to TotInvVal.
    #
    #     sum(AssAmt) 4596.56 == AssVal 4596.56
    #     AssVal + tax - Discount = 5875.00 == TotInvVal
    #
    # Subtracting it here made a legitimate invoice look 10 rupees short. Real
    # documents decide where a term belongs; a plausible guess does not.
    computed = sum((li.stated_or_computed for li in invoice.line_items), Decimal("0"))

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
    """Each line's taxable value must equal quantity x price, less its discount.

    The discount term is not optional politeness: on a real GSTN debit note,
    AssAmt is 3100 against qty x price of 3200 because a 100 rupee line discount
    sits between them.
    """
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
    disc = f" - {li.discount} discount" if li.discount else ""
    return CheckResult(
        name, Outcome.FAIL,
        f"line {i + 1} ({li.description[:30]!r}): {li.quantity} x {li.unit_price}{disc} "
        f"= {li.computed_amount}, printed {li.amount}" + (f"; {len(bad) - 1} more" if len(bad) > 1 else ""),
        enc,
    )


def _other_charges(invoice: Invoice) -> Decimal:
    """Freight, insurance, packing — invoice level plus any per line.

    Real GSTN invoices carry OthChrg at both levels, and it sits between the
    taxable value and the grand total. Omitting it made a legitimate debit note
    look 400 rupees short.
    """
    total = invoice.other_charges or Decimal("0")
    return total + sum((li.other_charges or Decimal("0") for li in invoice.line_items),
                       Decimal("0"))


def check_tax_reconciles(
    invoice: Invoice, tolerance: Decimal = DEFAULT_TOLERANCE
) -> CheckResult:
    """subtotal + tax + other charges (- discount + rounding) = stated total."""
    name = "tax_reconciles_to_total"
    enc = ("printed", "arithmetic")

    if invoice.subtotal is None or invoice.total is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "subtotal or total absent", enc)

    tax = invoice.tax_total
    if tax is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no tax lines printed", enc)

    charges = _other_charges(invoice)
    cess = invoice.cess_total
    # Invoice-level discount applies after tax — see check_line_items_sum_to_subtotal.
    computed = (invoice.subtotal + tax + cess + charges
                - (invoice.discount or Decimal("0")))
    if invoice.rounding:
        computed += invoice.rounding

    if _close(computed, invoice.total, tolerance):
        detail = f"{invoice.subtotal} + tax {tax}"
        if cess:
            detail += f" + cess {cess}"
        if charges:
            detail += f" + charges {charges}"
        if invoice.discount:
            detail += f" - discount {invoice.discount}"
        return CheckResult(name, Outcome.PASS, f"{detail} = {invoice.total}", enc)

    return CheckResult(
        name, Outcome.FAIL,
        f"{invoice.subtotal} + tax {tax}"
        + (f" + cess {cess}" if cess else "")
        + (f" + charges {charges}" if charges else "")
        + (f" - discount {invoice.discount}" if invoice.discount else "")
        + f" = {computed}, total printed as {invoice.total} "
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


SLABS = tuple(Decimal(s) for s in ("0", "0.25", "3", "5", "12", "18", "28"))


def _near_slab(rate: Decimal, tolerance: Decimal) -> bool:
    return any(abs(slab - rate) <= tolerance for slab in SLABS)


def check_tax_rate_plausible(
    invoice: Invoice, tolerance: Decimal = Decimal("0.6")
) -> CheckResult:
    """Effective tax rate must land on a real Indian GST slab.

    JURISDICTION GATE. The slabs 0 / 0.25 / 3 / 5 / 12 / 18 / 28 are Indian GST.
    Saudi VAT is 15%, UAE VAT is 5%, and rates elsewhere differ again. Running
    this check on a non-Indian invoice flags it for having its own country's tax
    rate -- which happened, on a legitimate Saudi SAR invoice at 15%.

    So the check runs only when the document identifies itself as Indian GST by
    carrying a supplier GSTIN. Absent that, the slabs are not the right yardstick
    and the honest answer is NOT_APPLICABLE.
    """
    name = "tax_rate_on_a_real_slab"
    enc = ("printed", "arithmetic")

    tax = invoice.tax_total
    if tax is None or invoice.subtotal is None or invoice.subtotal == 0:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "tax or subtotal absent", enc)
    if not invoice.supplier_gstin:
        return CheckResult(
            name, Outcome.NOT_APPLICABLE,
            "no supplier GSTIN — not identifiable as an Indian GST invoice, so the "
            "GST slabs are not the right yardstick", enc,
        )

    # MIXED-RATE INVOICES. A real invoice routinely carries goods at several
    # slabs -- a projector at 28% beside cables and installation at 18%. The
    # blended effective rate then lands between the slabs and matches none of
    # them. Measured on a real supplier invoice (VMINFOTECH, 198/GST/2022-23):
    # 74,400 taxable across 28% and 18% gives 25.53%, which this check flagged
    # while every other check passed.
    #
    # A blend of two slabs can produce any rate between them, so the aggregate
    # carries no signal once rates differ. Judge each line instead.
    rates = {li.tax_rate for li in invoice.line_items if li.tax_rate is not None}
    if len(rates) > 1:
        off = sorted(r for r in rates if not _near_slab(r, tolerance))
        if off:
            return CheckResult(
                name, Outcome.FAIL,
                f"line-level rate(s) {', '.join(f'{r}%' for r in off)} are not GST slabs", enc,
            )
        return CheckResult(
            name, Outcome.PASS,
            f"mixed-rate invoice; every line rate is a real slab "
            f"({', '.join(f'{r}%' for r in sorted(rates))})", enc,
        )

    # Cess is excluded: it is levied on top of GST at rates unrelated to the GST
    # slabs, so folding it in would push the effective rate off every slab and
    # flag legitimate cess-bearing invoices (tobacco, coal, motor vehicles).
    rate = (tax / invoice.subtotal) * Decimal("100")
    nearest = min(SLABS, key=lambda s: abs(s - rate))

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


def check_tax_charged_requires_gstin(invoice: Invoice) -> CheckResult:
    """Tax cannot be collected by a supplier with no registration number.

    Under the current Indian regime, Rule 46 of the CGST Rules requires the
    supplier's GSTIN on a tax invoice, and only a registered person may collect
    GST at all. Tax on the face of a document with no registration number behind
    it is an anomaly.

    THE PRINCIPLE IS COURT-CITED; THE STATUTE IS NOT ITS SOURCE.
    In CBI v. M/s Dwarkadhish Spinners Ltd. (Delhi District Court, CC 266/19), a
    witness identified exactly this discrepancy on the forged invoice
    Ex.PW8/A (D-4; page-272), verbatim:

        "although it was claimed in the invoice that CGST was charged on the
         sale of machinery but the invoice did not contain the GST number of
         M/s AMBA Traders"

    But that invoice is dated **03.10.2002**, and GST did not exist in India until
    1 July 2017 — so the testimony, given decades later, uses modern terminology
    for a pre-GST document. The case therefore supports the PRINCIPLE that tax
    charged without a registration number is a forgery indicator; it cannot be
    authority for Rule 46, which post-dates it by fifteen years. Recorded because
    a glass-box tool that prints a wrong legal basis in its verdict is worse than
    one that prints none.

    SOFT, deliberately. A missing GSTIN is also what OCR damage looks like: this
    project measured a real e-way bill whose GSTIN was mangled by a scanner, and
    the design refuses to convert an extraction failure into an accusation.
    """
    name = "tax_charged_requires_gstin"
    enc = ("printed",)

    tax = invoice.tax_total
    if tax is None or tax == 0:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no tax charged", enc, "soft")
    # JURISDICTION GATE. Rule 46 is Indian law. Without evidence the document
    # claims the Indian GST regime, "no GSTIN" is the expected state of a
    # perfectly ordinary UAE or Saudi invoice — measured on a real corpus, where
    # this check quoted the CGST Rules at a Dubai VAT invoice before the gate
    # existed. Same lesson as the GST-slab check.
    if invoice.tax_regime != "IN-GST" and invoice.cgst is None and invoice.sgst is None:
        return CheckResult(
            name, Outcome.NOT_APPLICABLE,
            "not identifiable as an Indian GST invoice — Rule 46 does not apply",
            enc, "soft")
    if invoice.supplier_gstin:
        return CheckResult(name, Outcome.PASS,
                           f"tax of {tax} charged against GSTIN {invoice.supplier_gstin}",
                           enc, "soft")

    return CheckResult(
        name, Outcome.FAIL,
        f"tax of {tax} is charged but the document carries no supplier GSTIN — "
        f"only a registered person may collect GST",
        enc, "soft",
    )


CHECKS = (
    check_tax_charged_requires_gstin,
    check_line_items_sum_to_subtotal,
    check_line_amounts_match_quantity_times_price,
    check_tax_reconciles,
    check_cgst_sgst_split_even,
    check_tax_rate_plausible,
    check_date_weekday_consistent,
)

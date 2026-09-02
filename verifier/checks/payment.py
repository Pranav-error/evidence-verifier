"""Cross-document verification against the payment record.

The external anchor for every document that has no signed QR.

A GST e-invoice carries a government signature; a B2C receipt, a delivery note or
a screenshot does not. For those, internal consistency is all the document itself
offers -- and a careful forger makes internal consistency hold. Measured: a
coherent rebuild with the QR removed was cleared 500/500 by every in-document
check. It is not a bug. There is genuinely no evidence inside such a document.

The evidence lives outside it. In the dispute-evidence setting the invoice is
attached to a Razorpay payment with a real captured amount, and the forger does not
control that record. Inflating a receipt from 4,720 to 6,200 to support a dispute
contradicts the payment it claims to document.

This is the layer that makes QR-less documents checkable, and it is available in
exactly the place the product runs -- `dispute.payment_id` on the Disputes API.
"""

from __future__ import annotations

from decimal import Decimal

from ..models import CheckResult, Invoice, Outcome

ENC = ("printed", "payment_record")

# A first attempt compared the total against the captured amount whenever both were
# present, and produced a 7.75% FALSE-POSITIVE rate on authentic documents. The cause
# was ordinary commerce: a part payment legitimately makes the invoice total exceed
# the amount captured, and the document cannot say which it is.
#
# So the comparison runs only when the payment is KNOWN to fully settle the invoice.
# Unknown stays unknown. This is the same discipline that produced the 0% rate at
# every other layer: never accuse on ambiguity, even at the cost of coverage.
TOLERANCE = Decimal("1")


def check_total_matches_payment(invoice: Invoice) -> CheckResult:
    name = "total_matches_payment_record"

    if invoice.payment_amount is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no linked payment record", ENC)
    if invoice.total is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no printed total", ENC)
    if invoice.payment_is_full_settlement is not True:
        return CheckResult(
            name, Outcome.NOT_APPLICABLE,
            "payment not known to fully settle this invoice — a part payment "
            "legitimately exceeds nothing, and guessing here accuses honest merchants",
            ENC,
        )

    excess = invoice.total - invoice.payment_amount
    if abs(excess) <= TOLERANCE:
        return CheckResult(
            name, Outcome.PASS,
            f"document total {invoice.total} matches captured payment "
            f"{invoice.payment_amount}", ENC,
        )

    if excess > 0:
        return CheckResult(
            name, Outcome.FAIL,
            f"document claims {invoice.total} but payment "
            f"{invoice.payment_id or '<linked>'} settled only {invoice.payment_amount} "
            f"— overclaim of {excess}",
            ENC,
        )

    return CheckResult(
        name, Outcome.FAIL,
        f"payment {invoice.payment_id or '<linked>'} settled {invoice.payment_amount} "
        f"against a document total of only {invoice.total}",
        ENC,
    )


CHECKS = (check_total_matches_payment,)

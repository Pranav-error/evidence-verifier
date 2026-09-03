"""Load an invoice from a generic (non-GSTN) supplier-invoice schema.

WHY THIS EXISTS, AND THE LESSON IN IT
-------------------------------------
"Discount" does not mean the same thing in two invoice formats, and assuming it
does produces false positives on legitimate documents.

    GSTN e-invoice     ValDtls.AssVal is already net of line discounts, and
                       ValDtls.Discount is an invoice-level discount applied
                       AFTER tax, on the way to TotInvVal.

    This schema        `subtotal` is always net of line discounts. The top-level
                       `discount` is sometimes the SAME money reported again
                       (already netted, informational) and sometimes a genuine
                       invoice-level discount that must be subtracted.

Blindly subtracting the top-level discount reconciles the second case and breaks
the first by exactly twice the discount. The distinguishing rule is attribution:

    if sum(line discounts) == invoice discount  ->  already netted, informational
    otherwise                                   ->  a real invoice-level discount

That rule is not invented here; it is what the corpus's own notes describe:
"Subtotal is net of line discounts" versus "invoice-level discount applied after
line totals".

A checker with one hardcoded convention is a checker that fires on any format it
was not written against. Each loader owns its format's semantics and produces a
canonical Invoice where the identity holds.
"""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation

from .models import Invoice, LineItem


def _dec(value) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def from_payload(payload: dict) -> Invoice:
    lines: list[LineItem] = []
    for raw in payload.get("lines", []) or []:
        lines.append(LineItem(
            description=str(raw.get("description") or "")[:80],
            quantity=_dec(raw.get("quantity")) or Decimal("1"),
            unit_price=_dec(raw.get("unitPrice")) or Decimal("0"),
            amount=_dec(raw.get("lineTotal")),
            discount=_dec(raw.get("discount")),
        ))

    stated = _dec(payload.get("discount")) or Decimal("0")
    line_total = sum((li.discount or Decimal("0") for li in lines), Decimal("0"))
    # Informational restatement of line discounts -> not subtracted again.
    invoice_discount = None if stated == line_total else stated - line_total

    freight = _dec(payload.get("freight")) or Decimal("0")
    duty = _dec(payload.get("duty")) or Decimal("0")
    charges = freight + duty

    tax = _dec(payload.get("tax"))

    return Invoice(
        invoice_number=str(payload.get("invoiceNumber")) if payload.get("invoiceNumber") else None,
        invoice_date=payload.get("invoiceDate") or None,
        line_items=lines,
        subtotal=_dec(payload.get("subtotal")),
        # A single VAT/tax line carried as igst so tax_total sees it. `tax_regime`
        # is deliberately left None: this schema covers UAE, Saudi and Kuwait
        # invoices, and a check that cites Indian law must not fire on them just
        # because the amount landed in a field named after an Indian tax.
        igst=tax if tax else None,
        other_charges=charges if charges else None,
        discount=invoice_discount if invoice_discount else None,
        total=_dec(payload.get("total")),
    )


def from_file(path: str) -> Invoice:
    with open(path) as fh:
        return from_payload(json.load(fh))

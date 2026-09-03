"""Load an invoice from the official GSTN e-invoice JSON schema.

This is the format a supplier's ERP actually submits to the Invoice Registration
Portal — `DocDtls`, `SellerDtls`, `BuyerDtls`, `ItemList`, `ValDtls`. Reading it
directly means the verifier is exercised against real commercial documents rather
than against a shape this project invented.

Field names follow the GSTN schema v1.1. Everything is optional: a payload missing
a section yields None, which downstream becomes NOT_APPLICABLE rather than an
accusation.
"""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation

from .models import Invoice, LineItem

# An unregistered buyer is recorded as the literal "URP", not a GSTIN. Treating it
# as one would fail the check digit and accuse every legitimate export invoice.
UNREGISTERED = {"URP", "urp"}


def _dec(value) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _iso(dmy: str | None) -> str | None:
    """GSTN dates are DD/MM/YYYY."""
    if not dmy:
        return None
    parts = str(dmy).strip().split("/")
    if len(parts) != 3:
        return None
    d, m, y = parts
    return f"{y}-{m.zfill(2)}-{d.zfill(2)}"


def _gstin(section: dict) -> str | None:
    value = (section or {}).get("Gstin")
    if not value or str(value).strip() in UNREGISTERED:
        return None
    return str(value).strip().upper()


def from_payload(payload: dict) -> Invoice:
    """Build an Invoice from a parsed GSTN e-invoice JSON payload."""
    doc = payload.get("DocDtls", {}) or {}
    seller = payload.get("SellerDtls", {}) or {}
    buyer = payload.get("BuyerDtls", {}) or {}
    val = payload.get("ValDtls", {}) or {}

    items: list[LineItem] = []
    for raw in payload.get("ItemList", []) or []:
        qty = _dec(raw.get("Qty")) or Decimal("1")
        price = _dec(raw.get("UnitPrice")) or Decimal("0")
        # AssAmt is the taxable value AFTER any line discount, which is what the
        # subtotal is built from. TotAmt is before discount.
        amount = _dec(raw.get("AssAmt"))
        if amount is None:
            amount = _dec(raw.get("TotAmt"))
        items.append(LineItem(
            description=str(raw.get("PrdDesc") or "")[:80],
            quantity=qty,
            unit_price=price,
            amount=amount,
            hsn=str(raw.get("HsnCd")) if raw.get("HsnCd") is not None else None,
            tax_rate=_dec(raw.get("GstRt")),
            discount=_dec(raw.get("Discount")),
            other_charges=_dec(raw.get("OthChrg")),
        ))

    def nonzero(key):
        v = _dec(val.get(key))
        return v if v not in (None, Decimal("0")) else None

    return Invoice(
        supplier_gstin=_gstin(seller),
        buyer_gstin=_gstin(buyer),
        invoice_number=str(doc.get("No")) if doc.get("No") else None,
        invoice_date=_iso(doc.get("Dt")),
        supplier_state_code=str(seller.get("Stcd")) if seller.get("Stcd") else None,
        line_items=items,
        subtotal=_dec(val.get("AssVal")),
        cgst=nonzero("CgstVal"),
        sgst=nonzero("SgstVal"),
        igst=nonzero("IgstVal"),
        cess=nonzero("CesVal"),
        state_cess=nonzero("StCesVal"),
        discount=nonzero("Discount"),
        other_charges=nonzero("OthChrg"),
        rounding=nonzero("RndOffAmt"),
        total=_dec(val.get("TotInvVal")),
        tax_regime="IN-GST",
    )


def from_json(text: str) -> Invoice:
    return from_payload(json.loads(text))


def from_file(path: str) -> Invoice:
    with open(path) as fh:
        return from_payload(json.load(fh))

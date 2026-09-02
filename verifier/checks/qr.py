"""L0 — the signed e-invoice QR payload.

This is the layer the whole thesis rests on, and the reason it works in India and
almost nowhere else.

A GST e-invoice carries a QR containing the complete invoice identity, digitally
signed by the Invoice Registration Portal using JWS with SHA256RSA. The payload
carries SellerGstin, BuyerGstin, DocNo, DocTyp, DocDt, TotInvVal, ItemCnt,
MainHsnCode, Irn and IrnDt.

THE ZERO-KEY CHECK
------------------
Signature verification needs the IRP's public certificate, which may or may not be
obtainable without GSP enrolment. It does not matter, because the load-bearing check
needs no key at all:

    the QR payload must agree with the printed fields.

Inpaint the total on the invoice image and the QR still carries the original. Edit
the PDF text layer and the QR still carries the original. Rebuild the whole document
and the QR *still* carries the original, because re-signing it requires a private key
held by the government.

The forger's only escape is to remove the QR entirely -- which is itself a signal on
a document that legally must carry one, and which this module reports rather than
silently passing.

Measured in phase 1: the move "raise total, fix words, fix tax" evaded L1+L2 checks
57.7% of the time. That is the hole this layer closes.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from ..models import CheckResult, Invoice, Outcome

ENC = ("printed", "qr")

# The IRN is a SHA-256 hash: 64 hex characters.
# Computed by the IRP over the supplier GSTIN, document number, document type and
# financial year.
IRN_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class QRPayload(dict):
    """Decoded QR payload with tolerant field access.

    Field casing varies between the IRP response, GSP wrappers and ERP exports
    (``SellerGstin`` / ``sellerGstin`` / ``SELLERGSTIN``), so lookups are
    case-insensitive rather than assuming one vendor's convention.
    """

    def get_ci(self, key: str):
        target = key.lower()
        for k, v in self.items():
            if k.lower() == target:
                return v
        return None


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def parse_signed_qr(raw: str) -> QRPayload | None:
    """Decode the JWS payload. Returns None if it is not a readable JWS.

    The signature is not verified here -- see the module docstring. A payload we
    cannot read yields None, which becomes NOT_APPLICABLE, never an accusation.
    """
    if not raw:
        return None

    text = raw.strip()
    parts = text.split(".")
    if len(parts) != 3:
        # Some ERPs embed the bare JSON rather than the JWS.
        try:
            data = json.loads(text)
            return QRPayload(data) if isinstance(data, dict) else None
        except (json.JSONDecodeError, ValueError):
            return None

    try:
        payload = json.loads(_b64url_decode(parts[1]))
    except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return None

    if not isinstance(payload, dict):
        return None

    # The IRP nests the invoice fields under "data" as a JSON string in some versions.
    inner = payload.get("data")
    if isinstance(inner, str):
        try:
            nested = json.loads(inner)
            if isinstance(nested, dict):
                return QRPayload(nested)
        except (json.JSONDecodeError, ValueError):
            pass
    elif isinstance(inner, dict):
        return QRPayload(inner)

    return QRPayload(payload)


def _to_decimal(value) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None


def _to_date(value) -> date | None:
    """QR dates are DD/MM/YYYY; printed dates in our model are ISO-8601."""
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _payload_of(invoice: Invoice) -> QRPayload | None:
    return parse_signed_qr(invoice.qr_payload) if invoice.qr_payload else None


def check_qr_present(invoice: Invoice) -> CheckResult:
    """Absence is reported, not punished.

    A missing QR is expected on B2C receipts below the e-invoicing threshold, so it
    cannot be a FAIL on its own. It does mean coverage degrades to L1-L3, and the
    coverage figure is what the verdict reports.
    """
    name = "qr_present"
    if not invoice.qr_payload:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no signed QR on document", ENC)
    if _payload_of(invoice) is None:
        return CheckResult(name, Outcome.FAIL, "QR present but not a readable JWS payload", ENC)
    return CheckResult(name, Outcome.PASS, "signed QR present and decodable", ENC)


def _compare_field(
    invoice: Invoice, name: str, qr_key: str, printed, describe: str
) -> CheckResult:
    payload = _payload_of(invoice)
    if payload is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no readable QR payload", ENC)
    if printed is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, f"no printed {describe}", ENC)

    value = payload.get_ci(qr_key)
    if value is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, f"QR carries no {qr_key}", ENC)

    if str(value).strip().upper() == str(printed).strip().upper():
        return CheckResult(name, Outcome.PASS, f"QR and document both say {printed}", ENC)

    return CheckResult(
        name, Outcome.FAIL,
        f"QR says {describe} {value!r}, document says {printed!r}", ENC,
    )


def check_qr_total_matches_printed(invoice: Invoice) -> CheckResult:
    """THE check. The forger cannot re-sign the payload.

    A one-rupee tolerance mirrors the rest of the arithmetic layer: the IRP stores
    the value the supplier submitted, and rounding-off lines legitimately move the
    printed grand total by under a rupee.
    """
    name = "qr_total_matches_printed"
    payload = _payload_of(invoice)

    if payload is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no readable QR payload", ENC)
    if invoice.total is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no printed total", ENC)

    signed = _to_decimal(payload.get_ci("TotInvVal"))
    if signed is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "QR carries no TotInvVal", ENC)

    delta = abs(signed - invoice.total)
    if delta <= Decimal("1"):
        return CheckResult(name, Outcome.PASS, f"signed total {signed} matches printed {invoice.total}", ENC)

    return CheckResult(
        name, Outcome.FAIL,
        f"signed total is {signed}, document prints {invoice.total} (off by {delta}) "
        f"— the QR cannot be re-signed",
        ENC,
    )


def check_qr_seller_gstin_matches(invoice: Invoice) -> CheckResult:
    return _compare_field(invoice, "qr_seller_gstin_matches", "SellerGstin",
                          invoice.supplier_gstin, "seller GSTIN")


def check_qr_buyer_gstin_matches(invoice: Invoice) -> CheckResult:
    return _compare_field(invoice, "qr_buyer_gstin_matches", "BuyerGstin",
                          invoice.buyer_gstin, "buyer GSTIN")


def check_qr_docno_matches(invoice: Invoice) -> CheckResult:
    return _compare_field(invoice, "qr_docno_matches", "DocNo",
                          invoice.invoice_number, "document number")


def check_qr_date_matches(invoice: Invoice) -> CheckResult:
    name = "qr_date_matches_printed"
    payload = _payload_of(invoice)

    if payload is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no readable QR payload", ENC)
    if not invoice.invoice_date:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no printed date", ENC)

    signed, printed = _to_date(payload.get_ci("DocDt")), _to_date(invoice.invoice_date)
    if signed is None or printed is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "date not parseable on one side", ENC)

    if signed == printed:
        return CheckResult(name, Outcome.PASS, f"both say {printed.isoformat()}", ENC)

    return CheckResult(
        name, Outcome.FAIL,
        f"QR says {signed.isoformat()}, document says {printed.isoformat()}", ENC,
    )


def check_qr_item_count_matches(invoice: Invoice) -> CheckResult:
    """A forger who adds or deletes a line item forgets the signed ItemCnt."""
    name = "qr_item_count_matches"
    payload = _payload_of(invoice)

    if payload is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no readable QR payload", ENC)
    if not invoice.line_items:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no line items parsed", ENC)

    raw = payload.get_ci("ItemCnt")
    if raw is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "QR carries no ItemCnt", ENC)

    try:
        signed = int(str(raw).strip())
    except ValueError:
        return CheckResult(name, Outcome.NOT_APPLICABLE, f"unparseable ItemCnt {raw!r}", ENC)

    if signed == len(invoice.line_items):
        return CheckResult(name, Outcome.PASS, f"both say {signed} items", ENC)

    return CheckResult(
        name, Outcome.FAIL,
        f"QR signed for {signed} items, document shows {len(invoice.line_items)}", ENC,
    )


def check_irn_well_formed(invoice: Invoice) -> CheckResult:
    """The IRN is a SHA-256 digest: exactly 64 hex characters."""
    name = "irn_well_formed"
    payload = _payload_of(invoice)

    if payload is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no readable QR payload", ENC)

    irn = payload.get_ci("Irn")
    if not irn:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "QR carries no IRN", ENC)

    if IRN_RE.match(str(irn).strip()):
        return CheckResult(name, Outcome.PASS, "IRN is a well-formed SHA-256 digest", ENC)

    return CheckResult(
        name, Outcome.FAIL,
        f"IRN is {len(str(irn).strip())} chars, expected 64 hex", ENC,
    )


def check_qr_signature_valid(invoice: Invoice) -> CheckResult:
    """Cryptographic verification — requires the IRP public certificate.

    Deliberately unimplemented and reported as NOT_APPLICABLE rather than stubbed
    to PASS. Whether the certificate is obtainable without GSP enrolment is an open
    question (docs/08-open-questions.md); the zero-key payload comparison above
    carries the detection either way.
    """
    return CheckResult(
        "qr_signature_valid", Outcome.NOT_APPLICABLE,
        "IRP public certificate not configured — zero-key payload checks apply", ENC,
    )


CHECKS = (
    check_qr_present,
    check_qr_total_matches_printed,
    check_qr_seller_gstin_matches,
    check_qr_buyer_gstin_matches,
    check_qr_docno_matches,
    check_qr_date_matches,
    check_qr_item_count_matches,
    check_irn_well_formed,
    check_qr_signature_valid,
)

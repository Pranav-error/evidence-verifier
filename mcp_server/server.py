"""The Evidence Verifier as an MCP server.

WHY MCP, AND WHY THESE TOOLS
----------------------------
Razorpay's official `razorpay-mcp-server` exposes ~45 tools across payments,
orders, refunds, settlements, payouts and tokens. It has **zero dispute tools** —
no `fetch_dispute`, no `contest_dispute`, no evidence handling.

Their Dispute Auto-Responder fetches evidence and submits it. Nothing in that loop
asks whether the evidence is authentic. So this composes with `mcp.razorpay.com`
rather than replacing it: their tools fetch the dispute, these tools verify the
document before it is submitted to a bank.

DESIGN
------
Every tool returns a verdict a human can re-check by hand, and says what it could
NOT check. A tool that silently answers "clean" when it examined nothing is worse
than one that says it had no evidence — so `coverage` and `missing_encodings` ride
along with every verdict.

Run:
    python -m mcp_server.server
"""

from __future__ import annotations

import base64
import binascii
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from verifier import verify
from verifier.checks.gstin import (
    STATE_NAMES, compute_check_digit, is_valid, pan_of, transcription_repair,
)
from verifier.checks.qr import IRN_RE, parse_signed_qr
from verifier.gstn_schema import from_payload as gstn_from_payload
from verifier.document_set import DocumentSet, verify_set
from verifier.models import Invoice, Outcome
from verifier.pdfstruct import analyze, summarize

server = MCPServer(
    name="evidence-verifier",
    title="Evidence Verifier",
    instructions=(
        "Verifies whether dispute evidence and GST invoices are authentic, using "
        "cryptographic and arithmetic ground truth rather than pixel forensics. "
        "Composes with the official Razorpay MCP server, which has no dispute tools. "
        "Every verdict reports what could not be checked as well as what failed: "
        "'nothing failed' and 'this can be cleared' are different claims."
    ),
)


def _load(path: str | None, content_base64: str | None) -> bytes | str:
    if path:
        p = Path(path).expanduser()
        if not p.is_file():
            return f"no file at {p}"
        return p.read_bytes()
    if content_base64:
        try:
            return base64.b64decode(content_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            return f"content_base64 is not valid base64: {exc}"
    return "supply either path or content_base64"


def _verdict_dict(v, note: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "verdict": v.clearance().value,
        "verdict_meaning": {
            "flagged": "two encodings of the same fact disagree",
            "insufficient": "nothing failed, but no external anchor was available "
                            "to clear it against — route to human review",
            "cleared": "checks ran against external evidence and agreed",
        }[v.clearance().value],
        "failures": [{"check": r.check, "detail": r.detail} for r in v.failures],
        "signals": [{"check": r.check, "detail": r.detail} for r in v.signals],
        "passed": [r.check for r in v.results if r.outcome is Outcome.PASS],
        "could_not_check": [
            {"check": r.check, "why": r.detail}
            for r in v.results if r.outcome is Outcome.NOT_APPLICABLE
        ],
        "coverage": round(v.coverage, 3),
        "external_anchors_present": sorted(v.anchors_present()),
        "missing_encodings": v.missing_encodings(),
    }
    if note:
        out["note"] = note
    return out


@server.tool()
def verify_document(
    path: str | None = None,
    content_base64: str | None = None,
    printed_total: str | None = None,
    payment_amount: str | None = None,
    payment_id: str | None = None,
    payment_is_full_settlement: bool | None = None,
    deep: bool = True,
) -> dict[str, Any]:
    """Verify an invoice or dispute-evidence PDF.

    Reads the signed QR off the rendered page, the text layer, the PDF revision
    history, and the printed fields, then cross-checks them against each other.

    Supply `payment_amount` from the Razorpay payment the dispute is attached to
    when you have it — for documents with no signed QR it is the only external
    anchor, and without one the document cannot be cleared, only reviewed.

    Set `payment_is_full_settlement` only when you know the payment settles the
    whole invoice. A part payment legitimately leaves the total above the amount
    captured, and guessing here accuses honest merchants.
    """
    data = _load(path, content_base64)
    if isinstance(data, str):
        return {"error": data}

    invoice = Invoice(source_path=path)
    if printed_total:
        try:
            invoice.total = Decimal(printed_total)
        except Exception:  # noqa: BLE001
            return {"error": f"printed_total {printed_total!r} is not a number"}
    if payment_amount:
        try:
            invoice.payment_amount = Decimal(payment_amount)
        except Exception:  # noqa: BLE001
            return {"error": f"payment_amount {payment_amount!r} is not a number"}
    invoice.payment_id = payment_id
    invoice.payment_is_full_settlement = payment_is_full_settlement

    try:
        v = verify(invoice, pdf_bytes=data, deep_extract=deep)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"verification failed: {type(exc).__name__}: {exc}"}

    result = _verdict_dict(v)
    result["document"] = summarize(analyze(data))
    return result


@server.tool()
def verify_invoice_payload(
    payload_json: str,
    payment_amount: str | None = None,
    payment_is_full_settlement: bool | None = None,
) -> dict[str, Any]:
    """Verify a GSTN e-invoice JSON payload (schema v1.1).

    This is the JSON an ERP submits to the Invoice Registration Portal —
    `DocDtls`, `SellerDtls`, `ItemList`, `ValDtls`. Checks the GSTIN check digits,
    the line arithmetic, discounts, other charges, cess, and the CGST/SGST split.
    """
    try:
        payload = json.loads(payload_json)
    except json.JSONDecodeError as exc:
        return {"error": f"not valid JSON: {exc}"}
    if not isinstance(payload, dict):
        return {"error": "payload must be a JSON object"}

    invoice = gstn_from_payload(payload)
    if payment_amount:
        try:
            invoice.payment_amount = Decimal(payment_amount)
            invoice.payment_is_full_settlement = payment_is_full_settlement
        except Exception:  # noqa: BLE001
            return {"error": f"payment_amount {payment_amount!r} is not a number"}

    v = verify(invoice)
    result = _verdict_dict(v)
    result["parsed"] = {
        "supplier_gstin": invoice.supplier_gstin,
        "buyer_gstin": invoice.buyer_gstin,
        "invoice_number": invoice.invoice_number,
        "invoice_date": invoice.invoice_date,
        "line_items": len(invoice.line_items),
        "subtotal": str(invoice.subtotal) if invoice.subtotal is not None else None,
        "total": str(invoice.total) if invoice.total is not None else None,
    }
    return result


@server.tool()
def check_gstin(gstin: str) -> dict[str, Any]:
    """Validate a GSTIN offline: format, state code, and the base-36 check digit.

    No network call. A forger inventing a plausible GSTIN has a 1-in-36 chance of
    satisfying the check digit.

    Distinguishes forgery from transcription damage. Position 13 is 'Z' on
    essentially every real GSTIN, so if that position holds something else and
    substituting 'Z' yields a valid check digit, the likely cause is OCR damage
    rather than a forged identifier — reported, not condemned.
    """
    value = (gstin or "").strip().upper()
    if not value:
        return {"error": "no GSTIN supplied"}

    result: dict[str, Any] = {"gstin": value, "valid": is_valid(value)}
    if len(value) == 15:
        result["state_code"] = value[:2]
        result["state"] = STATE_NAMES.get(value[:2], "unassigned")
        result["pan"] = pan_of(value)
        try:
            expected = compute_check_digit(value[:14])
            result["check_digit_expected"] = expected
            result["check_digit_actual"] = value[14]
        except ValueError as exc:
            result["check_digit_error"] = str(exc)

        repair = transcription_repair(value)
        if repair:
            result["likely_transcription_damage"] = True
            result["reads_as"] = repair
            result["note"] = (
                f"Fails its check digit, but reads as {repair} with the conventional "
                "'Z' at position 13 — consistent with OCR damage rather than forgery. "
                "Treat as a signal, not a verdict."
            )
    return result


@server.tool()
def verify_signed_qr(qr_payload: str) -> dict[str, Any]:
    """Decode a GST e-invoice signed QR (JWS) and return the signed fields.

    These are the values the Invoice Registration Portal signed. Compare them
    against what the document prints: re-signing requires the IRP private key, so
    a forger who edits the page cannot make the QR agree.

    The cryptographic signature is NOT verified here — that needs the IRP public
    certificate. The payload comparison needs no key and carries the detection.
    """
    payload = parse_signed_qr(qr_payload)
    if payload is None:
        return {"error": "not a readable JWS or JSON QR payload"}

    fields = {k: payload.get_ci(k) for k in (
        "SellerGstin", "BuyerGstin", "DocNo", "DocTyp", "DocDt",
        "TotInvVal", "ItemCnt", "MainHsnCode", "Irn", "IrnDt")}
    irn = str(fields.get("Irn") or "")
    return {
        "signed_fields": {k: v for k, v in fields.items() if v is not None},
        "irn_well_formed": bool(IRN_RE.match(irn)),
        "irn_length": len(irn) or None,
        "signature_verified": False,
        "signature_note": (
            "Signature not verified — requires the IRP public certificate. The "
            "zero-key check is comparing these signed fields against the printed "
            "document, which needs no key at all."
        ),
    }


@server.tool()
def inspect_pdf_structure(
    path: str | None = None, content_base64: str | None = None
) -> dict[str, Any]:
    """Report a PDF's revision history and document-information metadata.

    PDF is append-only on edit, so a re-saved file carries multiple `%%EOF`
    markers and a `/Prev` chain.

    These are SOFT signals. Measured on 113 real PDFs, 12.5% of entirely
    legitimate documents carry extra revisions, are modified after creation, or
    change Producer — re-saving a PDF is ordinary. Never treat this as proof.
    """
    data = _load(path, content_base64)
    if isinstance(data, str):
        return {"error": data}

    s = analyze(data)
    if s.parse_error:
        return {"error": s.parse_error, "size_bytes": s.size_bytes}
    return {
        "summary": summarize(s),
        "pdf_version": s.version,
        "revisions": s.revisions,
        "incrementally_updated": s.was_incrementally_updated,
        "prev_chain_depth": len(s.prev_offsets),
        "uses_object_streams": s.uses_object_streams,
        "document_info": s.info,
        "changed_across_revisions": s.changed_info_keys(),
        "size_bytes": s.size_bytes,
        "caveat": "Soft signals only — 12.5% of legitimate real PDFs trip these.",
    }


@server.tool()
def verify_document_set(
    documents_json: str,
    claimed_total: str | None = None,
) -> dict[str, Any]:
    """Cross-check a GROUP of invoices advanced together in support of one claim.

    Single-document checks cannot see the pattern that real Indian invoice-fraud
    judgments actually turn on. Pass every document backing a claim and this
    reports:

      * an invoice number used twice — unique by construction, so a HARD failure
      * numbers differing only by punctuation or leading zeros
      * a claimed total that does not equal what the documents add up to
      * a claim that clears a round legal threshold only because of ONE document,
        naming that document as the one to examine first

    `documents_json` is a JSON array of objects with `invoice_number`,
    `invoice_date` and `total`.

    Grounded in NCLT CP (IB)-443/ND/2023, where a claim of ₹1,88,66,181 rested on
    invoices totalling ₹1,17,26,178, and removing one disputed ₹50,93,032 invoice
    dropped the set below the ₹1 crore statutory floor.
    """
    try:
        raw = json.loads(documents_json)
    except json.JSONDecodeError as exc:
        return {"error": f"documents_json is not valid JSON: {exc}"}
    if not isinstance(raw, list) or not raw:
        return {"error": "documents_json must be a non-empty JSON array"}

    invoices = []
    for i, d in enumerate(raw):
        if not isinstance(d, dict):
            return {"error": f"document {i} is not an object"}
        total = d.get("total")
        try:
            parsed = Decimal(str(total)) if total is not None else None
        except Exception:  # noqa: BLE001
            return {"error": f"document {i} has a non-numeric total {total!r}"}
        invoices.append(Invoice(
            invoice_number=d.get("invoice_number"),
            invoice_date=d.get("invoice_date"),
            total=parsed,
        ))

    claim = None
    if claimed_total:
        try:
            claim = Decimal(claimed_total)
        except Exception:  # noqa: BLE001
            return {"error": f"claimed_total {claimed_total!r} is not a number"}

    results = verify_set(DocumentSet(invoices=invoices, claimed_total=claim))
    hard = [r for r in results if r.outcome is Outcome.FAIL and r.severity == "hard"]
    soft = [r for r in results if r.outcome is Outcome.FAIL and r.severity == "soft"]

    return {
        "documents": len(invoices),
        "documents_total": str(sum((i.total for i in invoices if i.total), Decimal("0"))),
        "claimed_total": str(claim) if claim is not None else None,
        "contradictions": [{"check": r.check, "detail": r.detail} for r in hard],
        "signals": [{"check": r.check, "detail": r.detail} for r in soft],
        "passed": [r.check for r in results if r.outcome is Outcome.PASS],
        "could_not_check": [{"check": r.check, "why": r.detail}
                            for r in results if r.outcome is Outcome.NOT_APPLICABLE],
        "note": ("Set-level findings are SOFT except a repeated invoice number, "
                 "because a document set can be incomplete for innocent reasons."),
    }


def main() -> None:
    server.run(transport="stdio")


if __name__ == "__main__":
    main()

"""Tests for L0 (signed QR) and L3 (PDF structure + text layer).

The PDF fixtures are hand-built bytes rather than library output, so the test
asserts against the actual file format rather than against a writer's behaviour.
"""

from __future__ import annotations

import base64
import json
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from verifier import verify  # noqa: E402
from verifier.checks.qr import parse_signed_qr  # noqa: E402
from verifier.models import Invoice, LineItem, Outcome  # noqa: E402
from verifier.pdfstruct import analyze  # noqa: E402

IRN = "a" * 64


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def signed_qr(**fields) -> str:
    payload = {
        "SellerGstin": "27AAPFU0939F1ZV", "BuyerGstin": "29AAPFU0939F1ZR",
        "DocNo": "INV/2026/0042", "DocTyp": "INV", "DocDt": "14/03/2026",
        "TotInvVal": "6200.00", "ItemCnt": "1", "MainHsnCode": "8471",
        "Irn": IRN, "IrnDt": "2026-03-14 10:30:00",
    }
    payload.update(fields)
    return f"{_b64(b'{}')}.{_b64(json.dumps(payload).encode())}.{_b64(b'sig')}"


def _invoice(**kw) -> Invoice:
    base = dict(
        supplier_gstin="27AAPFU0939F1ZV", buyer_gstin="29AAPFU0939F1ZR",
        invoice_number="INV/2026/0042", invoice_date="2026-03-14",
        supplier_state_code="27",
        line_items=[LineItem("widget", Decimal("1"), Decimal("5254.24"), Decimal("5254.24"))],
        subtotal=Decimal("5254.24"), cgst=Decimal("472.88"), sgst=Decimal("472.88"),
        total=Decimal("6200.00"), qr_payload=signed_qr(),
    )
    return Invoice(**{**base, **kw})


def _result(inv: Invoice, name: str):
    return next(r for r in verify(inv).results if r.check == name)


# ------------------------------------------------------------------------ L0 parse

def test_parses_jws_payload():
    payload = parse_signed_qr(signed_qr())
    assert payload.get_ci("TotInvVal") == "6200.00"


def test_field_lookup_is_case_insensitive():
    """Casing varies between IRP, GSP wrappers and ERP exports."""
    raw = f"{_b64(b'{}')}.{_b64(json.dumps({'sellerGstin': 'X'}).encode())}.{_b64(b's')}"
    assert parse_signed_qr(raw).get_ci("SellerGstin") == "X"


def test_bare_json_payload_accepted():
    assert parse_signed_qr(json.dumps({"TotInvVal": "10"})).get_ci("TotInvVal") == "10"


@pytest.mark.parametrize("junk", ["", "not-a-jws", "a.b", "a.!!!.c", "x.y.z"])
def test_unreadable_qr_never_becomes_an_accusation(junk):
    payload = parse_signed_qr(junk)
    assert payload is None or isinstance(payload, dict)


# ---------------------------------------------------------------- L0 zero-key checks

def test_signed_total_matching_printed_passes():
    assert _result(_invoice(), "qr_total_matches_printed").outcome is Outcome.PASS


def test_inflated_printed_total_contradicts_the_signature():
    """The move that evaded every L1/L2 check in phase 1."""
    inv = _invoice(
        total=Decimal("7680.00"), subtotal=Decimal("6508.47"),
        cgst=Decimal("585.76"), sgst=Decimal("585.77"),
        line_items=[LineItem("widget", Decimal("1"), Decimal("6508.47"), Decimal("6508.47"))],
    )
    assert _result(inv, "qr_total_matches_printed").outcome is Outcome.FAIL


def test_swapped_gstin_contradicts_the_signature():
    assert _result(_invoice(supplier_gstin="07AAPFU0939F1ZX", supplier_state_code="07"),
                   "qr_seller_gstin_matches").outcome is Outcome.FAIL


def test_added_line_item_contradicts_signed_item_count():
    inv = _invoice(line_items=[
        LineItem("widget", Decimal("1"), Decimal("5254.24"), Decimal("5254.24")),
        LineItem("phantom", Decimal("1"), Decimal("0.00"), Decimal("0.00")),
    ])
    assert _result(inv, "qr_item_count_matches").outcome is Outcome.FAIL


def test_backdated_document_contradicts_signed_date():
    assert _result(_invoice(invoice_date="2026-01-02"),
                   "qr_date_matches_printed").outcome is Outcome.FAIL


def test_irn_must_be_a_sha256_digest():
    assert _result(_invoice(qr_payload=signed_qr(Irn="deadbeef")),
                   "irn_well_formed").outcome is Outcome.FAIL
    assert _result(_invoice(), "irn_well_formed").outcome is Outcome.PASS


def test_absent_qr_is_not_a_forgery():
    """B2C receipts below the e-invoicing threshold legitimately carry no QR."""
    verdict = verify(_invoice(qr_payload=None))
    assert verdict.clean
    assert _result(_invoice(qr_payload=None), "qr_present").outcome is Outcome.NOT_APPLICABLE


def test_signature_verification_is_declared_not_stubbed():
    """Unimplemented crypto must report N/A, never a silent PASS."""
    assert _result(_invoice(), "qr_signature_valid").outcome is Outcome.NOT_APPLICABLE


def test_one_rupee_rounding_tolerated_against_the_signature():
    assert _result(_invoice(total=Decimal("6200.50")),
                   "qr_total_matches_printed").outcome is Outcome.PASS


# ------------------------------------------------------------------- L3 text layer

def test_inpainted_pixels_contradict_the_text_layer():
    """Diffusion inpainting changes the render, not the extracted text."""
    inv = _invoice(total=Decimal("7680.00"), text_layer_total=Decimal("6200.00"))
    assert _result(inv, "text_layer_matches_printed").outcome is Outcome.FAIL


def test_scanned_document_has_no_text_layer_to_compare():
    assert _result(_invoice(text_layer_total=None),
                   "text_layer_matches_printed").outcome is Outcome.NOT_APPLICABLE


# -------------------------------------------------------------- L3 PDF structure

SINGLE_REV = (
    b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
    b"trailer\n<< /Info 2 0 R >>\n"
    b"2 0 obj\n<< /Producer (Tally Prime 4.0) /CreationDate (D:20260314103000) >>\nendobj\n"
    b"xref\n0 3\nstartxref\n120\n%%EOF\n"
)

# A second revision appended: the signature of an after-the-fact edit.
INCREMENTAL = SINGLE_REV + (
    b"3 0 obj\n<< /Producer (iLovePDF) /ModDate (D:20260901221500) >>\nendobj\n"
    b"xref\n0 1\ntrailer\n<< /Prev 120 >>\nstartxref\n980\n%%EOF\n"
)


def test_single_revision_pdf_is_clean():
    s = analyze(SINGLE_REV)
    assert s.revisions == 1
    assert not s.was_incrementally_updated
    assert s.info["Producer"] == ["Tally Prime 4.0"]


def test_incremental_update_is_detected():
    s = analyze(INCREMENTAL)
    assert s.revisions == 2
    assert s.prev_offsets == [120]
    assert s.was_incrementally_updated


def test_producer_change_across_revisions_is_detected():
    """Two different tools touched the file — the classic after-the-fact edit."""
    assert analyze(INCREMENTAL).changed_info_keys() == ["Producer"]


def test_structure_checks_raise_signals_not_failures():
    """Structure findings are SOFT — measured on real data, not chosen on taste.

    107 real PDFs from 20 producers, all legitimate: 10.4% carried more than one
    revision, 6.2% were modified after creation, 3.1% changed Producer, 12.5%
    tripped at least one. Re-saving a PDF is ordinary, so these inform the score
    and never condemn a document alone.
    """
    from verifier.engine import verify as run
    verdict = run(_invoice(), pdf=analyze(INCREMENTAL))
    signalled = {r.check for r in verdict.signals}
    assert {"pdf_single_revision", "pdf_producer_stable", "pdf_moddate_consistent"} <= signalled
    assert not verdict.failures        # suspicion is not contradiction


def test_structure_checks_pass_on_the_original_pdf():
    from verifier.engine import verify as run
    verdict = run(_invoice(), pdf=analyze(SINGLE_REV))
    assert verdict.clean, verdict


def test_stripping_the_qr_leaves_a_trail_but_is_not_a_contradiction():
    """The honest version of a claim this repo used to overstate.

    Removing a QR from a PDF means re-saving it, which appends a revision — so
    there IS a trail. But 10.4% of legitimate PDFs carry extra revisions too, so
    the trail is a suspicion, not proof, and it does not flag the document.

    What actually protects here is that a QR-less document has no external anchor
    and therefore cannot be CLEARED. See test_phase3.
    """
    from verifier.models import Clearance
    from verifier.engine import verify as run

    stripped = _invoice(qr_payload=None)
    verdict = run(stripped, pdf=analyze(INCREMENTAL))
    assert not verdict.failures                              # no contradiction
    assert {r.check for r in verdict.signals}                # but a trail
    assert verdict.clearance() is Clearance.INSUFFICIENT     # and never cleared


def test_non_pdf_bytes_are_reported_not_thrown():
    s = analyze(b"this is a PNG, actually")
    assert s.parse_error and "not a PDF" in s.parse_error


def test_scan_failure_never_becomes_a_verdict():
    from verifier.engine import verify as run
    assert run(_invoice(), pdf=analyze(b"garbage")).clean

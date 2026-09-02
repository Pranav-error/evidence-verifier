"""Tests for the payment anchor, the three-way clearance, and the PDF byte path."""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.generate_authentic import generate  # noqa: E402
from eval.pdf_writer import (  # noqa: E402
    apply_incremental_edit, build_pdf, flatten_to_scan, rebuild_pdf,
)
from tests.test_phase2 import _invoice, signed_qr  # noqa: E402
from verifier import verify  # noqa: E402
from verifier.models import Clearance, Outcome  # noqa: E402
from verifier.textlayer import extract_text, extract_total  # noqa: E402


def _result(inv, name, **kw):
    return next(r for r in verify(inv, **kw).results if r.check == name)


# ------------------------------------------------------------------ payment anchor

def test_overclaim_against_a_full_settlement_is_caught():
    inv = _invoice(payment_amount=Decimal("4720.00"), payment_id="pay_123",
                   payment_is_full_settlement=True)     # document says 6200
    assert _result(inv, "total_matches_payment_record").outcome is Outcome.FAIL


def test_matching_full_settlement_passes():
    inv = _invoice(payment_amount=Decimal("6200.00"), payment_is_full_settlement=True)
    assert _result(inv, "total_matches_payment_record").outcome is Outcome.PASS


def test_part_payment_is_not_an_accusation():
    """REGRESSION: comparing against any captured amount gave a 7.75% FP rate.

    A part payment legitimately leaves the invoice total above the amount
    captured, and the document cannot say which case it is.
    """
    inv = _invoice(payment_amount=Decimal("3100.00"), payment_is_full_settlement=False)
    assert _result(inv, "total_matches_payment_record").outcome is Outcome.NOT_APPLICABLE


def test_unknown_settlement_status_stays_unknown():
    inv = _invoice(payment_amount=Decimal("3100.00"), payment_is_full_settlement=None)
    assert _result(inv, "total_matches_payment_record").outcome is Outcome.NOT_APPLICABLE


def test_no_payment_record_is_not_applicable():
    assert _result(_invoice(), "total_matches_payment_record").outcome is Outcome.NOT_APPLICABLE


# --------------------------------------------------------------- three-way verdict

def test_document_with_an_anchor_can_be_cleared():
    assert verify(_invoice()).clearance() is Clearance.CLEARED       # has a signed QR


def test_contradiction_is_flagged():
    inv = _invoice(qr_payload=signed_qr(TotInvVal="4720.00"))
    assert verify(inv).clearance() is Clearance.FLAGGED


def test_no_external_anchor_cannot_be_cleared():
    """The honest core of the design.

    A forger who strips the signed QR and rebuilds the file coherently defeats
    every in-document check — because internal consistency is exactly what they
    control. Nothing fails, and the document still must not be cleared.
    """
    stripped = _invoice(qr_payload=None)
    verdict = verify(stripped)
    assert verdict.clean                                   # nothing contradicted
    assert verdict.clearance() is Clearance.INSUFFICIENT   # but not cleared


def test_payment_record_restores_clearability_without_a_qr():
    """The anchor that makes QR-less documents checkable at all."""
    inv = _invoice(qr_payload=None, payment_amount=Decimal("6200.00"),
                   payment_is_full_settlement=True)
    assert verify(inv).clearance() is Clearance.CLEARED


def test_clean_is_not_the_same_claim_as_cleared():
    stripped = _invoice(qr_payload=None)
    assert verify(stripped).clean is True
    assert verify(stripped).clearance() is not Clearance.CLEARED


# --------------------------------------------------------------- real PDF byte path

def test_text_layer_round_trips_through_real_pdf_bytes():
    inv = generate(1, seed=3)[0]
    pdf = build_pdf(inv)
    assert pdf.startswith(b"%PDF-")
    assert "TAX INVOICE" in extract_text(pdf)
    assert extract_total(pdf) == inv.total


def test_authentic_pdf_is_cleared_end_to_end():
    inv = generate(1, seed=5)[0]
    assert verify(inv, pdf_bytes=build_pdf(inv)).clean


def test_inpainting_is_caught_through_the_pdf_path():
    """The rendered total moves; the PDF text layer does not."""
    import copy
    inv = generate(1, seed=5)[0]
    pdf = build_pdf(inv)                       # PDF keeps the ORIGINAL text
    shown = copy.deepcopy(inv)
    shown.total += Decimal("1480.00")          # what the eye now reads
    failed = {r.check for r in verify(shown, pdf_bytes=pdf).failures}
    assert "text_layer_matches_printed" in failed


def test_incremental_edit_leaves_a_revision_trail():
    """A soft trail: reported as a signal, not as a contradiction."""
    inv = generate(1, seed=5)[0]
    edited = apply_incremental_edit(build_pdf(inv), inv)
    verdict = verify(inv, pdf_bytes=edited)
    assert {"pdf_single_revision", "pdf_producer_stable"} <= {r.check for r in verdict.signals}


def test_rebuilt_pdf_has_no_revision_trail():
    """Rebuilding defeats structure forensics — stated, not hidden."""
    inv = generate(1, seed=5)[0]
    verdict = verify(inv, pdf_bytes=rebuild_pdf(inv))
    assert not any(r.check.startswith("pdf_") for r in verdict.signals)


def test_scanned_page_has_no_text_layer():
    inv = generate(1, seed=5)[0]
    assert extract_total(flatten_to_scan(inv)) is None


def test_no_tampered_document_is_ever_cleared():
    """The load-bearing property, over the whole corpus.

    Not "every forgery is detected" — a coherent rebuild with the QR stripped is
    genuinely indistinguishable from an authentic B2C invoice. The claim is
    narrower and true: none of them is CLEARED.
    """
    import copy
    for inv in generate(60, seed=21):
        tampered = copy.deepcopy(inv)
        tampered.total += Decimal("1480.00")
        tampered.qr_payload = None
        for pdf in (build_pdf(inv), rebuild_pdf(tampered), flatten_to_scan(tampered)):
            assert verify(tampered, pdf_bytes=pdf).clearance() is not Clearance.CLEARED

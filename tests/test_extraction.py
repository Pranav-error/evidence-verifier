"""End-to-end extraction from a real e-invoice PDF carrying a government QR.

Every other test supplies fields to the verifier. These read them off a page:
render, decode the QR, OCR the pixels, parse the text layer.

Skipped when the optional extras are absent — the core verifier must never
require them.
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from verifier import verify  # noqa: E402
from verifier.models import Clearance, Invoice, Outcome  # noqa: E402

pytest.importorskip("pypdfium2")
pytest.importorskip("cv2")
pytest.importorskip("qrcode")

from eval.make_einvoice_pdf import build  # noqa: E402
from verifier.extract import extract, tesseract_available  # noqa: E402

FIXTURE = Path(__file__).resolve().parents[1] / "eval" / "fixtures" / "nic_sandbox_qr.txt"


@pytest.fixture(scope="module")
def pdf_bytes():
    return build()


@pytest.fixture(scope="module")
def extraction(pdf_bytes):
    return extract(pdf_bytes)


# ------------------------------------------------------------------- QR decoding

def test_qr_decoded_off_the_rendered_page(extraction):
    """The claim 'we read the QR' is now true of the code, not just the pitch."""
    assert extraction.qr_payload is not None
    assert extraction.sources.get("qr") == "opencv"


def test_decoded_qr_is_byte_identical_to_the_government_payload(extraction):
    """900 bytes through render -> raster -> decode, with nothing lost."""
    assert extraction.qr_payload == FIXTURE.read_text().strip()


# ------------------------------------------------------------------------- OCR

@pytest.mark.skipif(not tesseract_available(), reason="tesseract not installed")
def test_ocr_reads_the_printed_total(extraction):
    assert extraction.printed_total == Decimal("7776.30")


@pytest.mark.skipif(not tesseract_available(), reason="tesseract not installed")
def test_ocr_reads_identity_fields(extraction):
    assert extraction.supplier_gstin == "37ARZPT4384Q1MT"
    assert extraction.buyer_gstin == "11AAACT3904F1ZZ"
    assert extraction.invoice_date == "2020-08-04"


@pytest.mark.skipif(not tesseract_available(), reason="tesseract not installed")
def test_invoice_number_requires_an_explicit_label(extraction):
    """REGRESSION: the pattern matched 'INVOICE' in the heading 'TAX INVOICE' and
    returned the following word — yielding the invoice number 'Supplier'.

    A parser that confidently returns a wrong value is worse than one returning
    None, because the wrong value flows into a comparison.
    """
    assert extraction.invoice_number == "DD-20200804-9"


def test_ocr_never_populates_the_text_layer_field(pdf_bytes):
    """The trap this design must not fall into.

    OCR reads pixels — encoding #1. The text layer is encoding #2. If OCR filled
    `text_layer_total` when no text layer existed, the two encodings would
    collapse into one, and an inpainted document would agree with itself.

    This PDF is image-only: OCR succeeds, and `text_layer_total` must stay None.
    """
    ex = extract(pdf_bytes)
    assert ex.printed_total is not None          # OCR worked
    assert ex.text_layer_total is None           # and did NOT leak into #2
    assert any("no embedded text layer" in n for n in ex.notes)


# ------------------------------------------------------------------- end to end

def test_authentic_einvoice_passes_every_qr_cross_check(pdf_bytes):
    """Six independent comparisons against a payload the government signed."""
    verdict = verify(Invoice(), pdf_bytes=pdf_bytes, deep_extract=True)
    passed = {r.check for r in verdict.results if r.outcome is Outcome.PASS}
    assert {
        "qr_present",
        "qr_total_matches_printed",
        "qr_seller_gstin_matches",
        "qr_buyer_gstin_matches",
        "qr_docno_matches",
        "qr_date_matches_printed",
        "irn_well_formed",
    } <= passed


def test_nic_sandbox_supplier_gstin_is_the_only_failure(pdf_bytes):
    """NIC's sandbox seller GSTIN is fabricated and fails its own check digit.

    Flagging it is correct behaviour, not a false positive — and it is the only
    thing flagged on an otherwise authentic document.
    """
    verdict = verify(Invoice(), pdf_bytes=pdf_bytes, deep_extract=True)
    assert {r.check for r in verdict.failures} == {"gstin_valid.supplier"}


def test_inflating_the_printed_total_contradicts_the_signed_qr(pdf_bytes):
    """The load-bearing demo, against a real government signature.

    The forger repaints 7776.30 as 9776.30. The QR still carries 7776.3 and
    cannot be re-signed without the IRP private key.
    """
    forged = Invoice(total=Decimal("9776.30"))
    verdict = verify(forged, pdf_bytes=pdf_bytes, deep_extract=True)
    assert "qr_total_matches_printed" in {r.check for r in verdict.failures}
    assert verdict.clearance() is Clearance.FLAGGED


def test_deep_extraction_never_overwrites_caller_supplied_values(pdf_bytes):
    """A dispute record knows the payment amount; extraction must only fill gaps."""
    supplied = Invoice(total=Decimal("1.00"), invoice_number="CALLER-SET")
    verdict = verify(supplied, pdf_bytes=pdf_bytes, deep_extract=True)
    assert any(r.check == "qr_total_matches_printed" and r.failed for r in verdict.results)
    assert any("CALLER-SET" in r.detail for r in verdict.results if r.failed)


def test_verifier_works_without_the_optional_extras(pdf_bytes):
    """deep_extract=False must not import or need pdfplumber, cv2 or tesseract."""
    verdict = verify(Invoice(), pdf_bytes=pdf_bytes)
    assert verdict.results
    assert verdict.clearance() is not Clearance.FLAGGED

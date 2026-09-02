"""The first genuinely real, issued Indian GST invoice in this corpus.

VMINFOTECH, Mumbai, 198/GST/2022-23. A scanned bundle run through Online2PDF, with
badly garbled OCR text. Everything else tested here is a schema payload, a
specification document, or synthetic.
"""

from __future__ import annotations

import sys
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from verifier import verify  # noqa: E402
from verifier.checks.gstin import compute_check_digit, is_valid  # noqa: E402
from verifier.models import Invoice, LineItem, Outcome  # noqa: E402
from verifier.pdfstruct import analyze  # noqa: E402

PDF = (Path(__file__).resolve().parents[1] / "eval" / "fixtures"
       / "real_supplier_invoice" / "vminfotech_projector_invoice.pdf")
GSTIN = "27AAEPM2067P1Z9"


def _invoice() -> Invoice:
    """Transcribed from the printed document.

    The HSN summary line reads: `Total 74400.00 9,496.00 9,496.00 18,992.00`.
    """
    return Invoice(
        supplier_gstin=GSTIN, supplier_state_code="27",
        invoice_number="198/GST/2022-23", invoice_date="2022-05-19",
        line_items=[
            LineItem("PROJECTOR EPSON EB-E01",  D("2"), D("28000"), D("56000"), "85286200", D("28")),
            LineItem("PROJECTOR SCREEN",        D("2"), D("4000"),  D("8000"),  "90106000", D("28")),
            LineItem("HDMI CABLE",              D("2"), D("1200"),  D("2400"),  "85444299", D("18")),
            LineItem("VGA CABLE",               D("2"), D("1200"),  D("2400"),  "8544",     D("18")),
            LineItem("PROJECTOR MOUNTING KIT",  D("2"), D("1800"),  D("3600"),  "85299090", D("18")),
            LineItem("INSTALLATION CHARGES",    D("2"), D("1000"),  D("2000"),  "998713",   D("18")),
        ],
        subtotal=D("74400"), cgst=D("9496"), sgst=D("9496"), total=D("93392"),
    )


def test_a_real_suppliers_gstin_passes_the_check_digit():
    """The base-36 checksum, against a GSTIN printed on an issued invoice."""
    assert compute_check_digit(GSTIN[:14]) == GSTIN[14] == "9"
    assert is_valid(GSTIN)


def test_gstin_state_matches_the_printed_address():
    """The document prints 'State Name: Maharashtra, Code: 27' and a GSTIN starting 27."""
    result = next(r for r in verify(_invoice()).results
                  if r.check == "gstin_state_matches_address")
    assert result.outcome is Outcome.PASS


def test_real_invoice_arithmetic_reconciles():
    result = next(r for r in verify(_invoice()).results if r.check == "tax_reconciles_to_total")
    assert result.outcome is Outcome.PASS
    assert "93392" in result.detail


def test_mixed_rate_invoice_is_not_flagged():
    """REGRESSION — this real invoice was a false positive.

    A projector at 28% beside cables and installation at 18% blends to an effective
    25.53%, which matches no slab. Every other check passed and this one flagged it.

    A blend of two slabs can produce any rate between them, so the aggregate carries
    no signal once rates differ. Each line rate is judged instead.
    """
    inv = _invoice()
    assert inv.tax_total / inv.subtotal * 100 == pytest.approx(D("25.53"), abs=0.01)
    result = next(r for r in verify(inv).results if r.check == "tax_rate_on_a_real_slab")
    assert result.outcome is Outcome.PASS, result.detail


def test_an_invented_line_rate_is_still_caught():
    """The mixed-rate allowance must not become a hole."""
    inv = _invoice()
    inv.line_items[0].tax_rate = D("17")          # not a GST slab
    result = next(r for r in verify(inv).results if r.check == "tax_rate_on_a_real_slab")
    assert result.outcome is Outcome.FAIL


def test_the_real_invoice_is_not_flagged_at_all():
    assert not verify(_invoice()).failures


def test_inflating_the_real_invoice_total_is_caught():
    inv = _invoice()
    inv.total = D("113392")                       # +20,000
    assert "tax_reconciles_to_total" in {r.check for r in verify(inv).failures}


@pytest.mark.skipif(not PDF.exists(), reason="fixture PDF absent")
def test_the_scanned_bundle_parses():
    s = analyze(PDF.read_bytes())
    assert s.parse_error is None
    assert "Online2PDF" in (s.info.get("Producer") or [""])[0]
    assert s.revisions == 1


@pytest.mark.skipif(not PDF.exists(), reason="fixture PDF absent")
def test_extractor_declines_on_a_multi_invoice_bundle():
    """The right answer for this document is None.

    It is several invoices and delivery notes scanned into one PDF, with garbled
    OCR — `NTRAL GST@ 14%`, `'1,840.00`. There is no single grand total to find,
    and guessing one would produce a confident wrong verdict.
    """
    pytest.importorskip("pdfplumber")
    from verifier.extract import text_layer
    from verifier.textlayer import find_total

    text, _ = text_layer(PDF.read_bytes())
    assert "27AAEPM2067P1Z9" in text        # the GSTIN survives OCR
    assert find_total(text) is None         # the total does not, and we say so

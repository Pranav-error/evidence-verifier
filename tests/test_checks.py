"""Tests for the L1/L2 checks.

Two of these are regression tests for bugs the clean-document false-positive
experiment found, and those are the valuable ones: both bugs made the verifier
accuse authentic invoices of its own parsing errors.
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from verifier import verify  # noqa: E402
from verifier.checks.gstin import compute_check_digit, is_valid  # noqa: E402
from verifier.checks.words import parse_amount_in_words  # noqa: E402
from verifier.models import Invoice, LineItem, Outcome  # noqa: E402


# --------------------------------------------------------------------------- GSTIN

def test_known_valid_gstin():
    # Widely published example: Maharashtra (27), PAN AAPFU0939F, check digit V.
    assert compute_check_digit("27AAPFU0939F1Z") == "V"
    assert is_valid("27AAPFU0939F1ZV")


def test_check_digit_rejects_every_wrong_character():
    """Only one of 36 possible final characters can be correct."""
    prefix = "27AAPFU0939F1Z"
    correct = compute_check_digit(prefix)
    wrong = [c for c in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ" if c != correct]
    assert all(not is_valid(prefix + c) for c in wrong)


@pytest.mark.parametrize("bad", [
    "", "27AAPFU0939F1Z", "27AAPFU0939F1ZVX",     # length
    "99AAPFU0939F1ZV",                             # 99 is valid, digit will differ
    "AAAAPFU0939F1ZV",                             # non-numeric state
    "27AAPFU0939F1XV",                             # 'Z' position violated
])
def test_malformed_gstins_rejected(bad):
    assert not is_valid(bad)


def test_state_code_mismatch_is_caught():
    inv = Invoice(supplier_gstin="27AAPFU0939F1ZV", supplier_state_code="29")
    result = next(r for r in verify(inv).results if r.check == "gstin_state_matches_address")
    assert result.outcome is Outcome.FAIL


# --------------------------------------------------------------------------- words

@pytest.mark.parametrize("text,expected", [
    ("Rupees Six Thousand Two Hundred Only", "6200"),
    ("INR One Lakh Two Thousand Five Hundred Seventy Two Only", "102572"),
    ("Rupees Two Crore Fifty Lakh Only", "25000000"),
    ("Rs. Nine Hundred Ninety Nine /-", "999"),
    ("Rupees One Thousand and Fifty Paise Only", "1000.50"),
    ("Rupees One Thousand Paise Fifty Only", "1000.50"),
])
def test_parses_indian_scale(text, expected):
    assert parse_amount_in_words(text) == Decimal(expected)


@pytest.mark.parametrize("text,expected", [
    # REGRESSION: a greedy backward scan for the trailing numeric run swallowed
    # rupee words, reading 286,610 as 286,600.10. Caused a 22% false-positive
    # rate on authentic invoices.
    ("Rupees Two Lakh Eighty Six Thousand Six Hundred Ten Only", "286610"),
    ("Rupees Two Lakh Eighty Six Thousand Six Hundred Ten and Zero Paise Only", "286610"),
    ("Rupees One Lakh Sixty One Thousand Eight Hundred Seventy Eight Only", "161878"),
])
def test_paise_split_does_not_eat_rupee_words(text, expected):
    assert parse_amount_in_words(text) == Decimal(expected)


def test_unparseable_words_decline_rather_than_accuse():
    """An unknown phrasing is our limitation, not the document's guilt."""
    inv = Invoice(total=Decimal("500"), amount_in_words="Rupees Five Hundred Bananas")
    result = next(r for r in verify(inv).results if r.check == "words_match_numeral")
    assert result.outcome is Outcome.NOT_APPLICABLE


def test_whole_rupee_rendering_is_not_a_forgery():
    """REGRESSION: exact comparison gave a 45% false-positive rate.

    Amount-in-words is conventionally whole rupees against a paise total.
    """
    inv = Invoice(total=Decimal("102572.68"),
                  amount_in_words="Rupees One Lakh Two Thousand Five Hundred Seventy Two Only")
    result = next(r for r in verify(inv).results if r.check == "words_match_numeral")
    assert result.outcome is Outcome.PASS


def test_material_edit_still_caught():
    """The tolerance must not swallow the edit the check exists to find."""
    inv = Invoice(total=Decimal("6200"),
                  amount_in_words="Rupees Four Thousand Seven Hundred Twenty Only")
    result = next(r for r in verify(inv).results if r.check == "words_match_numeral")
    assert result.outcome is Outcome.FAIL


# ---------------------------------------------------------------------- arithmetic

def _invoice(**kw) -> Invoice:
    base = dict(
        line_items=[LineItem("widget", Decimal("2"), Decimal("100"), Decimal("200"))],
        subtotal=Decimal("200"), cgst=Decimal("18"), sgst=Decimal("18"),
        total=Decimal("236"),
    )
    return Invoice(**{**base, **kw})


def test_consistent_invoice_passes_everything():
    verdict = verify(_invoice())
    assert verdict.clean, verdict


def test_inflated_total_is_caught():
    verdict = verify(_invoice(total=Decimal("1716")))
    assert any(r.check == "tax_reconciles_to_total" for r in verdict.failures)


def test_uneven_cgst_sgst_is_caught():
    verdict = verify(_invoice(cgst=Decimal("18"), sgst=Decimal("30"), total=Decimal("248")))
    assert any(r.check == "cgst_sgst_split_even" for r in verdict.failures)


def test_one_rupee_rounding_is_tolerated():
    """Genuine per-line GST rounding must not read as tampering."""
    assert verify(_invoice(total=Decimal("236.50"))).clean


def test_line_amount_inconsistency_is_caught():
    inv = _invoice(line_items=[LineItem("widget", Decimal("2"), Decimal("100"), Decimal("900"))])
    verdict = verify(inv)
    assert any(r.check == "line_amounts_internally_consistent" for r in verdict.failures)


# -------------------------------------------------------------------------- engine

def test_empty_invoice_accuses_nothing():
    """A document we cannot parse is not a forgery."""
    verdict = verify(Invoice())
    assert verdict.clean
    assert verdict.coverage == 0.0


def test_feature_vector_distinguishes_na_from_pass():
    verdict = verify(_invoice())
    fv = verdict.feature_vector()
    assert fv["tax_reconciles_to_total"] == 0        # passed
    assert fv["gstin_valid.supplier"] == -1          # could not run
    assert set(fv.values()) <= {-1, 0, 1}


def test_a_crashing_check_degrades_to_not_applicable():
    def exploding(_inv):
        raise RuntimeError("boom")

    from verifier.engine import verify as run
    verdict = run(Invoice(), checks=(exploding,))
    assert verdict.results[0].outcome is Outcome.NOT_APPLICABLE
    assert verdict.clean


# ---------------------------------- CBI v. Dwarkadhish Spinners: tax without a GSTIN

def test_gst_charged_without_a_gstin_is_a_signal():
    """CBI v. M/s Dwarkadhish Spinners Ltd. (Delhi District Court, CC 266/19).

    On a fabricated invoice from "M/s AMBA Traders", the witness's own words:
    "GST was charged on the sale of machinery but the invoice did not contain
    the GST number of M/s AMBA Traders."

    Only a registered person may collect GST, and Rule 46 requires the number on
    the invoice.
    """
    inv = Invoice(subtotal=Decimal("100000"), cgst=Decimal("9000"),
                  sgst=Decimal("9000"), total=Decimal("118000"))
    verdict = verify(inv)
    r = next(x for x in verdict.results if x.check == "tax_charged_requires_gstin")
    assert r.outcome is Outcome.FAIL
    assert not verdict.failures          # SOFT — a missing GSTIN is also OCR damage
    assert "tax_charged_requires_gstin" in {s.check for s in verdict.signals}


def test_a_foreign_vat_invoice_is_not_judged_by_indian_rules():
    """REGRESSION — the jurisdiction bug, resurfacing.

    Before the gate, this check quoted the Indian CGST Rules at a Dubai VAT
    invoice, because the generic loader carries a single foreign tax line in the
    field named after an Indian one. `tax_regime` now has to say IN-GST, or the
    document must use CGST/SGST, before Rule 46 is invoked at all.
    """
    inv = Invoice(subtotal=Decimal("1000"), igst=Decimal("50"), total=Decimal("1050"))
    r = next(x for x in verify(inv).results if x.check == "tax_charged_requires_gstin")
    assert r.outcome is Outcome.NOT_APPLICABLE
    assert "Rule 46 does not apply" in r.detail


def test_tax_with_a_gstin_present_passes():
    inv = Invoice(supplier_gstin="27AAEPM2067P1Z9", subtotal=Decimal("100000"),
                  cgst=Decimal("9000"), sgst=Decimal("9000"), total=Decimal("118000"))
    r = next(x for x in verify(inv).results if x.check == "tax_charged_requires_gstin")
    assert r.outcome is Outcome.PASS

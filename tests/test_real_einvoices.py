"""The verifier against REAL GST e-invoices in the official GSTN schema.

Six payloads from GSTZen's public sample library — the exact JSON a supplier's ERP
submits to the Invoice Registration Portal. Real GSTINs, real HSN codes, real
commercial arithmetic: line discounts, invoice-level discounts, other charges,
CGST/SGST vs IGST, credit and debit notes, an export invoice to an unregistered
buyer.

Every one is legitimate, so **every flag here is a false positive**. On first run
this suite failed 2 of 6, at a 33% false-positive rate.
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from verifier import verify  # noqa: E402
from verifier.gstn_schema import from_file  # noqa: E402
from verifier.models import Clearance, Outcome  # noqa: E402

DIR = Path(__file__).resolve().parents[1] / "eval" / "fixtures" / "einvoice_json"
FILES = sorted(DIR.glob("*.json"))


def _load(stem: str):
    return from_file(str(DIR / f"{stem}.json"))


def test_the_corpus_is_present():
    assert len(FILES) == 6


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem[:40])
def test_no_real_einvoice_is_ever_flagged(path):
    """The false-positive test, on documents this project did not create."""
    verdict = verify(from_file(str(path)))
    assert not verdict.failures, [f"{r.check}: {r.detail}" for r in verdict.failures]


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem[:40])
def test_arithmetic_reconciles_on_every_real_invoice(path):
    """The dominant forensic signal must be right on real commerce."""
    verdict = verify(from_file(str(path)))
    result = next(r for r in verdict.results if r.check == "tax_reconciles_to_total")
    assert result.outcome is Outcome.PASS, result.detail


def test_line_discount_is_subtracted_from_the_taxable_value():
    """REGRESSION — a real debit note, first false positive.

    GSTN: AssAmt = Qty x UnitPrice - Discount. Here 1 x 3200 - 100 = 3100.
    Ignoring the discount term reported the line as 100 rupees inconsistent.
    """
    inv = _load("debit-note")
    assert inv.line_items[0].discount == Decimal("100")
    assert inv.line_items[0].computed_amount == Decimal("3100")
    result = next(r for r in verify(inv).results
                  if r.check == "line_amounts_internally_consistent")
    assert result.outcome is Outcome.PASS


def test_other_charges_sit_between_taxable_value_and_total():
    """REGRESSION — the same debit note, second false positive.

    OthChrg of 400 (freight/insurance/packing) sits between the taxable value and
    the grand total: 3100 + 558 tax + 400 = 4058. Omitting it looked 400 short.
    """
    inv = _load("debit-note")
    assert inv.line_items[0].other_charges == Decimal("400")
    assert inv.total == Decimal("4058")
    assert not verify(inv).failures


def test_invoice_level_discount_applies_after_tax_not_to_the_subtotal():
    """REGRESSION — the subtlest of the three, and the one a guess got wrong.

    Verified against the real payload:
        sum(AssAmt) 4596.56 == ValDtls.AssVal 4596.56   (discount NOT applied)
        AssVal + tax 1288.44 - Discount 10 = 5875.00 == TotInvVal

    The code subtracted the invoice-level discount from the subtotal — a plausible
    assumption that a real document disproved.
    """
    inv = _load("invoice-with-line-item-level-and-invoice-level-discount")
    assert inv.discount == Decimal("10")
    assert inv.subtotal == sum(li.amount for li in inv.line_items)   # not reduced
    assert inv.subtotal + inv.tax_total - inv.discount == inv.total
    assert not verify(inv).failures


def test_unregistered_buyer_is_not_treated_as_a_gstin():
    """An export invoice records the buyer as the literal 'URP'.

    Feeding that to the check-digit routine would fail it and accuse every
    legitimate export invoice.
    """
    inv = _load("export-with-ship-to")
    assert inv.buyer_gstin is None
    result = next(r for r in verify(inv).results if r.check == "gstin_valid.buyer")
    assert result.outcome is Outcome.NOT_APPLICABLE


def test_real_supplier_gstins_pass_the_check_digit():
    """The base-36 checksum, validated against GSTINs of real registered entities."""
    for stem in ("regular-b2b-cgst-bill-to-ship-to-dispatch-from",
                 "regular-b2b-igst-bill-to-ship-to-dispatch-from",
                 "credit-note", "debit-note"):
        inv = _load(stem)
        result = next(r for r in verify(inv).results if r.check == "gstin_valid.supplier")
        assert result.outcome is Outcome.PASS, f"{stem}: {result.detail}"


def test_one_rupee_credit_note_does_not_break_anything():
    """A genuine edge case: assessable value of 1.00, tax of 0.18."""
    inv = _load("credit-note")
    assert inv.total == Decimal("1.18")
    assert not verify(inv).failures


def test_intra_state_invoice_splits_cgst_and_sgst_evenly():
    inv = _load("regular-b2b-cgst-bill-to-ship-to-dispatch-from")
    assert inv.cgst == inv.sgst == Decimal("450")
    assert inv.igst is None


def test_inter_state_invoice_carries_igst_only():
    inv = _load("regular-b2b-igst-bill-to-ship-to-dispatch-from")
    assert inv.igst == Decimal("900")
    assert inv.cgst is None and inv.sgst is None


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem[:40])
def test_real_invoices_without_a_qr_are_not_cleared(path):
    """A JSON payload carries no signed QR and no payment record.

    Nothing contradicts, but there is no external anchor — so INSUFFICIENT, which
    is the honest verdict, not CLEARED.
    """
    assert verify(from_file(str(path))).clearance() is Clearance.INSUFFICIENT


def test_inflating_a_real_invoice_total_is_caught():
    """Detection still works after every false-positive fix."""
    inv = _load("regular-b2b-cgst-bill-to-ship-to-dispatch-from")
    inv.total = Decimal("9900")            # was 5900
    failures = {r.check for r in verify(inv).failures}
    assert "tax_reconciles_to_total" in failures

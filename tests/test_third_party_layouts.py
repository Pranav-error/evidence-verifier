"""Third-party invoice layouts — independently authored, with ground truth.

Synthetic Shopify Invoice Test Pack (CC BY 4.0, Salorworks). Not real invoices,
and their value is not realism: it is INDEPENDENCE. A corpus this project writes
cannot find an error in the mental model that produced it. One written by someone
else can, and this one did — twice.
"""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from verifier import verify  # noqa: E402
from verifier.generic_invoice import from_file  # noqa: E402
from verifier.models import Outcome  # noqa: E402
from verifier.textlayer import find_total  # noqa: E402

DIR = Path(__file__).resolve().parents[1] / "eval" / "fixtures" / "third_party"
FIXTURES = sorted(p for p in DIR.glob("*/expected.json"))
RTL = {"03-arabic", "04-bilingual", "06-saudi-sar"}


def _expected(p: Path) -> dict:
    return json.loads(p.read_text())


def test_corpus_present():
    assert len(FIXTURES) == 15


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.parent.name)
def test_no_third_party_invoice_is_flagged(path):
    """Every flag here is a false positive — none of these is tampered."""
    verdict = verify(from_file(str(path)))
    assert not verdict.failures, [f"{r.check}: {r.detail}" for r in verdict.failures]


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.parent.name)
def test_arithmetic_reconciles_against_independent_ground_truth(path):
    verdict = verify(from_file(str(path)))
    result = next(r for r in verdict.results if r.check == "tax_reconciles_to_total")
    if result.outcome is Outcome.NOT_APPLICABLE:
        pytest.skip("no tax line on this invoice")
    assert result.outcome is Outcome.PASS, result.detail


def test_discount_semantics_are_format_specific():
    """REGRESSION — "discount" does not mean the same thing in two formats.

    GSTN: ValDtls.Discount is an invoice-level discount applied AFTER tax.
    This schema: the top-level discount is SOMETIMES the same money already
    netted into the subtotal, and sometimes a real invoice-level discount.

    Subtracting blindly reconciles one case and breaks the other by exactly twice
    the discount. The rule is attribution: if the line discounts account for it,
    it is informational.
    """
    netted = from_file(str(DIR / "09-line-discount" / "expected.json"))
    assert netted.discount is None                       # already in the subtotal
    assert sum(li.discount or Decimal(0) for li in netted.line_items) == Decimal("8")

    real = from_file(str(DIR / "10-invoice-discount" / "expected.json"))
    assert real.discount == Decimal("73")                # must be subtracted
    assert not verify(netted).failures and not verify(real).failures


def test_gst_slab_check_does_not_fire_on_a_saudi_invoice():
    """REGRESSION — Saudi VAT is 15%, which is not an Indian GST slab.

    The slab check now requires a supplier GSTIN before it will judge a rate.
    """
    inv = from_file(str(DIR / "06-saudi-sar" / "expected.json"))
    assert inv.tax_total / inv.subtotal == Decimal("0.15")
    result = next(r for r in verify(inv).results if r.check == "tax_rate_on_a_real_slab")
    assert result.outcome is Outcome.NOT_APPLICABLE


# ------------------------------------------------------- layout / text parsing

pytest.importorskip("pdfplumber")
from verifier.extract import extract  # noqa: E402


@pytest.mark.parametrize("path", [p for p in FIXTURES if p.parent.name not in RTL],
                         ids=lambda p: p.parent.name)
def test_grand_total_extracted_from_the_pdf(path):
    """REGRESSION — free-text matching scored 0/15 on these layouts.

    Nine not found and six CONFIDENTLY WRONG. Causes: currency codes the pattern
    did not know ("Total AED 63.00"), "Subtotal" containing "total", and a column
    header ending "... Unit Price Total" that ran the match into row data.

    Line-anchored parsing: 13/15 correct, 0 wrong.
    """
    want = Decimal(str(_expected(path)["total"]))
    ex = extract((path.parent / "invoice.pdf").read_bytes())
    got = ex.text_layer_total if ex.text_layer_total is not None else ex.printed_total
    assert got is not None, "no total found"
    assert abs(got - want) <= Decimal("0.01"), f"expected {want}, got {got}"


@pytest.mark.parametrize("name", sorted(RTL))
def test_rtl_layouts_decline_rather_than_guess(name):
    """Arabic and bilingual layouts are not parsed, and must return None.

    Declining is the correct failure. A wrong total flows into a comparison and
    produces a confident wrong verdict; None becomes NOT_APPLICABLE.
    """
    ex = extract((DIR / name / "invoice.pdf").read_bytes())
    got = ex.text_layer_total if ex.text_layer_total is not None else ex.printed_total
    want = Decimal(str(_expected(DIR / name / "expected.json")["total"]))
    assert got is None or abs(got - want) <= Decimal("0.01")


def test_subtotal_is_never_read_as_the_grand_total():
    text = "Subtotal AED 132.00\nDiscount AED 8.00\nVAT 5% AED 6.60\nTotal AED 138.60"
    assert find_total(text) == Decimal("138.60")


def test_a_column_header_is_not_a_total_label():
    text = "SKU Description Qty Unit Price Total\nSUP-YOG-500 Yoghurt 20 EA 4.00 72.00\nTotal AED 138.60"
    assert find_total(text) == Decimal("138.60")


@pytest.mark.parametrize("code,value", [
    ("AED", "63.00"), ("SAR", "759.00"), ("KWD", "46.500"),
    ("USD", "172.00"), ("INR", "5900.00"), ("₹", "5900.00"),
])
def test_currency_codes_are_recognised(code, value):
    assert find_total(f"Total {code} {value}") == Decimal(value)

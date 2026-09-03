"""Cross-document checks, validated against two real Indian fraud judgments.

Every other test in this suite examines a single document. These exist because two
court records say that is the wrong unit — and one of them lets the checks be
scored against a conclusion a Tribunal actually reached.

  NCLT CP (IB)-443/ND/2023, New Delhi Bench-IV (Avik Televentures)
  Delhi High Court CRL.A. 1142/2015 (CBI prosecution)
"""

from __future__ import annotations

import sys
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from verifier.document_set import (  # noqa: E402
    DocumentSet, normalise_number, verify_set,
)
from verifier.models import Invoice, Outcome  # noqa: E402

# Figures as recorded in the NCLT order.
CLAIM = D("18866181")        # ₹1,88,66,181 claimed as operational debt
NINE_TOTAL = D("11726178")   # the nine invoices actually filed
DISPUTED = D("5093032")      # invoice AV/2022-23/028, alleged forged
EIGHT_TOTAL = D("6633146")   # the remainder, below the ₹1 crore floor


def _nclt_case(include_duplicate: bool = False) -> DocumentSet:
    each = (EIGHT_TOTAL / 8).quantize(D("0.01"))
    invoices = [
        Invoice(invoice_number=f"AV/2022-23/{i:03d}",
                invoice_date=f"2022-0{i % 9 + 1}-01", total=each)
        for i in range(20, 28)
    ]
    invoices.append(Invoice(invoice_number="AV/2022-23/028",
                            invoice_date="2022-10-07", total=DISPUTED))
    if include_duplicate:
        invoices.append(Invoice(invoice_number="AV/2022-23/-28",
                                invoice_date="2022-10-07", total=DISPUTED))
    return DocumentSet(invoices=invoices, claimed_total=CLAIM,
                       label="CP (IB)-443/ND/2023")


def _result(results, name):
    return next(r for r in results if r.check == name)


def test_the_case_arithmetic_matches_the_order():
    """Sanity: the reconstruction reflects the numbers the Tribunal recorded."""
    assert EIGHT_TOTAL + DISPUTED == NINE_TOTAL
    assert CLAIM - NINE_TOTAL == D("7140003")
    assert EIGHT_TOTAL < D("10000000") <= NINE_TOTAL


def test_the_unexplained_gap_is_caught():
    """The Tribunal's first ground: the claim exceeds the documents produced.

    ₹1,88,66,181 claimed against ₹1,17,26,178 of invoices.
    """
    r = _result(verify_set(_nclt_case()), "set.claim_matches_documents")
    assert r.outcome is Outcome.FAIL
    assert "7140003" in r.detail


def test_threshold_dependence_points_at_the_disputed_invoice():
    """The documented motive, reproduced from the numbers alone.

    The forged invoice existed to carry the claim over the ₹1 crore floor in
    Section 4 of the IBC. Removing it drops the set to ₹66,33,146 and the petition
    fails — which is what happened.

    The check names that exact document as the one to examine first, without being
    told which was disputed.
    """
    r = _result(verify_set(_nclt_case()), "set.not_threshold_dependent")
    assert r.outcome is Outcome.FAIL
    assert "5093032" in r.detail
    assert "6633146" in r.detail
    assert "1 crore" in r.detail


def test_the_duplicate_numbering_is_caught():
    """The forgery tell itself: two documents, one identifier.

    `AV/2022-23/028` and `AV/2022-23/-28`, same date, same ₹50,93,032.
    """
    r = _result(verify_set(_nclt_case(include_duplicate=True)),
                "set.no_near_duplicate_invoice_numbers")
    assert r.outcome is Outcome.FAIL
    assert "AV/2022-23/028" in r.detail and "AV/2022-23/-28" in r.detail


def test_an_exact_duplicate_number_is_a_hard_failure():
    """Delhi HC CRL.A. 1142/2015, on the supplier's own evidence:

    "the Invoice has unique number, which cannot be repeated in any other Bill
    given to any other Party."

    There is no innocent reading of an exact collision, so this one is HARD.
    """
    ds = DocumentSet(invoices=[
        Invoice(invoice_number="BW/307/2007-2008", total=D("100140")),
        Invoice(invoice_number="BW/307/2007-2008", total=D("100140")),
    ])
    r = _result(verify_set(ds), "set.no_duplicate_invoice_numbers")
    assert r.outcome is Outcome.FAIL
    assert r.severity == "hard"


# ------------------------------------------------------------ false positives

def test_a_consistent_set_passes_everything():
    ds = DocumentSet(
        invoices=[Invoice(invoice_number=f"INV/{i}", invoice_date="2026-04-01",
                          total=D("1000")) for i in range(1, 6)],
        claimed_total=D("5000"))
    assert not [r for r in verify_set(ds) if r.outcome is Outcome.FAIL]


def test_set_checks_are_soft_except_exact_duplicates():
    """A set can be incomplete for innocent reasons — a partial disclosure, a
    filtered date range, a document still in transit."""
    for r in verify_set(_nclt_case()):
        if r.check != "set.no_duplicate_invoice_numbers":
            assert r.severity == "soft", r.check


def test_a_single_document_is_not_judged_as_a_set():
    """One document cannot contradict another. Every set check must abstain.

    The identical-documents check is the exception: with one document there is
    nothing repeated, so PASS is the truthful answer rather than N/A.
    """
    ds = DocumentSet(invoices=[Invoice(invoice_number="INV/1", total=D("500"))])
    for r in verify_set(ds):
        if r.check in ("set.claim_matches_documents",
                       "set.no_identical_documents_to_different_parties"):
            continue
        assert r.outcome is Outcome.NOT_APPLICABLE, r.check


def test_no_claimed_total_means_no_claim_check():
    ds = DocumentSet(invoices=[Invoice(invoice_number="A", total=D("1")),
                               Invoice(invoice_number="B", total=D("2"))])
    assert _result(verify_set(ds), "set.claim_matches_documents").outcome is Outcome.NOT_APPLICABLE


def test_a_set_well_clear_of_a_threshold_is_not_flagged():
    """Threshold dependence must mean 'hinges on one document', not 'is large'."""
    ds = DocumentSet(invoices=[Invoice(invoice_number=f"I{i}", total=D("3000000"))
                               for i in range(10)])
    assert _result(verify_set(ds), "set.not_threshold_dependent").outcome is Outcome.PASS


@pytest.mark.parametrize("a,b,same", [
    ("AV/2022-23/028", "AV/2022-23/-28", True),
    ("INV-001", "INV/1", True),
    ("BW/307/2007-2008", "BW/307/2007-2008", True),
    ("INV/1", "INV/2", False),
    ("AV/2022-23/028", "AV/2023-24/028", False),
])
def test_number_normalisation(a, b, same):
    assert (normalise_number(a) == normalise_number(b)) is same


def test_verify_set_never_raises():
    from verifier.document_set import SET_CHECKS
    ds = DocumentSet(invoices=[Invoice(), Invoice()], claimed_total=None)
    assert len(verify_set(ds)) == len(SET_CHECKS)


# ------------------------------- CCI Suo Motu 01/2020 — identical documents

def test_identical_documents_to_different_parties_is_caught():
    """CCI Suo Motu Case No. 01 of 2020, bid-rigging in UP soil-testing tenders.

    Three supposedly competing bidders produced supplier invoices "identical in
    each and every aspect". No single document was implausible; parties who should
    share nothing shared everything.
    """
    ds = DocumentSet(invoices=[
        Invoice(invoice_number="TTS/119", invoice_date="2017-06-01",
                total=D("245000"), buyer_gstin=b)
        for b in ("09AAACY1111A1Z5", "09AAACS2222B1Z6", "09AAACV3333C1Z7")])
    r = _result(verify_set(ds), "set.no_identical_documents_to_different_parties")
    assert r.outcome is Outcome.FAIL
    assert "3 different counterparties" in r.detail
    assert r.severity == "soft"


def test_the_same_invoice_to_the_same_buyer_is_not_a_collusion_signal():
    """A repeat order, or the same document seen twice, is not three bidders."""
    ds = DocumentSet(invoices=[
        Invoice(invoice_number="TTS/119", invoice_date="2017-06-01",
                total=D("245000"), buyer_gstin="09AAACY1111A1Z5") for _ in range(3)])
    r = _result(verify_set(ds), "set.no_identical_documents_to_different_parties")
    assert r.outcome is Outcome.PASS


def test_different_documents_to_different_parties_pass():
    ds = DocumentSet(invoices=[
        Invoice(invoice_number=f"TTS/{n}", invoice_date="2017-06-01",
                total=D(amt), buyer_gstin=b)
        for n, amt, b in [("119", "245000", "09AAACY1111A1Z5"),
                          ("120", "310000", "09AAACS2222B1Z6")]])
    assert _result(verify_set(ds),
                   "set.no_identical_documents_to_different_parties").outcome is Outcome.PASS


def test_same_amount_and_minute_across_parties_is_caught():
    """Competition Appeal (AT) No. 38 of 2022, verified against the NCLAT record.

    Invoices 7000 (01.07.2017), 7017 (17.07.2017) and 7001 (07.07.2017), all at
    2:37 PM, to three different bidders. The investigator asked "How is the
    invoice submitted by your firm and that of M/s Yash Ornaments having same time
    i.e. 02:37 PM?" and got "I do not know."

    Different numbers AND different dates, so the amount/date/number fingerprint
    misses them. The shared minute is the tell.
    """
    ds = DocumentSet(invoices=[
        Invoice(invoice_number="7000", invoice_date="2017-07-01",
                invoice_time="14:37", total=D("245000"), buyer_gstin="09AAACY1111A1Z5"),
        Invoice(invoice_number="7017", invoice_date="2017-07-17",
                invoice_time="14:37", total=D("245000"), buyer_gstin="09AAACS2222B1Z6"),
        Invoice(invoice_number="7001", invoice_date="2017-07-07",
                invoice_time="14:37", total=D("245000"), buyer_gstin="09AAACV3333C1Z7"),
    ])
    r = _result(verify_set(ds), "set.no_identical_documents_to_different_parties")
    assert r.outcome is Outcome.FAIL
    assert "14:37" in r.detail and "one sitting" in r.detail


def test_same_minute_to_the_same_party_is_not_a_signal():
    """A supplier legitimately raises several invoices for one buyer in a batch."""
    ds = DocumentSet(invoices=[
        Invoice(invoice_number=f"70{i:02d}", invoice_date="2017-07-01",
                invoice_time="14:37", total=D("245000"), buyer_gstin="09AAACY1111A1Z5")
        for i in range(3)])
    assert _result(verify_set(ds),
                   "set.no_identical_documents_to_different_parties").outcome is Outcome.PASS


def test_different_amounts_at_the_same_minute_are_not_flagged():
    ds = DocumentSet(invoices=[
        Invoice(invoice_number="7000", invoice_date="2017-07-01", invoice_time="14:37",
                total=D("245000"), buyer_gstin="09AAACY1111A1Z5"),
        Invoice(invoice_number="7017", invoice_date="2017-07-17", invoice_time="14:37",
                total=D("310000"), buyer_gstin="09AAACS2222B1Z6")])
    assert _result(verify_set(ds),
                   "set.no_identical_documents_to_different_parties").outcome is Outcome.PASS


def test_twelve_invoices_sharing_one_code_is_hard():
    """CAG Jharkhand audit: "12 invoices bearing same code, 20052345B001717"."""
    ds = DocumentSet(invoices=[
        Invoice(invoice_number="20052345B001717", total=D("160000")) for _ in range(12)])
    r = _result(verify_set(ds), "set.no_duplicate_invoice_numbers")
    assert r.outcome is Outcome.FAIL and r.severity == "hard"
    assert "12 times" in r.detail

"""Telling OCR damage apart from forgery.

A checksum failure has two causes: a forged identifier, or a transcription error.
Conflating them accuses honest merchants whose invoice was scanned — precisely the
population this tool exists to serve.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from verifier import verify  # noqa: E402
from verifier.checks.gstin import (  # noqa: E402
    CHARSET, compute_check_digit, is_valid, transcription_repair,
)
from verifier.models import Invoice  # noqa: E402

# Read off a real e-way bill whose OCR also produced "Dolivery", "GHEMBUR",
# "4OOOTI" and "INFOVISIOH".
DAMAGED = "27AABCI5538B1UU"
REPAIRED = "27AABCI5538B1ZU"

SCANS = Path(__file__).resolve().parents[1] / "eval" / "fixtures" / "real_scanned_docs"
EWAYBILL = SCANS / "ewaybill_invoice_merged.pdf"
PURCHASES = SCANS / "computer_purchase_bills.pdf"
MANUAL = SCANS / "sales_invoice_manual.pdf"


def test_the_repaired_gstin_is_actually_valid():
    assert is_valid(REPAIRED)
    assert not is_valid(DAMAGED)


def test_ocr_damage_to_the_conventional_z_is_recognised():
    assert transcription_repair(DAMAGED) == REPAIRED


def test_damage_is_soft_not_a_hard_failure():
    """A scanned but legitimate invoice must not be condemned by its scanner."""
    verdict = verify(Invoice(supplier_gstin=DAMAGED))
    assert not verdict.failures                                   # not condemned
    assert {r.check for r in verdict.signals} == {"gstin_valid.supplier"}


@pytest.mark.parametrize("gstin", [
    "29AAFCD5862R000",     # developer placeholder, three trailing digits
    "27AAPFU0939F1ZX",     # conventional Z, simply the wrong check digit
    "37BZNPM9430M1KL",
])
def test_genuine_check_digit_failures_stay_hard(gstin):
    assert transcription_repair(gstin) is None
    assert verify(Invoice(supplier_gstin=gstin)).failures


def test_a_correct_gstin_is_never_repaired():
    assert transcription_repair("27AAEPM2067P1Z9") is None


def test_a_general_edit_distance_test_would_be_worthless():
    """The measurement that justifies keeping this narrow.

    The check digit constrains only one character in 36, so an invalid GSTIN has
    roughly 14 valid single-edit neighbours out of 525 candidates. "One edit makes
    it valid" is therefore no evidence at all — which is why the repair is
    restricted to position 13, where 'Z' is the convention and not a free variable.
    """
    rng = random.Random(0)
    neighbours = 0
    samples = 40
    for _ in range(samples):
        s = ("27" + "".join(rng.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ", k=5))
             + "".join(rng.choices("0123456789", k=4))
             + rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
             + rng.choice("123456789") + "Z" + rng.choice(CHARSET))
        if is_valid(s):
            continue
        for i in range(15):
            for ch in CHARSET:
                if ch == s[i]:
                    continue
                cand = s[:i] + ch + s[i + 1:]
                if compute_check_digit(cand[:14]) == cand[14]:
                    neighbours += 1
    assert neighbours / samples > 5, "expected many valid neighbours; the narrow rule is the point"


# --------------------------------------------------- against the real documents

pytest.importorskip("pdfplumber")
from verifier.extract import GSTIN_IN_TEXT, text_layer  # noqa: E402


def _gstins(path: Path):
    text, _ = text_layer(path.read_bytes())
    return list(dict.fromkeys(GSTIN_IN_TEXT.findall(text)))


@pytest.mark.skipif(not EWAYBILL.exists(), reason="fixture absent")
def test_the_damaged_gstin_is_actually_in_the_real_document():
    """Not a transcribed string — read out of the scan itself."""
    assert DAMAGED in _gstins(EWAYBILL)


@pytest.mark.skipif(not EWAYBILL.exists(), reason="fixture absent")
def test_the_surrounding_ocr_is_visibly_degraded():
    """The evidence that this is a scanner and not a forger."""
    text, _ = text_layer(EWAYBILL.read_bytes())
    for damaged_word in ("Dolivery", "GHEMBUR", "4OOOTI", "INFOVISIOH"):
        assert damaged_word in text


@pytest.mark.skipif(not EWAYBILL.exists(), reason="fixture absent")
def test_the_real_scan_is_not_hard_flagged():
    """A legitimate scanned document must survive its own scanner."""
    from verifier.pdfstruct import analyze
    verdict = verify(Invoice(supplier_gstin=DAMAGED), pdf=analyze(EWAYBILL.read_bytes()))
    assert not verdict.failures
    assert verdict.signals


@pytest.mark.skipif(not PURCHASES.exists(), reason="fixture absent")
def test_real_purchase_bundle_yields_only_valid_gstins():
    found = _gstins(PURCHASES)
    assert found, "no GSTIN extracted"
    assert all(is_valid(g) for g in found), [g for g in found if not is_valid(g)]


@pytest.mark.skipif(not MANUAL.exists(), reason="fixture absent")
def test_a_document_with_no_gstin_produces_no_false_hits():
    """A true negative: an ERP manual is not an invoice and has no GSTIN to find."""
    assert _gstins(MANUAL) == []

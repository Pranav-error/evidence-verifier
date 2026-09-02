"""Validation against REAL government-format data.

The signed QR in eval/fixtures/ is the sample published in NIC's own e-invoice
API sandbox documentation for the Generate IRN endpoint. It is the authentic IRP
wire format -- header, nested payload, RS256 signature -- not something this
project constructed.

Everything else in this suite tests the verifier against documents the project
generated. This file tests it against the government's.
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from verifier.checks.gstin import GSTIN_RE, compute_check_digit, is_valid  # noqa: E402
from verifier.checks.qr import IRN_RE, parse_signed_qr  # noqa: E402

FIXTURE = Path(__file__).resolve().parents[1] / "eval" / "fixtures" / "nic_sandbox_qr.txt"


@pytest.fixture(scope="module")
def payload():
    return parse_signed_qr(FIXTURE.read_text().strip())


def test_parses_the_real_irp_wire_format(payload):
    """The IRP nests the invoice as a JSON *string* under "data", with iss "NIC"."""
    assert payload is not None


@pytest.mark.parametrize("field,expected", [
    ("SellerGstin", "37ARZPT4384Q1MT"),
    ("BuyerGstin", "11AAACT3904F1ZZ"),
    ("DocNo", "DD-20200804-9"),
    ("DocTyp", "INV"),
    ("DocDt", "04/08/2020"),
    ("ItemCnt", 3),
    ("MainHsnCode", "1001"),
])
def test_every_qr_field_extracted(payload, field, expected):
    assert payload.get_ci(field) == expected


def test_total_arrives_as_a_json_number_not_a_string(payload):
    """TotInvVal is unquoted in the real payload. Decimal conversion must cope."""
    raw = payload.get_ci("TotInvVal")
    assert isinstance(raw, (int, float))
    assert Decimal(str(raw)) == Decimal("7776.3")


def test_real_irn_is_64_hex(payload):
    """Confirms the 64-character SHA-256 length against a government sample.

    An earlier note in this repo recorded 32, from a search summary. This is why
    primary sources matter.
    """
    irn = str(payload.get_ci("Irn"))
    assert len(irn) == 64
    assert IRN_RE.match(irn)


def test_checksum_validates_a_real_government_gstin(payload):
    """The buyer GSTIN in NIC's sample passes our independently computed check digit."""
    gstin = str(payload.get_ci("BuyerGstin"))
    assert compute_check_digit(gstin[:14]) == gstin[14]
    assert is_valid(gstin)


def test_nic_sample_seller_gstin_is_not_checksum_valid(payload):
    """NIC's sandbox seller GSTIN is a fabricated test value, and is rejected.

    It carries 'M' where the convention is 'Z', AND fails the check digit (expects
    'X', carries 'T'). The shape check is deliberately loose at position 13 — the
    checksum is what rejects this, not a structural assumption.
    """
    gstin = str(payload.get_ci("SellerGstin"))
    assert GSTIN_RE.match(gstin)                    # shape accepted
    assert compute_check_digit(gstin[:14]) != gstin[14]
    assert not is_valid(gstin)                      # checksum rejects it


def test_position_13_is_a_convention_not_a_hard_requirement():
    """A GSTIN with a non-Z registration character still gets a fair checksum test."""
    base = "27AAPFU0939F1Y"
    assert GSTIN_RE.match(base + compute_check_digit(base))
    assert is_valid(base + compute_check_digit(base))

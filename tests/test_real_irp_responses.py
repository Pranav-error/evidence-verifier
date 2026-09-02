"""Two independent real IRP responses, from separate public repositories.

Both carry `iss: "NIC"` and the dual-JWS structure the Invoice Registration Portal
returns. They are developer test payloads rather than issued invoices, so their
GSTINs are placeholders — but the wire format and the arithmetic are real, and both
exposed a gap the earlier corpora did not.
"""

from __future__ import annotations

import base64
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from verifier import verify  # noqa: E402
from verifier.checks.gstin import is_valid  # noqa: E402
from verifier.checks.qr import parse_signed_qr  # noqa: E402
from verifier.gstn_schema import from_payload  # noqa: E402
from verifier.models import Outcome  # noqa: E402

DIR = Path(__file__).resolve().parents[1] / "eval" / "fixtures" / "irp_responses"
JWS = re.compile(r"eyJ[A-Za-z0-9_\-]{20,}\.eyJ[A-Za-z0-9_\-]{40,}\.[A-Za-z0-9_\-]{40,}")


def _jws_payloads(stem: str):
    text = (DIR / f"{stem}.json").read_text(encoding="utf-8", errors="replace")
    return [p for p in (parse_signed_qr(h) for h in JWS.findall(text)) if p]


def _invoice_payload(stem: str):
    return next(p for p in _jws_payloads(stem) if p.get_ci("ValDtls") is not None)


def _qr_payload(stem: str):
    return next(p for p in _jws_payloads(stem) if p.get_ci("TotInvVal") is not None)


STEMS = ["irp_response_a", "irp_response_b"]


@pytest.mark.parametrize("stem", STEMS)
def test_both_jws_documents_parse(stem):
    """The IRP returns a SignedInvoice and a SignedQRCode; both must decode."""
    assert len(_jws_payloads(stem)) == 2


@pytest.mark.parametrize("stem", STEMS)
def test_issuer_is_nic(stem):
    text = (DIR / f"{stem}.json").read_text(encoding="utf-8", errors="replace")
    for h in JWS.findall(text):
        seg = h.split(".")[1]
        raw = json.loads(base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4)))
        assert raw.get("iss") == "NIC"


@pytest.mark.parametrize("stem", STEMS)
def test_arithmetic_reconciles_including_cess(stem):
    """REGRESSION — the gap these two payloads exposed.

    Compensation cess and state cess are levied on top of GST on select goods and
    carried as separate ValDtls fields. With no cess term the reconciliation was
    747.50 short on one invoice and 1,711.40 on the other.
    """
    inv = from_payload(dict(_invoice_payload(stem)))
    result = next(r for r in verify(inv).results if r.check == "tax_reconciles_to_total")
    assert result.outcome is Outcome.PASS, result.detail
    assert "cess" in result.detail


def test_cess_is_excluded_from_the_gst_slab_check():
    """Cess rates are unrelated to the GST slabs.

    Folding cess into the effective rate would push it off every slab and flag
    legitimate cess-bearing invoices — tobacco, coal, aerated drinks, vehicles.
    """
    inv = from_payload(dict(_invoice_payload("irp_response_a")))
    assert inv.cess == Decimal("747.5")
    assert inv.tax_total == Decimal("747.5")      # GST only
    assert inv.cess_total == Decimal("747.5")
    result = next(r for r in verify(inv).results if r.check == "tax_rate_on_a_real_slab")
    assert result.outcome is Outcome.PASS, result.detail


@pytest.mark.parametrize("stem", STEMS)
def test_qr_payload_carries_the_nine_signed_fields(stem):
    p = _qr_payload(stem)
    for field in ("SellerGstin", "BuyerGstin", "DocNo", "DocTyp", "DocDt",
                  "TotInvVal", "ItemCnt", "MainHsnCode", "Irn"):
        assert p.get_ci(field) is not None, field


@pytest.mark.parametrize("stem", STEMS)
def test_irn_is_64_hex_in_both(stem):
    assert len(str(_qr_payload(stem).get_ci("Irn"))) == 64


@pytest.mark.parametrize("stem", STEMS)
def test_signed_qr_total_matches_the_signed_invoice(stem):
    """Two independently signed documents agreeing — the trap, inside one response."""
    qr_total = Decimal(str(_qr_payload(stem).get_ci("TotInvVal")))
    assert from_payload(dict(_invoice_payload(stem))).total == qr_total


def test_developer_placeholder_gstins_are_rejected():
    """These are fabricated test values and the check digit says so.

    `29AAFCD5862R000` ends in three digits — no real GSTIN does.
    """
    for gstin in ("37BZNPM9430M1KL", "03BZNPM9430M1KL",
                  "29AAFCD5862R000", "29AWGPV7107B1Z1"):
        assert not is_valid(gstin)


def test_real_registered_entity_gstins_are_accepted():
    """The other side of the same check: seven GSTINs of real registered entities.

    Together with the test above, a clean separation on real data — 7/7 real pass,
    4/4 placeholders fail.
    """
    for gstin in ("29AAFCC9980M1ZR", "29AADCG4992P1ZP", "27AAEFP4570C1ZE",
                  "33AABCR0347P1ZA", "06AAMCS8709B1ZA", "29AAACK5675N1ZU",
                  "29AEEPL0813J1ZK"):
        assert is_valid(gstin), gstin

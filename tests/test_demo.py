"""The demo is a deliverable, so it gets tests.

`demo.py` is what gets recorded. A silent break in it — a check that stops firing,
an escalation step that no longer removes a failure — would not show up in any
other test and would be discovered on camera.
"""

from __future__ import annotations

import copy
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

pytest.importorskip("PIL")
pytest.importorskip("qrcode")

from demo import FAKE, REAL, base_invoice  # noqa: E402
from verifier import verify  # noqa: E402
from verifier.models import Clearance  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def test_the_authentic_invoice_is_cleared():
    """The baseline must be clean, or the escalation has nothing to escalate from."""
    verdict = verify(base_invoice())
    assert not verdict.failures, [r.detail for r in verdict.failures]
    assert verdict.clearance() is Clearance.CLEARED


def test_baseline_matches_the_governments_signed_values():
    """The demo invoice must be the one NIC actually signed, not a lookalike."""
    from verifier.checks.qr import parse_signed_qr

    inv = base_invoice()
    payload = parse_signed_qr(inv.qr_payload)
    assert Decimal(str(payload.get_ci("TotInvVal"))) == inv.total == REAL
    assert payload.get_ci("DocNo") == inv.invoice_number
    assert payload.get_ci("BuyerGstin") == inv.buyer_gstin


def test_each_move_removes_exactly_the_failure_it_targets():
    """The escalation only lands if every step visibly closes one door."""
    inv = base_invoice(); inv.total = FAKE
    def failed(i):
        return {r.check for r in verify(i).failures}

    after_1 = failed(inv)
    assert {"qr_total_matches_printed", "tax_reconciles_to_total",
            "words_match_numeral", "text_layer_matches_printed"} <= after_1

    inv = copy.deepcopy(inv); inv.text_layer_total = FAKE
    after_2 = failed(inv)
    assert "text_layer_matches_printed" not in after_2

    inv = copy.deepcopy(inv)
    inv.amount_in_words = "Rupees Nine Thousand Seven Hundred Seventy Six Only"
    after_3 = failed(inv)
    assert "words_match_numeral" not in after_3

    inv = copy.deepcopy(inv); inv.subtotal = Decimal("7970.00")
    after_4 = failed(inv)
    assert "tax_reconciles_to_total" not in after_4

    # Only the government signature is left standing.
    assert after_4 == {"qr_total_matches_printed"}


def test_the_punchline_holds():
    """Move 6: nothing fails, and it is still not cleared."""
    inv = base_invoice()
    inv.total = FAKE
    inv.text_layer_total = FAKE
    inv.amount_in_words = "Rupees Nine Thousand Seven Hundred Seventy Six Only"
    inv.subtotal = Decimal("7970.00")
    inv.qr_payload = None

    verdict = verify(inv)
    assert not verdict.failures                              # nothing contradicted
    assert not verdict.anchors_present()                     # no external evidence
    assert verdict.clearance() is Clearance.INSUFFICIENT     # and never cleared


def test_the_payment_anchor_closes_it():
    inv = base_invoice()
    inv.total = FAKE
    inv.subtotal = Decimal("7970.00")
    inv.qr_payload = None
    inv.payment_amount = REAL
    inv.payment_is_full_settlement = True

    assert "total_matches_payment_record" in {r.check for r in verify(inv).failures}


def test_the_demo_runs_end_to_end():
    """It must actually execute, not merely import."""
    result = subprocess.run(
        [sys.executable, "demo.py", "--auto"],
        cwd=ROOT, capture_output=True, text=True, timeout=180,
    )
    assert result.returncode == 0, result.stderr[-800:]
    out = result.stdout
    for marker in ("AUTHENTIC", "MOVE 1", "MOVE 6", "INSUFFICIENT",
                   "I verify the facts, not the pixels"):
        assert marker in out, marker

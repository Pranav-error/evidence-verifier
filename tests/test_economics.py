"""The false-positive cost model.

Track 02's bar is "honest metrics including false-positive cost". A rate is not a
cost, so this converts measured behaviour into review load and money — and these
tests exist mostly to stop the narrative and the arithmetic drifting apart.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from eval.economics import (  # noqa: E402
    ABSTAIN_AUTHENTIC, ESCAPE_MATERIAL, FLAG_RATE_AUTHENTIC,
    Economics, break_even_fraud_rate, model, rupees,
)


def test_measured_constants_match_the_experiments():
    """These must track eval/pdf_coverage.py and eval/adversary.py."""
    assert FLAG_RATE_AUTHENTIC == 0.0
    assert ABSTAIN_AUTHENTIC == 0.095
    assert ESCAPE_MATERIAL == 0.0


def test_no_genuine_document_is_wrongly_accused():
    """The measured flag rate is zero, so the false-positive COST is zero."""
    r = model(Economics())
    assert r["wrongly_flagged"] == 0
    assert r["verified_loss"] == 0


def test_abstention_is_the_only_cost_the_tool_introduces():
    """9.5% of genuine documents reach a human. That is the real price paid."""
    e = Economics()
    r = model(e)
    assert r["to_review"] == pytest.approx(r["genuine"] * ABSTAIN_AUTHENTIC + r["caught"])
    assert r["verified_review"] == pytest.approx(r["to_review"] * e.review_cost)


def test_auto_cleared_share_matches_the_measured_rate():
    r = model(Economics())
    assert r["auto_cleared"] / r["genuine"] == pytest.approx(1 - ABSTAIN_AUTHENTIC)


def test_break_even_is_computed_not_asserted():
    """REGRESSION — an earlier draft claimed break-even sat "below roughly 0.5%".

    The sensitivity table printed directly beneath it showed a net saving of over
    three lakh at 0.2% — contradicting the prose by an order of magnitude. The
    real figure is about 0.046%. Solved by bisection so the two cannot disagree.
    """
    be = break_even_fraud_rate(Economics())
    assert be is not None
    assert 0.0003 < be < 0.001, be
    assert model(Economics(fraud_rate=be * 1.5))["net"] > 0
    assert model(Economics(fraud_rate=be * 0.5))["net"] < 0


def test_net_saving_rises_with_the_fraud_rate():
    nets = [model(Economics(fraud_rate=f))["net"] for f in (0.002, 0.01, 0.05)]
    assert nets == sorted(nets)


def test_net_saving_falls_as_review_gets_slower():
    nets = [model(Economics(minutes_per_manual_review=m))["net"] for m in (3, 6, 20)]
    assert nets == sorted(nets, reverse=True)


def test_every_assumption_is_a_parameter():
    """Nothing about the merchant's economics may be hard-coded."""
    e = Economics()
    for field in ("disputes", "docs_per_dispute", "minutes_per_manual_review",
                  "analyst_cost_per_hour", "fraud_rate", "avg_disputed_amount",
                  "representment_fee", "wrongful_denial_cost"):
        assert hasattr(e, field), field


@pytest.mark.parametrize("value,expected", [
    (750, "₹750"), (127_000, "₹1.27 L"), (11_400_000, "₹1.14 cr"),
])
def test_indian_number_formatting(value, expected):
    assert rupees(value) == expected

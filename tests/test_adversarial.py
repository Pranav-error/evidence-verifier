"""Randomised adversarial search, and the per-fact anchoring it forced.

The hand-picked coverage matrix is a design document: the same person wrote the
attacks and the checks. These tests compose mutations at RANDOM across every field
a forger could touch and assert on what survives.
"""

from __future__ import annotations

import copy
import random
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.adversary import MAGNITUDES, MUTATIONS  # noqa: E402
from eval.generate_authentic import generate  # noqa: E402
from verifier import verify  # noqa: E402
from verifier.models import Clearance  # noqa: E402

MATERIAL = Decimal("1")


def _search(trials: int, seed: int):
    rng = random.Random(seed)
    pool = generate(120, seed=seed)
    counts: Counter[str] = Counter()
    escapes: Counter[str] = Counter()

    for _ in range(trials):
        base = rng.choice(pool)
        inv = copy.deepcopy(base)
        touched = False
        for _ in range(rng.randint(1, 4)):
            if rng.choice(MUTATIONS)(inv, rng, rng.choice(MAGNITUDES)):
                touched = True
        if not touched or inv == base:
            continue

        overstated = (inv.total is not None and base.total is not None
                      and inv.total - base.total > MATERIAL)
        kind = "material" if overstated else "other"
        counts[kind] += 1
        if verify(inv).clearance() is Clearance.CLEARED:
            escapes[kind] += 1
    return counts, escapes


def test_no_material_overclaim_is_ever_cleared():
    """The load-bearing recall claim, against attacks nobody designed.

    A document whose stated total exceeds the original by more than the rounding
    tolerance is a real forgery — money has moved. None may be CLEARED.
    """
    counts, escapes = _search(trials=2500, seed=7)
    assert counts["material"] > 300, "search did not produce enough real forgeries"
    assert escapes["material"] == 0, f"{escapes['material']} material overclaims cleared"


def test_the_search_actually_explores():
    """A search that only finds what it was told to find proves nothing."""
    counts, _ = _search(trials=1200, seed=11)
    assert sum(counts.values()) > 800
    assert counts["other"] > 100


# ------------------------------------------------------- per-fact anchoring

def _with_payment_no_qr():
    return next(i for i in generate(60, seed=5)
                if i.payment_amount and not i.qr_payload)


def test_a_payment_record_anchors_only_the_amount():
    """REGRESSION — the flaw the random search found.

    Anchoring was treated as per-document: any external anchor cleared the whole
    document. But a payment record corroborates the TOTAL and nothing else, so a
    backdated invoice whose amount matched its payment was being cleared with
    nothing having verified the date.
    """
    v = verify(_with_payment_no_qr())
    assert v.anchored_facts() == {"amount"}
    assert "date" in v.unverified_facts()
    assert "invoice_number" in v.unverified_facts()


def test_a_signed_qr_anchors_every_fact():
    """The QR signs six fields, so it corroborates all of them."""
    inv = next(i for i in generate(60, seed=5) if i.qr_payload)
    v = verify(inv)
    assert v.unverified_facts() == []
    assert {"amount", "supplier", "buyer", "date",
            "invoice_number", "line_count"} <= v.anchored_facts()


def test_backdating_is_reported_as_unverified_not_silently_cleared():
    """CLEARED is a claim about the amount. It must not be read as more."""
    inv = _with_payment_no_qr()
    inv.invoice_date = "2026-01-01"
    v = verify(inv)
    assert v.clearance() is Clearance.CLEARED       # the amount does still agree
    assert "date" in v.unverified_facts()           # and the date was never checked


def test_clearance_requires_the_amount_specifically():
    """Anchoring some other fact must not clear a document on its own."""
    inv = _with_payment_no_qr()
    inv.payment_amount = None
    inv.payment_is_full_settlement = None
    v = verify(inv)
    assert "amount" not in v.anchored_facts()
    assert v.clearance() is Clearance.INSUFFICIENT

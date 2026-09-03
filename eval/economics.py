"""False-positive cost and review load — the track's stated bar, in money.

Track 02 asks for "honest metrics including false-positive cost". A rate is not a
cost. 0.00% false positives means nothing to a merchant until it is expressed as
what they pay and what they save.

HONESTY OF THIS MODEL
---------------------
Two kinds of number go in, and they are kept visibly separate:

  MEASURED   the verifier's behaviour, from this repo's own experiments —
             flag rate, abstention rate, escape rate on material overclaims
  ASSUMED    the merchant's economics — review cost, dispute volume, the cost
             of a wrongly denied refund. This project does not have Razorpay's
             real figures, so they are PARAMETERS with defensible defaults, and
             every output is labelled with which inputs drove it.

The output is therefore the SHAPE of the economics, not a revenue claim. A
sensitivity sweep is printed precisely so nobody mistakes an assumption for a
finding.

    python eval/economics.py --disputes 10000
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


# ------------------------------------------------------------------- MEASURED
# Every figure here is produced by an experiment in this repository.
FLAG_RATE_AUTHENTIC = 0.0000   # eval/pdf_coverage.py — 0 of 400 authentic flagged
ABSTAIN_AUTHENTIC = 0.095      # eval/pdf_coverage.py — 9.5% INSUFFICIENT
ESCAPE_MATERIAL = 0.0000       # eval/adversary.py — 0 of 2,302 overclaims cleared


@dataclass
class Economics:
    """ASSUMED merchant-side costs. Every one is a parameter, not a finding."""

    disputes: int = 10_000
    docs_per_dispute: float = 2.5      # Razorpay Disputes API: min 1, usually several
    minutes_per_manual_review: float = 6.0
    analyst_cost_per_hour: float = 450.0     # ₹, loaded cost of a risk-ops reviewer
    fraud_rate: float = 0.02           # share of evidence documents that are forged
    avg_disputed_amount: float = 8_500.0     # ₹
    representment_fee: float = 750.0   # ₹, cost of contesting and losing
    wrongful_denial_cost: float = 2_500.0    # ₹, denied legitimate refund:
                                             # goodwill, escalation, regulatory exposure

    @property
    def documents(self) -> float:
        return self.disputes * self.docs_per_dispute

    @property
    def review_cost(self) -> float:
        return self.minutes_per_manual_review / 60 * self.analyst_cost_per_hour


def model(e: Economics) -> dict:
    n = e.documents
    forged = n * e.fraud_rate
    genuine = n - forged

    # --- baseline: no verification. Every document is trusted.
    #     Forged evidence is submitted, the representment fails, and the
    #     disputed amount is lost on top of the fee.
    baseline_loss = forged * (e.avg_disputed_amount + e.representment_fee)
    baseline_review = 0.0

    # --- with the verifier
    caught = forged * (1 - ESCAPE_MATERIAL)
    missed = forged - caught
    wrongly_flagged = genuine * FLAG_RATE_AUTHENTIC
    to_review = genuine * ABSTAIN_AUTHENTIC + caught + wrongly_flagged

    verified_loss = (missed * (e.avg_disputed_amount + e.representment_fee)
                     + wrongly_flagged * e.wrongful_denial_cost)
    verified_review = to_review * e.review_cost

    return {
        "documents": n, "forged": forged, "genuine": genuine,
        "caught": caught, "missed": missed, "wrongly_flagged": wrongly_flagged,
        "to_review": to_review,
        "auto_cleared": genuine * (1 - ABSTAIN_AUTHENTIC - FLAG_RATE_AUTHENTIC),
        "baseline_loss": baseline_loss, "baseline_review": baseline_review,
        "verified_loss": verified_loss, "verified_review": verified_review,
        "net": (baseline_loss + baseline_review) - (verified_loss + verified_review),
        "review_hours": to_review * e.minutes_per_manual_review / 60,
    }


def break_even_fraud_rate(e: Economics) -> float | None:
    """The fraud rate at which net saving reaches zero.

    Solved by bisection rather than asserted. An earlier draft of this file
    claimed break-even sat "below roughly 0.5%" — and the sensitivity table
    printed directly beneath it showed a net saving of over three lakh at 0.2%,
    contradicting the claim by an order of magnitude. Computed here so the two
    cannot disagree again.
    """
    lo, hi = 0.0, 1.0
    if model(Economics(**{**e.__dict__, "fraud_rate": hi}))["net"] < 0:
        return None
    if model(Economics(**{**e.__dict__, "fraud_rate": lo}))["net"] > 0:
        return None
    for _ in range(60):
        mid = (lo + hi) / 2
        if model(Economics(**{**e.__dict__, "fraud_rate": mid}))["net"] < 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def rupees(x: float) -> str:
    if abs(x) >= 1e7:
        return f"₹{x/1e7:,.2f} cr"
    if abs(x) >= 1e5:
        return f"₹{x/1e5:,.2f} L"
    return f"₹{x:,.0f}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--disputes", type=int, default=10_000)
    ap.add_argument("--fraud-rate", type=float, default=0.02)
    args = ap.parse_args()

    e = Economics(disputes=args.disputes, fraud_rate=args.fraud_rate)
    r = model(e)

    print(f"\nFALSE-POSITIVE COST AND REVIEW LOAD")
    print(f"{args.disputes:,} disputes · {r['documents']:,.0f} evidence documents\n")

    print("MEASURED — from this repository's experiments")
    print(f"  authentic documents wrongly flagged   {FLAG_RATE_AUTHENTIC:>8.2%}   eval/pdf_coverage.py")
    print(f"  authentic documents sent to review    {ABSTAIN_AUTHENTIC:>8.2%}   eval/pdf_coverage.py")
    print(f"  material overclaims cleared in error  {ESCAPE_MATERIAL:>8.2%}   eval/adversary.py\n")

    print("ASSUMED — merchant economics, parameters not findings")
    print(f"  review cost per document              {rupees(e.review_cost):>10}"
          f"   ({e.minutes_per_manual_review:g} min @ ₹{e.analyst_cost_per_hour:,.0f}/hr)")
    print(f"  forged share of evidence              {e.fraud_rate:>9.1%}")
    print(f"  avg disputed amount                   {rupees(e.avg_disputed_amount):>10}")
    print(f"  cost of a wrongly denied refund       {rupees(e.wrongful_denial_cost):>10}\n")

    print("OUTCOME")
    print(f"  auto-cleared, no human time           {r['auto_cleared']:>10,.0f}"
          f"   ({r['auto_cleared']/r['genuine']:.1%} of genuine)")
    print(f"  routed to a reviewer                  {r['to_review']:>10,.0f}"
          f"   ({r['review_hours']:,.0f} analyst-hours)")
    print(f"  forged documents caught               {r['caught']:>10,.0f}")
    print(f"  forged documents missed               {r['missed']:>10,.0f}")
    print(f"  genuine documents wrongly accused     {r['wrongly_flagged']:>10,.0f}"
          f"   <- the false-positive COST is {rupees(r['wrongly_flagged']*e.wrongful_denial_cost)}\n")

    print(f"  loss without verification             {rupees(r['baseline_loss']):>12}")
    print(f"  loss with verification                {rupees(r['verified_loss']):>12}")
    print(f"  review cost introduced                {rupees(r['verified_review']):>12}")
    print(f"  {'net':<38}{rupees(r['net']):>12}\n")

    print("SENSITIVITY — the assumptions moved, so nobody mistakes one for a finding")
    print(f"  {'fraud rate':<14}{'net':>14}{'review hrs':>12}")
    for fr in (0.002, 0.005, 0.01, 0.02, 0.05):
        rr = model(Economics(disputes=args.disputes, fraud_rate=fr))
        print(f"  {fr:<13.1%}{rupees(rr['net']):>14}{rr['review_hours']:>12,.0f}")

    print(f"\n  {'review minutes':<14}{'net':>14}{'review cost':>14}")
    for m in (3, 6, 12, 20):
        rr = model(Economics(disputes=args.disputes, fraud_rate=args.fraud_rate,
                             minutes_per_manual_review=m))
        print(f"  {m:<14g}{rupees(rr['net']):>14}{rupees(rr['verified_review']):>14}")

    be = break_even_fraud_rate(e)
    print(f"\nBREAK-EVEN — computed, not guessed")
    if be is None:
        print("  No fraud rate in (0, 100%) makes this cost more than it saves.")
    else:
        print(f"  Net turns negative below a fraud rate of {be:.3%}.")
        print(f"  Below that the analyst time costs more than the fraud avoided.")
    print("  Worth knowing before deploying it, and the reason the ABSTENTION rate")
    print("  matters as much as the detection rate: abstention is the only term here")
    print("  that consumes human hours on documents that turn out to be fine.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

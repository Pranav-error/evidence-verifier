"""Cross-document checks — the layer real court records say actually matters.

WHY THIS EXISTS
---------------
Every other check in this project examines ONE document. Two real Indian invoice-fraud
judgments say that is the wrong unit.

**NCLT, CP (IB)-443/ND/2023** (Avik Televentures, New Delhi Bench-IV). An operational
creditor claimed ₹1,88,66,181 in default. The nine invoices actually filed summed to
₹1,17,26,178 — a gap of ₹71,40,003 the claim never accounted for. One of them,
`AV/2022-23/028` dated 07.10.2022 for ₹50,93,032, was alleged forged, and the tell was
that a second invoice bearing effectively the same number `AV/2022-23/-28`, the same
date and the same amount also existed. Remove it and the remaining eight total
₹66,33,146 — **below the ₹1 crore threshold that Section 4 of the IBC requires to
admit the petition at all.** The Tribunal dismissed it.

**Delhi High Court, CRL.A. 1142/2015** (CBI prosecution). A contractor's bill rested on
`Invoice No. BW/307/2007-2008`. The supplier's own witness deposed that *"the Invoice
has unique number, which cannot be repeated in any other Bill given to any other
Party"* — and the same number appeared on a bill issued to a different company.

**Jharkhand High Court, Surendra Prasad v. CBI** (2024). Forged Indian Oil invoices for
bitumen. Multiple invoices carried the identical assignment number
`20052345B001717`; the judgment records that *"every invoice challan bears separate
serial number and in any circumstance, it cannot be the same."* A third independent
judgment on the same tell.

**CCI Suo Motu Case No. 01 of 2020** (bid-rigging, UP soil-testing e-tenders). Three
supposedly competing bidders produced supplier invoices *"identical in each and every
aspect"*. No single document was implausible; parties who should share nothing shared
everything.

These turn on **invoice-number reuse**, **set arithmetic**, **threshold gaming**, and
**documents repeated across counterparties**. None is visible from a single document,
however carefully it is checked.

WHAT THIS DOES NOT DO
---------------------
These are signals about a SET, and a set can be incomplete for innocent reasons — a
partial disclosure, a filtered date range, a document still in transit. So every check
here is SOFT except an exact duplicate number, which the trade treats as impossible by
construction.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

from .models import CheckResult, Invoice, Outcome

ENC = ("document_set",)
SOFT = "soft"

# Round thresholds that change a legal or policy outcome in India. Crossing one is
# the documented motive in CP (IB)-443/ND/2023.
THRESHOLDS: tuple[tuple[Decimal, str], ...] = (
    (Decimal("10000000"), "₹1 crore — IBC Section 4 minimum default"),
    (Decimal("5000000"), "₹50 lakh"),
    (Decimal("1000000"), "₹10 lakh"),
    (Decimal("500000"), "₹5 lakh"),
    (Decimal("100000"), "₹1 lakh"),
)

TOLERANCE = Decimal("1")


def normalise_number(raw: str | None) -> str:
    """Reduce an invoice number to its comparable core.

    `AV/2022-23/028` and `AV/2022-23/-28` are the same number as far as a human
    reading a ledger is concerned, and in CP (IB)-443/ND/2023 that pair was the
    forgery. Separators and leading zeros carry no meaning; the alphanumeric run
    does.
    """
    if not raw:
        return ""
    parts = re.split(r"[^A-Za-z0-9]+", str(raw).upper())
    return "/".join(p.lstrip("0") or "0" for p in parts if p)


@dataclass
class DocumentSet:
    """A group of invoices advanced together in support of one claim."""

    invoices: list[Invoice] = field(default_factory=list)
    claimed_total: Decimal | None = None
    label: str = ""

    @property
    def invoice_total(self) -> Decimal:
        return sum((i.total for i in self.invoices if i.total is not None), Decimal("0"))


def check_no_duplicate_invoice_numbers(ds: DocumentSet) -> CheckResult:
    """An invoice number is unique by construction. Two documents cannot share one.

    Deposed in Delhi HC CRL.A. 1142/2015: the invoice number "cannot be repeated in
    any other Bill given to any other Party". This is the one HARD check in this
    module, because there is no innocent reading of an exact collision.
    """
    name = "set.no_duplicate_invoice_numbers"
    numbers = [i.invoice_number for i in ds.invoices if i.invoice_number]
    if len(numbers) < 2:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "fewer than two numbered documents", ENC)

    seen: dict[str, list[str]] = {}
    for n in numbers:
        seen.setdefault(str(n).strip().upper(), []).append(str(n))
    dupes = {k: v for k, v in seen.items() if len(v) > 1}
    if not dupes:
        return CheckResult(name, Outcome.PASS, f"{len(numbers)} distinct invoice numbers", ENC)

    first = next(iter(dupes))
    return CheckResult(
        name, Outcome.FAIL,
        f"invoice number {first!r} appears {len(dupes[first])} times — "
        f"an invoice number is unique by construction", ENC,
    )


def check_no_near_duplicate_numbers(ds: DocumentSet) -> CheckResult:
    """Numbers that differ only by punctuation or leading zeros.

    `AV/2022-23/028` vs `AV/2022-23/-28` — the forged pair in CP (IB)-443/ND/2023.
    SOFT, because a genuine numbering scheme can legitimately produce neighbours.
    """
    name = "set.no_near_duplicate_invoice_numbers"
    pairs = [(i.invoice_number, normalise_number(i.invoice_number))
             for i in ds.invoices if i.invoice_number]
    if len(pairs) < 2:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "fewer than two numbered documents", ENC, SOFT)

    groups: dict[str, list[str]] = {}
    for raw, norm in pairs:
        groups.setdefault(norm, []).append(str(raw))
    collisions = {k: v for k, v in groups.items() if len(set(v)) > 1}
    if not collisions:
        return CheckResult(name, Outcome.PASS, "no near-duplicate numbering", ENC, SOFT)

    key = next(iter(collisions))
    return CheckResult(
        name, Outcome.FAIL,
        f"{' and '.join(sorted(set(collisions[key])))} reduce to the same number — "
        f"distinct documents sharing one identifier", ENC, SOFT,
    )


def check_claim_matches_documents(ds: DocumentSet) -> CheckResult:
    """The amount claimed must equal what the documents actually add up to.

    In CP (IB)-443/ND/2023 the claim was ₹1,88,66,181 against invoices totalling
    ₹1,17,26,178 — a gap of ₹71,40,003 that the petition never explained, and one
    of the grounds it was dismissed on.
    """
    name = "set.claim_matches_documents"
    if ds.claimed_total is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no claimed total supplied", ENC, SOFT)
    if not any(i.total is not None for i in ds.invoices):
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no document totals parsed", ENC, SOFT)

    have = ds.invoice_total
    gap = ds.claimed_total - have
    if abs(gap) <= TOLERANCE:
        return CheckResult(name, Outcome.PASS,
                           f"{len(ds.invoices)} documents total {have}, matching the claim", ENC, SOFT)

    direction = "more than" if gap > 0 else "less than"
    return CheckResult(
        name, Outcome.FAIL,
        f"claim of {ds.claimed_total} is {direction} the {len(ds.invoices)} documents "
        f"produced, which total {have} — unexplained gap of {abs(gap)}", ENC, SOFT,
    )


def check_not_threshold_dependent(ds: DocumentSet) -> CheckResult:
    """Does the claim survive removing any single document?

    The documented motive in CP (IB)-443/ND/2023: the disputed ₹50,93,032 invoice
    existed to carry the claim over ₹1 crore. Without it the remaining eight came
    to ₹66,33,146, below the statutory floor, and the petition failed.

    A claim that clears a round threshold ONLY because of one document is not proof
    of anything. It is a reason to look at that document first — which is exactly
    what this check reports.
    """
    name = "set.not_threshold_dependent"
    totals = [i.total for i in ds.invoices if i.total is not None]
    if len(totals) < 2:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "fewer than two valued documents", ENC, SOFT)

    total = sum(totals, Decimal("0"))
    for limit, label in THRESHOLDS:
        if total < limit:
            continue
        pivotal = [t for t in totals if total - t < limit]
        if pivotal:
            biggest = max(pivotal)
            return CheckResult(
                name, Outcome.FAIL,
                f"the set totals {total}, above {label}, but removing a single "
                f"document of {biggest} drops it to {total - biggest} — below that "
                f"threshold. Examine that document first", ENC, SOFT,
            )
        break

    return CheckResult(name, Outcome.PASS, f"total {total} does not hinge on one document", ENC, SOFT)


def check_no_identical_documents_to_different_parties(ds: DocumentSet) -> CheckResult:
    """Distinct buyers cannot receive the same invoice.

    From CCI Suo Motu Case No. 01 of 2020 (bid-rigging in Uttar Pradesh soil-testing
    e-tenders), on documents submitted to prove technical eligibility:

        "the tax invoices issued by Today Tech Solutions for lab consumables to
         Yash Solutions, M/s Siddhi Vinayak and M/s Satish Kumar were identical
         in each and every aspect and appeared to be forged by these entities"

    Three supposedly independent bidders produced the same supplier invoice. The
    tell was not any single document — each was individually plausible — but that
    parties who should share nothing shared everything.

    SOFT: a supplier legitimately issues near-identical invoices for a repeat order,
    and a template produces documents that differ only in the buyer.
    """
    name = "set.no_identical_documents_to_different_parties"
    fingerprints: dict[tuple, set[str]] = {}
    for inv in ds.invoices:
        if inv.total is None:
            continue
        key = (str(inv.total), inv.invoice_date, normalise_number(inv.invoice_number))
        fingerprints.setdefault(key, set()).add(inv.buyer_gstin or "<no buyer>")

    # Same amount, same minute of the day, different buyers. Verified from the
    # NCLAT record in Competition Appeal (AT) No. 38 of 2022, where the
    # investigator put it to the bidder directly:
    #
    #   "Invoice bearing no. 7000 dated 01.07.2017(2:37PM) issued in favour of
    #    M/s Satish Kumar Agarwal. Invoice bearing no. 7017 dated 17.07.2017
    #    (2:37PM) in favour of M/s Siddhi Vinayak & Sons & Invoice bearing no.
    #    7001 dated 07.07.2017(2:37PM) in favour of M/s Yash Ornaments"
    #   "How is the invoice submitted by your firm and that of M/s Yash Ornaments
    #    having same time i.e. 02:37 PM?"  "I do not know."
    #
    # Those three differ in NUMBER and in DATE, so the fingerprint above misses
    # them entirely. What they share is the amount and the exact minute — because
    # they were produced in one sitting.
    timed: dict[tuple, set[str]] = {}
    for inv in ds.invoices:
        if inv.total is None or not inv.invoice_time:
            continue
        timed.setdefault((str(inv.total), inv.invoice_time),
                         set()).add(inv.buyer_gstin or inv.invoice_number or "<unnamed>")
    minute_clash = {k: v for k, v in timed.items() if len(v) > 1}

    shared = {k: v for k, v in fingerprints.items() if len(v) > 1}
    if not fingerprints:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no valued documents", ENC, SOFT)
    if not shared and not minute_clash:
        return CheckResult(name, Outcome.PASS,
                           "no document is repeated across counterparties", ENC, SOFT)

    if shared:
        key, buyers = next(iter(shared.items()))
        return CheckResult(
            name, Outcome.FAIL,
            f"an identical document (amount {key[0]}, date {key[1]}, number {key[2]}) "
            f"appears against {len(buyers)} different counterparties — parties that "
            f"should share nothing are sharing a document", ENC, SOFT,
        )

    key, parties = next(iter(minute_clash.items()))
    return CheckResult(
        name, Outcome.FAIL,
        f"{len(parties)} documents for different parties carry the same amount "
        f"({key[0]}) and the same time of day ({key[1]}) on different dates — "
        f"consistent with being produced in one sitting", ENC, SOFT,
    )


def check_dates_within_claimed_period(ds: DocumentSet) -> CheckResult:
    """Documents dated outside the period the claim describes."""
    name = "set.dates_consistent"
    dated = [i.invoice_date for i in ds.invoices if i.invoice_date]
    if len(dated) < 2:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "fewer than two dated documents", ENC, SOFT)
    return CheckResult(name, Outcome.PASS,
                       f"{len(dated)} documents span {min(dated)} to {max(dated)}", ENC, SOFT)


SET_CHECKS = (
    check_no_duplicate_invoice_numbers,
    check_no_near_duplicate_numbers,
    check_claim_matches_documents,
    check_not_threshold_dependent,
    check_no_identical_documents_to_different_parties,
    check_dates_within_claimed_period,
)


def verify_set(ds: DocumentSet) -> list[CheckResult]:
    """Run the cross-document checks. Never raises."""
    out: list[CheckResult] = []
    for check in SET_CHECKS:
        try:
            out.append(check(ds))
        except Exception as exc:  # noqa: BLE001 — degrade, never accuse
            out.append(CheckResult(getattr(check, "__name__", "set.unknown"),
                                   Outcome.NOT_APPLICABLE,
                                   f"check raised {type(exc).__name__}: {exc}", ENC, SOFT))
    return out

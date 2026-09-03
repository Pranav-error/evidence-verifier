"""Core types.

Design note — the three-valued outcome is the whole false-positive story.

A check that cannot run (no amount-in-words on the invoice, no text layer on a scan)
must return NOT_APPLICABLE, never FAIL. Conflating "absent" with "inconsistent" is the
fastest way to build a detector that fires on a third of genuine documents, and a
detector with a high clean-document false-positive rate is worthless no matter how well
it catches forgeries.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum


class Outcome(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    NOT_APPLICABLE = "n/a"


@dataclass(frozen=True)
class CheckResult:
    """One verification check against one document.

    `severity` separates a contradiction from a suspicion, and the distinction was
    forced by real data rather than chosen on taste.

    A HARD finding is two encodings of the same fact disagreeing: the signed QR says
    one total and the page says another. There is no innocent explanation.

    A SOFT finding is a circumstance that is *more common* among tampered documents
    but occurs innocently too. Measured over 107 real PDFs from 20 different
    producers, the PDF-structure checks fired on 12.5% of entirely legitimate
    documents -- 10.4% carried more than one revision, 6.2% were modified after
    creation, 3.1% changed Producer. Re-saving a PDF is ordinary: a signature, a
    form fill, a page rotation, a compression pass.

    Treating those as contradictions would import a 12.5% false-positive rate.
    So they inform the score and never, on their own, condemn a document.
    """

    check: str
    outcome: Outcome
    detail: str = ""
    # The encoding(s) of the six this check compares. Used to build the
    # adversary coverage matrix.
    encodings: tuple[str, ...] = ()
    severity: str = "hard"          # "hard" = contradiction, "soft" = suspicion

    @property
    def failed(self) -> bool:
        """A hard contradiction. Soft findings are suspicions, not failures."""
        return self.outcome is Outcome.FAIL and self.severity == "hard"

    @property
    def flagged_soft(self) -> bool:
        return self.outcome is Outcome.FAIL and self.severity == "soft"

    @property
    def ran(self) -> bool:
        return self.outcome is not Outcome.NOT_APPLICABLE

    def __str__(self) -> str:
        mark = {"pass": "PASS", "fail": "FAIL", "n/a": " -- "}[self.outcome.value]
        return f"[{mark}] {self.check}: {self.detail}" if self.detail else f"[{mark}] {self.check}"


@dataclass
class LineItem:
    """One line. `amount` is the TAXABLE value, after any line-level discount.

    `discount` and `other_charges` exist because real invoices use them and this
    project's first arithmetic model did not. Measured against six real GSTN
    e-invoice payloads, ignoring them produced a 33% false-positive rate.
    """

    description: str = ""
    quantity: Decimal = Decimal("1")
    unit_price: Decimal = Decimal("0")
    amount: Decimal | None = None       # taxable value, AFTER line discount
    hsn: str | None = None
    tax_rate: Decimal | None = None     # percent, e.g. Decimal("18")
    discount: Decimal | None = None     # line-level discount
    other_charges: Decimal | None = None  # freight, insurance, packing

    @property
    def computed_amount(self) -> Decimal:
        """qty x price, less any line-level discount — the GSTN AssAmt rule."""
        return self.quantity * self.unit_price - (self.discount or Decimal("0"))

    @property
    def stated_or_computed(self) -> Decimal:
        return self.amount if self.amount is not None else self.computed_amount


@dataclass
class Invoice:
    """A parsed invoice. Every field is optional.

    Absent fields drive NOT_APPLICABLE, not FAIL. Real documents are incomplete;
    the verifier must degrade rather than accuse.
    """

    # identity
    supplier_gstin: str | None = None
    buyer_gstin: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = None          # ISO-8601 date
    invoice_time: str | None = None          # HH:MM if the document prints one
    stated_weekday: str | None = None        # if the document prints one
    supplier_state_code: str | None = None   # from the printed address
    ifsc: str | None = None

    # money
    line_items: list[LineItem] = field(default_factory=list)
    subtotal: Decimal | None = None
    cgst: Decimal | None = None
    sgst: Decimal | None = None
    igst: Decimal | None = None
    # Compensation cess and state cess. Levied on top of GST on select goods
    # (tobacco, aerated drinks, coal, motor vehicles) and carried as separate
    # ValDtls fields. Found on two real IRP responses; omitting them made a
    # legitimate invoice look 747.50 short.
    cess: Decimal | None = None
    state_cess: Decimal | None = None
    # Which tax regime the document claims. "IN-GST" for an Indian GST invoice;
    # None when unknown or foreign. Loaders set it; checks that cite Indian law
    # must require it, or they end up quoting the CGST Rules at a Dubai invoice.
    tax_regime: str | None = None
    discount: Decimal | None = None
    other_charges: Decimal | None = None   # invoice-level freight/insurance/packing
    rounding: Decimal | None = None
    total: Decimal | None = None
    amount_in_words: str | None = None

    # provenance
    source_path: str | None = None
    qr_payload: str | None = None            # L0 — the signed e-invoice QR
    text_layer_total: Decimal | None = None  # L3 — extracted from the PDF text layer

    # External evidence, from outside the document entirely. For dispute evidence
    # this comes from the Razorpay payment record the dispute is attached to.
    payment_amount: Decimal | None = None
    payment_id: str | None = None
    # Whether that payment fully settles this invoice. None means unknown, and
    # unknown must stay unknown: a part payment legitimately makes the invoice
    # total exceed the captured amount, so the comparison is only sound when this
    # is known to be True. Derivable in production from order.amount vs
    # payment.amount, or from the dispute amount.
    payment_is_full_settlement: bool | None = None

    @property
    def tax_total(self) -> Decimal | None:
        """GST only — CGST + SGST + IGST. Cess is levied separately."""
        parts = [p for p in (self.cgst, self.sgst, self.igst) if p is not None]
        return sum(parts, Decimal("0")) if parts else None

    @property
    def cess_total(self) -> Decimal:
        return sum((c for c in (self.cess, self.state_cess) if c is not None),
                   Decimal("0"))


class Clearance(str, Enum):
    """What the verifier is willing to say about a document.

    The three-way split exists because "no check failed" and "this document can be
    cleared" are different claims, and conflating them is how a verifier gets
    beaten. A forger who strips the signed QR and flattens the page to an image
    removes the evidence rather than defeating the checks -- every check then
    returns NOT_APPLICABLE and the document looks spotless.

    Measured: authentic invoices run at ~65% check coverage. The same documents
    with the QR removed and the text layer flattened run at ~46%. The drop is the
    signal, so coverage is part of the verdict rather than a footnote to it.
    """

    FLAGGED = "flagged"                    # at least one check contradicted another
    INSUFFICIENT = "insufficient"          # nothing failed, but too little was checkable
    CLEARED = "cleared"                    # checks ran, and they agreed


@dataclass
class Verdict:
    """The full result for one document."""

    results: list[CheckResult]
    source: str | None = None

    @property
    def failures(self) -> list[CheckResult]:
        """Hard contradictions only — these decide FLAGGED."""
        return [r for r in self.results if r.failed]

    @property
    def signals(self) -> list[CheckResult]:
        """Soft suspicions. They move the score; they never condemn alone."""
        return [r for r in self.results if r.flagged_soft]

    @property
    def applicable(self) -> list[CheckResult]:
        return [r for r in self.results if r.ran]

    @property
    def coverage(self) -> float:
        """Fraction of checks that could actually run on this document."""
        return len(self.applicable) / len(self.results) if self.results else 0.0

    @property
    def clean(self) -> bool:
        """No check contradicted another. NOT the same as "this document is fine"."""
        return not self.failures

    # An EXTERNAL anchor is evidence the forger does not author.
    #
    # Two design attempts were measured and rejected before this one:
    #
    #   1. A raw coverage floor. At 0.55 it routed 39% of AUTHENTIC invoices to
    #      review, because a genuine B2C receipt legitimately carries no QR. Low
    #      coverage is not the signal.
    #
    #   2. Counting the PDF text layer as an anchor. It is not. The text layer only
    #      anchors against a forger who edits PIXELS -- against one who rebuilds the
    #      file, they author the text layer too, and a coherent rebuild was cleared
    #      500/500. Internal consistency can always be forged; that is the point.
    #
    # What survives is narrow and honest: the signed QR (needs a government key) and
    # the payment record (lives in Razorpay, not in the document).
    EXTERNAL_ANCHORS = frozenset({"qr", "payment_record"})

    def anchors_present(self) -> set[str]:
        return {e for r in self.results if r.ran for e in r.encodings} & self.EXTERNAL_ANCHORS

    # Which check corroborates which FACT against outside evidence. Anchoring is
    # per-fact, not per-document — a randomised adversarial search found that
    # treating it as per-document lets 19.3% of identity edits through: a
    # backdated invoice whose TOTAL matches its payment record was being cleared,
    # while nothing had verified the date at all.
    FACT_ANCHORS = {
        "amount": ("qr_total_matches_printed", "total_matches_payment_record"),
        "supplier": ("qr_seller_gstin_matches",),
        "buyer": ("qr_buyer_gstin_matches",),
        "invoice_number": ("qr_docno_matches",),
        "date": ("qr_date_matches_printed",),
        "line_count": ("qr_item_count_matches",),
    }

    def anchored_facts(self) -> set[str]:
        """Facts corroborated against evidence the forger does not author."""
        ran = {r.check for r in self.results if r.ran}
        return {fact for fact, checks in self.FACT_ANCHORS.items()
                if ran & set(checks)}

    def unverified_facts(self) -> list[str]:
        """Facts with NO external corroboration on this document.

        A verdict of CLEARED means the amount was checked against outside
        evidence and agreed. It does not mean every fact on the page was. This
        list is what a reviewer needs in order to know what was not covered.
        """
        return sorted(set(self.FACT_ANCHORS) - self.anchored_facts())

    def clearance(self) -> "Clearance":
        """FLAGGED / INSUFFICIENT / CLEARED.

        CLEARED is a claim about the AMOUNT specifically: it was compared against
        evidence outside the document and agreed. Facts with no external
        corroboration are listed by `unverified_facts()` and are not covered by
        this verdict — see the FACT_ANCHORS note above for why that distinction
        had to be made explicit.
        """
        if self.failures:
            return Clearance.FLAGGED
        if "amount" not in self.anchored_facts():
            return Clearance.INSUFFICIENT
        return Clearance.CLEARED

    def missing_encodings(self) -> list[str]:
        """Which of the six encodings this document simply does not carry."""
        present = {e for r in self.results if r.ran for e in r.encodings}
        every = {e for r in self.results for e in r.encodings}
        return sorted(every - present)

    def feature_vector(self) -> dict[str, int]:
        """For the EBM in phase 3.

        Encoded as 1 = failed, 0 = passed, -1 = could not run, so the model can
        learn that inapplicability is its own signal rather than silently
        imputing it as a pass.
        """
        return {
            r.check: (1 if r.outcome is Outcome.FAIL else 0 if r.outcome is Outcome.PASS else -1)
            for r in self.results
        }

    def __str__(self) -> str:
        head = f"{self.source or '<invoice>'} — {len(self.failures)} failed, {len(self.applicable)}/{len(self.results)} checks ran"
        return "\n".join([head, *(f"  {r}" for r in self.results)])

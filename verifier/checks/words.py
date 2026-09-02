"""Amount-in-words vs numeral — L2, and the sleeper check.

Indian invoices carry the total twice: once as a numeral and once as English
words on the Indian scale (crore / lakh / thousand). That redundancy is nearly
free to verify and expensive to forge, because the two live in different places
on the page and no editing tool updates one when you change the other.

This is the check that catches a diffusion inpainter which repaints the total
box perfectly: "Rupees Four Thousand Seven Hundred Twenty Only" is still sitting
in the footer.

Parsing (words -> number) is used rather than generation (number -> words)
because real invoices phrase words a dozen ways -- "Rupees", "INR", "and paise
fifty", "/-", "Only" -- and a generator would flag legitimate phrasing variance
as forgery. Parse loosely, compare exactly.
"""

from __future__ import annotations

import re
from decimal import Decimal

from ..models import CheckResult, Invoice, Outcome

UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
# Indian scale. Order matters: larger multipliers close larger groups.
SCALES = {"hundred": 100, "thousand": 1_000, "lakh": 100_000, "lac": 100_000,
          "lakhs": 100_000, "lacs": 100_000, "crore": 10_000_000,
          "crores": 10_000_000, "million": 1_000_000, "billion": 1_000_000_000}

NOISE = {"rupees", "rupee", "inr", "rs", "only", "and", "of", "the", "paise",
         "paisa", "paise.", "just", "amount", "words"}

_SPLIT = re.compile(r"[^a-z]+")


def _words_to_int(tokens: list[str]) -> int | None:
    """Fold a token list into an integer on the Indian scale.

    Returns None if a token is unrecognised — better to decline than to guess,
    since a wrong parse becomes a false accusation.
    """
    if not tokens:
        return None

    total = 0      # closed groups (crore, lakh, thousand)
    current = 0    # the group being built
    seen = False

    for token in tokens:
        if token in UNITS:
            current += UNITS[token]
            seen = True
        elif token in TENS:
            current += TENS[token]
            seen = True
        elif token == "hundred":
            current = (current or 1) * 100
            seen = True
        elif token in SCALES:
            total += (current or 1) * SCALES[token]
            current = 0
            seen = True
        else:
            return None

    return total + current if seen else None


def _split_paise(tokens: list[str]) -> tuple[list[str], list[str]]:
    """Separate the rupee clause from the paise clause.

    Measured bug this exists to prevent: a greedy backward scan for "the trailing
    numeric run" swallows rupee words too, because a total ending in "...Six
    Hundred Ten" looks exactly like a trailing paise group. That misread
    286,610 as 286,600.10 and produced a 22% false-positive rate on authentic
    invoices -- the parser accusing documents of its own error.

    The paise clause is delimited, not inferred:
      "Rupees X and Fifty Paise Only"  -> after the LAST 'and' before the marker
      "Rupees X Paise Fifty Only"      -> after the marker
      no marker                         -> no paise clause at all
    """
    marker_idx = next((i for i, t in enumerate(tokens) if t in ("paise", "paisa")), None)
    if marker_idx is None:
        return tokens, []

    before, after = tokens[:marker_idx], tokens[marker_idx + 1:]

    # "... Paise Fifty Only"
    trailing = [t for t in after if t not in NOISE]
    if trailing:
        return before, trailing

    # "... and Fifty Paise Only" — the last 'and' delimits the clause.
    if "and" in before:
        cut = len(before) - 1 - before[::-1].index("and")
        return before[:cut], [t for t in before[cut + 1:] if t not in NOISE]

    # A marker with nothing attached ("... Rupees Paise Only"): no paise value.
    return before, []


def parse_amount_in_words(text: str) -> Decimal | None:
    """Parse an Indian amount-in-words string into a Decimal, or None.

    Handles a rupees/paise split when the string contains a paise clause.
    """
    if not text:
        return None

    tokens = [t for t in _SPLIT.split(text.lower().strip()) if t]
    if not tokens:
        return None

    rupee_tokens, paise_tokens = _split_paise(tokens)

    rupees = _words_to_int([t for t in rupee_tokens if t not in NOISE])
    if rupees is None:
        return None

    paise = _words_to_int([t for t in paise_tokens if t not in NOISE]) if paise_tokens else 0
    if paise is None or not (0 <= paise < 100):
        paise = 0

    return Decimal(rupees) + (Decimal(paise) / Decimal(100))


def check_words_match_numeral(invoice: Invoice) -> CheckResult:
    """The two independent encodings of the total must agree."""
    name = "words_match_numeral"
    enc = ("printed", "words")

    if invoice.amount_in_words is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no amount-in-words printed", enc)
    if invoice.total is None:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no numeric total parsed", enc)

    parsed = parse_amount_in_words(invoice.amount_in_words)
    if parsed is None:
        # Unparseable phrasing is our limitation, not the document's guilt.
        return CheckResult(
            name, Outcome.NOT_APPLICABLE,
            f"could not parse {invoice.amount_in_words!r}", enc,
        )

    return _compare(name, parsed, invoice.total, enc)


# Tolerance design is the entire false-positive story for this check.
#
# Measured on 500 authentic invoices, an exact comparison gave a 45.3% FP rate:
# amount-in-words is conventionally written in whole rupees ("Rupees One Lakh Two
# Thousand Five Hundred Seventy Two Only") against a total that carries paise
# (102572.68). That is ordinary Indian invoicing, not forgery.
#
# So sub-rupee disagreement is accepted. It stays safe because the check exists to
# catch a forger who moved the total materially -- inpainting 4,720 to 6,200 -- and
# no such edit hides inside one rupee.
WHOLE_RUPEE_TOLERANCE = Decimal("1")


def _compare(name: str, parsed: Decimal, total: Decimal, enc: tuple[str, ...]) -> CheckResult:
    delta = abs(parsed - total)

    if delta == 0:
        return CheckResult(name, Outcome.PASS, f"both say {total}", enc)

    if delta < WHOLE_RUPEE_TOLERANCE:
        return CheckResult(
            name, Outcome.PASS,
            f"words say {parsed} for a total of {total} (whole-rupee rendering)", enc,
        )

    return CheckResult(
        name, Outcome.FAIL,
        f"words say {parsed}, numeral says {total} (off by {delta})", enc,
    )


CHECKS = (check_words_match_numeral,)

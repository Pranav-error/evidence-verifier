"""Extract the text layer from PDF bytes.

The text layer is a *different object* from the rendered pixels. That is the whole
point: diffusion inpainting repaints the page image and cannot touch this, so the
two disagree and the disagreement is a string comparison rather than a model.

SCOPE, and it is now measured rather than estimated. Across 113 real PDFs this
scanner produced usable text on 42.5%; pdfplumber managed 93.8%. So
`verifier.extract.text_layer()` prefers pdfplumber and falls back here.

This module remains the DEPENDENCY-FREE path: the verifier must run on the
standard library alone, and it does. Use it when extras are unavailable; use
`verifier.extract` when they are.

The failure mode worth knowing: on a custom-encoded font this scanner emits MORE
characters than pdfplumber and none of them are usable -- 40,971 bytes of mojibake
against 38,166 bytes of real text on GSTN's own FAQ. Character count is not a
measure of extraction quality; whether a known string can be found is.
"""

from __future__ import annotations

import re
import zlib
from decimal import Decimal, InvalidOperation

STREAM_RE = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.DOTALL)

# Content streams carrying page text are small. Image and font streams are not, and
# scanning them for text operators is pure cost. Skipping the big ones keeps
# extraction linear on real documents without losing any text.
MAX_STREAM_BYTES = 4 * 1024 * 1024
MAX_FILE_BYTES = 64 * 1024 * 1024
FLATE_RE = re.compile(rb"/Filter\s*/FlateDecode")

# (literal) Tj      [(a) -20 (b)] TJ      (line) '      (line) "
#
# Every quantifier below is BOUNDED. Unbounded ones are quadratic on real content
# streams: an unmatched "(" inside binary-looking data makes the engine rescan the
# whole body from every subsequent start position. Measured on a real 10.7 MB PDF,
# the unbounded versions took 61 SECONDS; bounded, the same file is milliseconds.
# A drawn text string on a page is short — these limits are far above anything
# legitimate, and a run longer than the bound is not page text.
_MAX_LITERAL = 2048
_MAX_ARRAY = 8192
_MAX_BODY = 8 * 1024 * 1024

TJ_RE = re.compile(rb"\((?:[^()\\]|\\.){0,%d}\)\s*(?:Tj|')" % _MAX_LITERAL)
TJ_ARRAY_RE = re.compile(rb"\[([^\[\]]{0,%d})\]\s*TJ" % _MAX_ARRAY)
LITERAL_RE = re.compile(rb"\((?:[^()\\]|\\.){0,%d}\)" % _MAX_LITERAL)

_UNESCAPE = {b"\\n": b"\n", b"\\r": b"\r", b"\\t": b"\t", b"\\b": b"\b",
             b"\\f": b"\f", b"\\(": b"(", b"\\)": b")", b"\\\\": b"\\"}


def _unescape(raw: bytes) -> str:
    body = raw[1:-1]  # strip the surrounding parentheses
    for esc, plain in _UNESCAPE.items():
        body = body.replace(esc, plain)
    return body.decode("latin-1", errors="replace")


def _decompress(chunk: bytes, preceding: bytes) -> bytes:
    """Inflate the stream if its dictionary declared FlateDecode."""
    if not FLATE_RE.search(preceding):
        return chunk
    try:
        return zlib.decompress(chunk)
    except zlib.error:
        return b""


def extract_text(data: bytes) -> str:
    """Return the concatenated text layer. Empty string if there is none."""
    if not data:
        return ""

    if len(data) > MAX_FILE_BYTES:
        return ""

    pieces: list[str] = []
    for match in STREAM_RE.finditer(data):
        raw = match.group(1)
        if len(raw) > MAX_STREAM_BYTES:
            continue
        body = _decompress(raw, data[max(0, match.start() - 400):match.start()])
        if not body or len(body) > _MAX_BODY:
            continue

        for tj in TJ_RE.finditer(body):
            literal = LITERAL_RE.search(tj.group(0))
            if literal:
                pieces.append(_unescape(literal.group(0)))

        for arr in TJ_ARRAY_RE.finditer(body):
            pieces.append("".join(_unescape(m.group(0))
                                  for m in LITERAL_RE.finditer(arr.group(1))))

    return "\n".join(pieces)


# Total extraction is LINE-ANCHORED, not free-text.
#
# Measured on 15 third-party invoice layouts: free-text matching got 0/15 right —
# 9 not found and, worse, 6 CONFIDENTLY WRONG. Three distinct causes:
#
#   1. Currency codes. Real invoices print "Total AED 63.00". The pattern knew
#      only Rs / INR / ₹, so every Gulf-region invoice failed to match.
#   2. "Subtotal" contains "total". A substring match on the label read the
#      subtotal as the grand total — the same class of bug as matching "INVOICE"
#      inside the heading "TAX INVOICE".
#   3. Column headers. A table header ending "... Unit Price Total" put the label
#      immediately before the first line item, so the match ran off into row data.
#
# Anchoring to line starts and taking the last number on the line removes all
# three, because on every real invoice layout the grand total is a labelled line
# with its value at the end.

CURRENCY = r"(?:INR|Rs\.?|₹|AED|SAR|KWD|USD|EUR|GBP|\$|€|£)"
_NUM = r"[0-9][0-9,]*(?:\.[0-9]+)?"

# Ordered strongest first. "sub" is excluded explicitly rather than by ordering,
# because a subtotal line must never satisfy a grand-total pattern at all.
_TOTAL_LINE_RES = [
    re.compile(rf"^\s*(?:grand\s+total|invoice\s+total|total\s+payable|"
               rf"amount\s+payable|net\s+payable|balance\s+due|total\s+due)\b.*?"
               rf"({_NUM})\s*{CURRENCY}?\s*$", re.IGNORECASE),
    re.compile(rf"^\s*(?<!sub)total\b(?!\s*(?:qty|quantity))[^0-9]*?"
               rf"({_NUM})\s*{CURRENCY}?\s*$", re.IGNORECASE),
]

# Kept for callers that want a loose scan; no longer used for the grand total.
TOTAL_LABEL_RE = re.compile(
    rf"(?:grand\s*total|total\s*(?:invoice\s*)?(?:value|amount)?|amount\s*payable)"
    rf"\s*[:\-]?\s*{CURRENCY}?\s*({_NUM})",
    re.IGNORECASE,
)
ANY_MONEY_RE = re.compile(rf"{CURRENCY}\s*({_NUM})")


def _to_decimal(raw: str) -> Decimal | None:
    try:
        return Decimal(raw.replace(",", ""))
    except (InvalidOperation, ValueError):
        return None


def find_total(text: str) -> Decimal | None:
    """Find the grand total in extracted invoice text.

    Returns None rather than a guess. A field parser that confidently returns a
    WRONG value is worse than one returning nothing, because the wrong value
    flows into a comparison and produces a confident wrong verdict.
    """
    if not text:
        return None

    lines = text.splitlines()
    for pattern in _TOTAL_LINE_RES:
        hits = [m.group(1) for line in lines if (m := pattern.match(line))]
        if hits:
            # Last match: totals sit at the foot, and a multi-page document
            # repeats them.
            return _to_decimal(hits[-1])
    return None


def extract_total(data: bytes) -> Decimal | None:
    """Pull the grand total out of the text layer.

    Returns None rather than a guess when no labelled total line is found — an
    unreadable text layer must degrade to NOT_APPLICABLE, never to an accusation.
    """
    return find_total(extract_text(data))

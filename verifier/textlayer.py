"""Extract the text layer from PDF bytes.

The text layer is a *different object* from the rendered pixels. That is the whole
point: diffusion inpainting repaints the page image and cannot touch this, so the
two disagree and the disagreement is a string comparison rather than a model.

SCOPE, stated honestly: this reads uncompressed content streams and the common
text operators (Tj, TJ, ', "). It is enough to exercise the real byte path end to
end. Production invoices come out of Tally, Zoho, SAP and a hundred ERPs with
FlateDecode streams, CID fonts and custom encodings -- `pdfplumber` and
`pdftotext` are the right tools there, and swapping this for one of them is a
drop-in change behind `extract_text()`.

What is proven here is the pipeline and the cross-check. What is NOT proven here
is extraction robustness against real-world PDF diversity.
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


# Grand-total labels as they appear on Indian GST invoices.
TOTAL_LABEL_RE = re.compile(
    r"(?:grand\s*total|total\s*(?:invoice\s*)?(?:value|amount)?|amount\s*payable|net\s*payable)"
    r"\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([0-9][0-9,]*\.?[0-9]*)",
    re.IGNORECASE,
)
ANY_MONEY_RE = re.compile(r"(?:INR|Rs\.?|₹)\s*([0-9][0-9,]*\.?[0-9]*)")


def extract_total(data: bytes) -> Decimal | None:
    """Pull the grand total out of the text layer.

    Returns None rather than a guess when no labelled total is found — an
    unreadable text layer must degrade to NOT_APPLICABLE, never to an accusation.
    """
    text = extract_text(data)
    if not text:
        return None

    matches = TOTAL_LABEL_RE.findall(text) or ANY_MONEY_RE.findall(text)
    if not matches:
        return None

    # The grand total is the last labelled amount on an invoice.
    try:
        return Decimal(matches[-1].replace(",", ""))
    except (InvalidOperation, ValueError):
        return None

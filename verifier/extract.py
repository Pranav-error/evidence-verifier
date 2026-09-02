"""Read the three document-side encodings from a real PDF.

WHY THIS FILE EXISTS
--------------------
Until now `Invoice.total`, `Invoice.text_layer_total` and `Invoice.qr_payload` were
SUPPLIED by the caller. The verifier compared them faithfully, but nothing read them
off an actual document, so the demo claim "we read the QR" was not true of the code.
This closes that.

THE TRAP THIS FILE MUST NOT FALL INTO
-------------------------------------
The text-layer check earns its keep by comparing two INDEPENDENT encodings:

    #1  what the eye reads    -> the rendered pixels
    #2  the embedded text     -> the PDF text layer

OCR reads pixels. So OCR produces **#1, not #2**.

If OCR were used as a fallback wherever the text layer is missing, then on an
inpainted invoice OCR would return the FORGED total -- and it would agree with the
render by construction. Two independent encodings would collapse into one, the check
would silently pass, and diffusion inpainting would walk straight through while the
test suite stayed green. That is a worse outcome than having no check at all,
because it looks like coverage.

So the two are kept in separate fields, and `source` records which is which:

    printed_total     from OCR of the render, or the caller  -> encoding #1
    text_layer_total  from the embedded text layer ONLY      -> encoding #2

`text_layer_total` is never populated by OCR. If there is no text layer, that check
reports NOT_APPLICABLE and coverage drops -- which is the honest answer for a scan.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from .textlayer import extract_text, extract_total, find_total

GSTIN_IN_TEXT = re.compile(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]{3}\b")
# The label word must be followed by an explicit no/number/#, then a separator.
# Without those the pattern matched "Invoice" in the line "TAX INVOICE" and
# returned the next word -- on a real e-invoice that yielded the invoice number
# "Supplier". A field parser that confidently returns the wrong value is worse
# than one that returns None, because the wrong value flows into a comparison.
INVOICE_NO_RE = re.compile(
    r"(?:invoice|inv|bill|document)\s*(?:no\.?|number|#)\s*[:.\-]?\s*"
    r"([A-Z0-9][A-Z0-9/\-]{2,24})",
    re.IGNORECASE)
DATE_RE = re.compile(r"\b(\d{2})[/\-](\d{2})[/\-](\d{4})\b")
WORDS_RE = re.compile(
    r"(?:amount\s+in\s+words|rupees|in\s+words)\s*[:\-]?\s*([A-Za-z ,]{6,120}?(?:only|/-|\.))",
    re.IGNORECASE)


@dataclass
class Extraction:
    """What was actually read off the document, and by which route."""

    text_layer_total: Decimal | None = None      # encoding #2 — embedded text ONLY
    printed_total: Decimal | None = None         # encoding #1 — OCR of the render
    qr_payloads: list[str] = field(default_factory=list)
    supplier_gstin: str | None = None
    buyer_gstin: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = None              # ISO-8601
    amount_in_words: str | None = None
    sources: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    @property
    def qr_payload(self) -> str | None:
        return self.qr_payloads[0] if self.qr_payloads else None


# --------------------------------------------------------------- text layer (#2)

def text_layer(data: bytes) -> tuple[str, str]:
    """Extract the embedded text layer. Returns (text, which extractor).

    pdfplumber handles CID fonts, custom encodings and object streams that the
    bundled regex scanner cannot. Measured on 107 real PDFs, the regex scanner
    recovered usable text from only 37.4%; pdfplumber is why that number improves.
    Falls back to the dependency-free scanner when pdfplumber is unavailable.
    """
    try:
        import io

        import pdfplumber

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            pages = [p.extract_text() or "" for p in pdf.pages[:20]]
        text = "\n".join(pages).strip()
        if text:
            return text, "pdfplumber"
    except Exception:  # noqa: BLE001 - any failure falls back rather than raising
        pass

    return extract_text(data), "regex-scanner"


# ------------------------------------------------------------------- render (#1)

def render_pages(data: bytes, max_pages: int = 3, scale: float = 2.5):
    """Rasterise pages to PIL images — the pixels a human actually sees."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return []

    try:
        doc = pdfium.PdfDocument(data)
        return [doc[i].render(scale=scale).to_pil()
                for i in range(min(len(doc), max_pages))]
    except Exception:  # noqa: BLE001
        return []


def ocr_render(data: bytes, max_pages: int = 2) -> str:
    """OCR the RENDERED page — this is encoding #1, never #2.

    Its jobs: recover encoding #1 when the caller has not supplied a printed total,
    and give scanned documents partial coverage (arithmetic and amount-in-words)
    instead of none at all.
    """
    images = render_pages(data, max_pages=max_pages)
    if not images:
        return ""

    try:
        import pytesseract
    except ImportError:
        return ""

    out = []
    for img in images:
        try:
            out.append(pytesseract.image_to_string(img))
        except Exception:  # noqa: BLE001 - tesseract binary may be absent
            return ""
    return "\n".join(out)


# ------------------------------------------------------------------- QR (#3)

def decode_qr(data: bytes, max_pages: int = 3) -> list[str]:
    """Find and decode QR codes on the rendered pages.

    OpenCV's detector is used rather than pyzbar because it needs no system
    library. A GST signed QR is a large payload, so the page is rendered at high
    scale; a low-resolution render silently fails to decode.
    """
    images = render_pages(data, max_pages=max_pages, scale=3.0)
    if not images:
        return []

    try:
        import cv2
        import numpy as np
    except ImportError:
        return []

    found: list[str] = []
    detector = cv2.QRCodeDetector()
    for img in images:
        arr = np.array(img.convert("RGB"))[:, :, ::-1]
        try:
            ok, decoded, _, _ = detector.detectAndDecodeMulti(arr)
            if ok:
                found.extend(d for d in decoded if d)
            else:
                single, _, _ = detector.detectAndDecode(arr)
                if single:
                    found.append(single)
        except Exception:  # noqa: BLE001
            continue
    return [f for f in dict.fromkeys(found) if f.strip()]


# ------------------------------------------------------------------ field parsing

def _money(text: str) -> Decimal | None:
    return find_total(text)


def _fields(text: str, into: Extraction) -> None:
    gstins = list(dict.fromkeys(GSTIN_IN_TEXT.findall(text)))
    if gstins:
        into.supplier_gstin = into.supplier_gstin or gstins[0]
        if len(gstins) > 1:
            into.buyer_gstin = into.buyer_gstin or gstins[1]

    if not into.invoice_number:
        m = INVOICE_NO_RE.search(text)
        if m:
            into.invoice_number = m.group(1).strip()

    if not into.invoice_date:
        m = DATE_RE.search(text)
        if m:
            d, mth, y = m.groups()
            into.invoice_date = f"{y}-{mth}-{d}"

    if not into.amount_in_words:
        m = WORDS_RE.search(text)
        if m:
            into.amount_in_words = m.group(0).strip()


def extract(data: bytes, use_ocr: bool = True) -> Extraction:
    """Read every document-side encoding out of PDF bytes.

    Never raises: an extraction failure leaves a field None, which downstream
    becomes NOT_APPLICABLE rather than an accusation.
    """
    out = Extraction()

    # --- encoding #2: the embedded text layer, and ONLY the text layer
    text, how = text_layer(data)
    if text.strip():
        out.sources["text_layer"] = how
        out.text_layer_total = _money(text) or extract_total(data)
        _fields(text, out)
    else:
        out.notes.append("no embedded text layer (scanned or image-only PDF)")

    # --- encoding #3: the signed QR, decoded off the rendered page
    out.qr_payloads = decode_qr(data)
    if out.qr_payloads:
        out.sources["qr"] = "opencv"
    else:
        out.notes.append("no QR decoded from the rendered pages")

    # --- encoding #1: what the eye reads
    if use_ocr:
        ocr_text = ocr_render(data)
        if ocr_text.strip():
            out.sources["printed"] = "tesseract-ocr"
            out.printed_total = _money(ocr_text)
            _fields(ocr_text, out)          # fills gaps only; never overwrites
        else:
            out.notes.append("OCR unavailable or produced no text")

    return out


def tesseract_available() -> bool:
    try:
        subprocess.run(["tesseract", "--version"], capture_output=True, timeout=10)
        return True
    except (OSError, subprocess.SubprocessError):
        return False

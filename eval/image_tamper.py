"""REAL image-level tampering — the attack, actually performed.

QUARANTINED EVAL HARNESS. Not part of the shipped package.

Everything else in this repo models Attack B at the data layer: set
`invoice.total` to a new value and leave `text_layer_total` alone. That is a
reasonable model of what inpainting does. It is not a demonstration of it.

This performs the edit on the PIXELS: locate the printed total in the rendered
page, paint over it, and draw a different number in a matched font. The tampered
image is then re-encoded as a PDF and pushed through the *real* pipeline —
render, OCR, QR decode, text-layer extraction — with nothing told to it.

WHY THIS IS NOT AN OFFENCE TOOL
-------------------------------
It edits a synthetic invoice for a fictitious supplier, carrying NIC's published
sandbox QR whose signature can never verify against a real transaction. It uses a
crude rectangle-and-redraw, not a generative model: the output would not fool a
human at full zoom, and it exists to prove the DETECTOR sees a genuine pixel edit
rather than a simulated one. Nothing here can produce a passable forgery of a real
document, and the signature it would need cannot be minted without a government key.
"""

from __future__ import annotations

import io
import re
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402


def _font(size: int):
    for path in ("/System/Library/Fonts/Supplemental/Arial.ttf",
                 "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def locate_text(image: Image.Image, needle: str) -> tuple[int, int, int, int] | None:
    """Find a string on the page with OCR and return its pixel box."""
    try:
        import pytesseract
    except ImportError:
        return None

    data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
    words = needle.split()
    n = len(data["text"])
    for i in range(n):
        if data["text"][i].strip() != words[0]:
            continue
        boxes, ok, j = [], True, i
        for w in words:
            while j < n and not data["text"][j].strip():
                j += 1
            if j >= n or data["text"][j].strip() != w:
                ok = False
                break
            boxes.append((data["left"][j], data["top"][j],
                          data["width"][j], data["height"][j]))
            j += 1
        if ok and boxes:
            x0 = min(b[0] for b in boxes)
            y0 = min(b[1] for b in boxes)
            x1 = max(b[0] + b[2] for b in boxes)
            y1 = max(b[1] + b[3] for b in boxes)
            return x0, y0, x1, y1
    return None


def inpaint_number(image: Image.Image, box: tuple[int, int, int, int],
                   new_text: str) -> Image.Image:
    """Paint over a region and draw replacement text sampled to the local style.

    The background colour is sampled from just outside the box so the patch
    blends, and the font size is fitted to the original box height — the same
    thing a careful manual edit does, and what a diffusion model does far better.
    """
    out = image.copy()
    draw = ImageDraw.Draw(out)
    x0, y0, x1, y1 = box

    bg = out.getpixel((max(0, x0 - 6), max(0, y0 + (y1 - y0) // 2)))
    pad = 2
    draw.rectangle([x0 - pad, y0 - pad, x1 + pad, y1 + pad], fill=bg)

    size = max(8, int((y1 - y0) * 1.18))
    font = _font(size)
    while size > 8:
        font = _font(size)
        if draw.textlength(new_text, font=font) <= (x1 - x0) * 1.12:
            break
        size -= 1
    draw.text((x0, y0 - 1), new_text, fill=(0, 0, 0), font=font)
    return out


def image_to_pdf(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.convert("RGB").save(buf, "PDF", resolution=100.0)
    return buf.getvalue()


def tamper_total(pdf_bytes: bytes, old: str, new: str) -> tuple[bytes, dict]:
    """Repaint the printed total on the rendered page. Returns (pdf, report)."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(pdf_bytes)
    page = doc[0].render(scale=3.0).to_pil()

    box = locate_text(page, old)
    if box is None:
        return pdf_bytes, {"edited": False, "why": f"could not locate {old!r} on the page"}

    edited = inpaint_number(page, box, new)
    report = {"edited": True, "box": box, "from": old, "to": new,
              "pixels_changed": (box[2] - box[0] + 4) * (box[3] - box[1] + 4)}
    return image_to_pdf(edited), report


if __name__ == "__main__":
    from eval.make_einvoice_pdf import build
    original = build()
    tampered, report = tamper_total(original, "7776.30", "9776.30")
    Path("/tmp/tampered.pdf").write_bytes(tampered)
    print(report)

"""Render a GST e-invoice PDF carrying the AUTHENTIC NIC signed QR.

QUARANTINED EVAL HARNESS.

This is not a forgery tool and could not be one. The QR it embeds is the sample
signed QR published in NIC's own e-invoice API sandbox documentation, for a
fictitious supplier, signed with NIC's sandbox key. It cannot be made to describe
any real transaction, and re-signing it would need the IRP private key.

What it IS for: producing a document that exercises the real extraction path --
render, decode, OCR, text layer -- against a payload the government actually
produced, rather than one this project invented. Until this existed, the QR was
handed to the verifier as a string and nothing read it off a page.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

FIXTURE = Path(__file__).resolve().parents[1] / "eval" / "fixtures" / "nic_sandbox_qr.txt"

# The invoice this QR was signed over — from the decoded payload itself.
LINES = [
    ("TAX INVOICE", 30, True),
    ("", 12, False),
    ("Supplier: ABC company pvt ltd", 17, False),
    ("Supplier GSTIN: 37ARZPT4384Q1MT", 17, False),
    ("Bangalore  -  515311", 17, False),
    ("", 10, False),
    ("Buyer: XYZ company pvt ltd", 17, False),
    ("Buyer GSTIN: 11AAACT3904F1ZZ", 17, False),
    ("", 10, False),
    ("Invoice No: DD-20200804-9", 17, False),
    ("Invoice Date: 04/08/2020", 17, False),
    ("", 14, False),
    ("Sr  Description        HSN     Qty   Rate      Amount", 15, False),
    ("1   Steel               1001    10   200.00    2000.00", 15, False),
    ("2   Steel               1001    10   200.00    2000.00", 15, False),
    ("3   Steel               1001    10   200.00    2000.00", 15, False),
    ("", 14, False),
    ("Assessable Value: 5970.00", 17, False),
    ("IGST: 716.40", 17, False),
    ("Cess: 328.50", 17, False),
    ("State Cess: 731.40", 17, False),
    ("Grand Total: INR 7776.30", 20, True),
    ("Amount in words: Rupees Seven Thousand Seven Hundred Seventy Six Only", 15, False),
]


def build(scale: int = 2) -> bytes:
    """Compose the page as an image, then wrap it as a PDF."""
    W, H = 1240 * scale // 2, 1754 * scale // 2
    page = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(page)

    def font(size: int):
        for path in ("/System/Library/Fonts/Supplemental/Arial.ttf",
                     "/System/Library/Fonts/Helvetica.ttc"):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
        return ImageFont.load_default()

    y = 60
    for text, size, bold in LINES:
        if text:
            draw.text((70, y), text, fill="black", font=font(size + (2 if bold else 0)))
        y += int(size * 1.7)

    import qrcode
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_L,
                       box_size=5, border=3)
    qr.add_data(FIXTURE.read_text().strip())
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")

    page.paste(qr_img, (W - qr_img.size[0] - 70, 60))
    draw.text((W - qr_img.size[0] - 70, 60 + qr_img.size[1] + 8),
              "Signed QR Code (IRN)", fill="black", font=font(13))
    draw.text((70, y + 20),
              "IRN: 11f8ef701fe294d4a14aad0b12457e62775d0fdc41a0acf05b74fbb2ddc47acb",
              fill="black", font=font(11))

    buf = io.BytesIO()
    page.save(buf, "PDF", resolution=100.0)
    return buf.getvalue()


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/nic_einvoice.pdf")
    out.write_bytes(build())
    print(f"wrote {out} ({out.stat().st_size} bytes)")

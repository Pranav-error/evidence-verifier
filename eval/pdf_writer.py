"""Minimal PDF writer — renders invoices to real PDF bytes.

QUARANTINED EVAL HARNESS. Not part of the shipped package.

Hand-rolled rather than reportlab for one reason that matters: the tamper modes
need exact control over the *file structure* — specifically whether an edit is
written as an incremental update (append a revision, keep the old bytes) or as a
full rebuild. A high-level library hides that, and the structure is precisely what
L3 reads.

The output is a real PDF: valid xref, a Helvetica content stream carrying an
actual text layer, and a document information dictionary. `verifier.textlayer`
extracts from these through the same byte path it would use on any other PDF.
"""

from __future__ import annotations

from decimal import Decimal

from verifier.models import Invoice

PAGE_W, PAGE_H = 595, 842


def _esc(text: str) -> bytes:
    out = text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
    return out.encode("latin-1", errors="replace")


def _content_stream(lines: list[str]) -> bytes:
    body = [b"BT", b"/F1 10 Tf", b"14 TL", f"50 {PAGE_H - 60} Td".encode()]
    for line in lines:
        body.append(b"(" + _esc(line) + b") Tj T*")
    body.append(b"ET")
    return b"\n".join(body)


def invoice_lines(inv: Invoice) -> list[str]:
    """The visible text of the invoice — this is the text layer."""
    lines = [
        "TAX INVOICE",
        f"Invoice No: {inv.invoice_number or '-'}",
        f"Invoice Date: {inv.invoice_date or '-'}",
        f"Supplier GSTIN: {inv.supplier_gstin or '-'}",
        f"Buyer GSTIN: {inv.buyer_gstin or 'URP'}",
        "",
        "Sr  Description                     Qty     Rate       Amount",
    ]
    for i, li in enumerate(inv.line_items, 1):
        lines.append(
            f"{i:<3} {li.description[:30]:<30} {li.quantity:>5} "
            f"{li.unit_price:>10} {li.stated_or_computed:>12}"
        )
    lines.append("")
    if inv.discount:
        lines.append(f"Discount: {inv.discount}")
    lines.append(f"Subtotal: {inv.subtotal}")
    if inv.cgst is not None:
        lines.append(f"CGST: {inv.cgst}")
        lines.append(f"SGST: {inv.sgst}")
    if inv.igst is not None:
        lines.append(f"IGST: {inv.igst}")
    if inv.rounding:
        lines.append(f"Rounding Off: {inv.rounding}")
    lines.append(f"Grand Total: INR {inv.total}")
    if inv.amount_in_words:
        lines.append(f"Amount in words: {inv.amount_in_words}")
    if inv.qr_payload:
        lines.append("[Signed QR Code]")
    return lines


def build_pdf(inv: Invoice, producer: str = "Tally Prime 4.0",
              created: str = "D:20260314103000+05'30'") -> bytes:
    """A single-revision PDF. This is what an authentic invoice looks like."""
    content = _content_stream(invoice_lines(inv))

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
        f"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
        b"<< /Producer (" + _esc(producer) + b") /CreationDate (" + _esc(created) + b") >>",
    ]

    out = bytearray(b"%PDF-1.7\n")
    offsets: list[int] = []
    for num, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{num} 0 obj\n".encode() + body + b"\nendobj\n"

    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info 6 0 R >>\n"
            f"startxref\n{xref_at}\n%%EOF\n").encode()
    return bytes(out)


def apply_incremental_edit(original: bytes, inv: Invoice,
                           producer: str = "iLovePDF",
                           modified: str = "D:20260901221500+05'30'") -> bytes:
    """Rewrite the visible text by APPENDING a revision — a PDF-editor save.

    The original bytes stay in the file. This is what an after-the-fact edit
    actually looks like on disk, and it is what L3 reads: a second %%EOF, a
    /Prev pointer, and a Producer that changed between revisions.
    """
    content = _content_stream(invoice_lines(inv))
    prev_xref = original.rfind(b"startxref")
    prev_offset = int(original[prev_xref + 9:].split(b"%%EOF")[0].strip() or b"0")

    out = bytearray(original)
    off5 = len(out)
    out += (b"5 0 obj\n<< /Length " + str(len(content)).encode() + b" >>\nstream\n"
            + content + b"\nendstream\nendobj\n")
    off6 = len(out)
    out += (b"6 0 obj\n<< /Producer (" + _esc(producer) + b") /ModDate ("
            + _esc(modified) + b") >>\nendobj\n")

    xref_at = len(out)
    out += b"xref\n0 1\n0000000000 65535 f \n"
    out += f"5 1\n{off5:010d} 00000 n \n".encode()
    out += f"6 1\n{off6:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size 7 /Root 1 0 R /Info 6 0 R /Prev {prev_offset} >>\n"
            f"startxref\n{xref_at}\n%%EOF\n").encode()
    return bytes(out)


def rebuild_pdf(inv: Invoice) -> bytes:
    """Rebuild from scratch — a clean single revision, no edit history.

    The forger who knows about xref forensics does this. It defeats every L3
    structure check, and the price is that the Producer is now whatever tool
    they rebuilt with, and the signed QR payload is still stale.
    """
    return build_pdf(inv, producer="Microsoft: Print To PDF",
                     created="D:20260901221500+05'30'")


def flatten_to_scan(inv: Invoice) -> bytes:
    """Print-and-rescan: a page image with NO text layer.

    Modelled as a PDF whose content stream draws no text. This destroys the text
    layer and, in the real world, the machine-readability of the QR — the third
    honest hole in the threat model.
    """
    content = b"BT ET"  # a page with no extractable text
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
        f"/Contents 5 0 R >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
        b"<< /Producer (Canon DR-M160II Scanner) /CreationDate (D:20260901120000+05'30') >>",
    ]
    out = bytearray(b"%PDF-1.7\n")
    offsets: list[int] = []
    for num, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{num} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode() + b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info 6 0 R >>\n"
            f"startxref\n{xref_at}\n%%EOF\n").encode()
    return bytes(out)


if __name__ == "__main__":
    from eval.generate_authentic import generate
    from verifier.textlayer import extract_total

    inv = generate(1, seed=3)[0]
    pdf = build_pdf(inv)
    print(f"{len(pdf)} bytes; printed total {inv.total}; "
          f"extracted from text layer: {extract_total(pdf)}")

"""Run every check against an invoice and collect a Verdict."""

from __future__ import annotations

import copy

from .checks import ALL_CHECKS
from .checks.structure import make_structure_checks
from .models import CheckResult, Invoice, Outcome, Verdict
from .pdfstruct import PDFStructure, analyze, analyze_file
from .textlayer import extract_total


def _merge_extraction(invoice: Invoice, data: bytes, deep: bool) -> Invoice:
    """Fill unset invoice fields from the document itself.

    Caller-supplied values always win: a dispute record knows the payment amount,
    and extraction must not overwrite it. Extraction only fills gaps.

    `deep` runs the full path -- QR decode off the rendered page, pdfplumber text
    layer, OCR of the render. It needs the optional extras and costs seconds per
    document, so it is opt-in. Without it, only the dependency-free text-layer
    total is read.
    """
    out = copy.copy(invoice)

    if not deep:
        found = extract_total(data)
        if found is not None and out.text_layer_total is None:
            out.text_layer_total = found
        return out

    from .extract import extract as deep_extract_fn

    ex = deep_extract_fn(data)

    # Encoding #2 -- embedded text layer ONLY. Never OCR: OCR reads pixels, which
    # is encoding #1, and letting it fill this field would collapse the two
    # independent encodings the text-layer check exists to compare.
    if out.text_layer_total is None:
        out.text_layer_total = ex.text_layer_total

    # Encoding #1 -- what the eye reads.
    if out.total is None:
        out.total = ex.printed_total

    for attr, value in (
        ("qr_payload", ex.qr_payload),
        ("supplier_gstin", ex.supplier_gstin),
        ("buyer_gstin", ex.buyer_gstin),
        ("invoice_number", ex.invoice_number),
        ("invoice_date", ex.invoice_date),
        ("amount_in_words", ex.amount_in_words),
    ):
        if getattr(out, attr) is None and value is not None:
            setattr(out, attr, value)

    return out


def verify(
    invoice: Invoice,
    checks=ALL_CHECKS,
    pdf: PDFStructure | None = None,
    pdf_bytes: bytes | None = None,
    deep_extract: bool = False,
) -> Verdict:
    """Run the L0-L3 cascade. Never raises on a malformed document.

    Supply ``pdf_bytes`` to drive both L3 paths from one file: the structure scan
    and the text layer. The text layer is read from the PDF rather than taken from
    the caller, so ``text_layer_matches_printed`` compares two genuinely different
    objects -- the extracted text and the printed value -- rather than a field the
    caller set on both sides.

    A check that crashes is recorded as NOT_APPLICABLE rather than FAIL: a bug in
    our parser must not read as evidence against the document.
    """
    if pdf_bytes is not None:
        if pdf is None:
            pdf = analyze(pdf_bytes)
        invoice = _merge_extraction(invoice, pdf_bytes, deep=deep_extract)
    elif pdf is None and invoice.source_path and invoice.source_path.lower().endswith(".pdf"):
        pdf = analyze_file(invoice.source_path)

    all_checks = (*checks, *make_structure_checks(pdf))

    results: list[CheckResult] = []
    for check in all_checks:
        try:
            results.append(check(invoice))
        except Exception as exc:  # noqa: BLE001 - deliberate: degrade, never accuse
            results.append(
                CheckResult(
                    getattr(check, "__name__", "unknown"),
                    Outcome.NOT_APPLICABLE,
                    f"check raised {type(exc).__name__}: {exc}",
                )
            )
    return Verdict(results=results, source=invoice.source_path)

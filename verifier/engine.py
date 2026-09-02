"""Run every check against an invoice and collect a Verdict."""

from __future__ import annotations

import copy

from .checks import ALL_CHECKS
from .checks.structure import make_structure_checks
from .models import CheckResult, Invoice, Outcome, Verdict
from .pdfstruct import PDFStructure, analyze, analyze_file
from .textlayer import extract_total


def verify(
    invoice: Invoice,
    checks=ALL_CHECKS,
    pdf: PDFStructure | None = None,
    pdf_bytes: bytes | None = None,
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
        extracted = extract_total(pdf_bytes)
        if extracted is not None:
            invoice = copy.copy(invoice)
            invoice.text_layer_total = extracted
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

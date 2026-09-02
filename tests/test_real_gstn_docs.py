"""Extraction against a real government PDF.

`gstn_einvoice_faq.pdf` is GSTN's published e-invoice FAQ: Microsoft Word output,
two revisions, ~1 MB. Nothing about it was produced by this project.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from verifier.checks.qr import IRN_RE  # noqa: E402
from verifier.engine import verify  # noqa: E402
from verifier.models import Invoice  # noqa: E402
from verifier.pdfstruct import analyze  # noqa: E402

pytest.importorskip("pdfplumber")

from verifier.extract import text_layer  # noqa: E402

PDF = Path(__file__).resolve().parents[1] / "eval" / "fixtures" / "gstn_docs" / "gstn_einvoice_faq.pdf"
REAL_IRN = "35054cc24d97033afc24f49ec4444dbab81f542c555f9d30359dc75794e06bbe"


@pytest.fixture(scope="module")
def data():
    return PDF.read_bytes()


def test_scans_a_real_government_pdf(data):
    s = analyze(data)
    assert s.parse_error is None
    assert s.version


def test_producer_decodes_as_utf16_not_mojibake(data):
    """REGRESSION: PDF literal strings may be UTF-16BE with an FE FF BOM.

    Decoding those as latin-1 produced 'þÿ M i c r o s o f t ® W o r d' on real
    Microsoft Word output. Producer values are compared across revisions and
    printed in verdicts a human is meant to check by hand, so an unreadable value
    is a real defect even though a mis-decoded string still equals itself.
    """
    producers = analyze(data).info.get("Producer", [])
    assert producers
    assert "Microsoft" in producers[0]
    assert "þÿ" not in producers[0]


def test_pdfplumber_extracts_text_the_regex_scanner_cannot(data):
    """Measured across 113 real PDFs: 42.5% usable with the bundled scanner,
    93.8% with pdfplumber. This file is one of the difference.

    Note the metric. The regex scanner emits MORE characters here (40,971 vs
    38,166) and none of them are usable — it decodes a custom-encoded font as
    mojibake. Character count measures nothing; whether a known string can be
    found in the output measures everything. Asserting on length would have
    passed a broken extractor.
    """
    from verifier.textlayer import extract_text as regex_only

    plumbed, how = text_layer(data)
    assert how == "pdfplumber"
    assert REAL_IRN in plumbed
    assert REAL_IRN not in regex_only(data)


def test_finds_a_real_irn_in_a_government_document(data):
    """A 64-hex IRN published by GSTN, extracted through the real text path."""
    text, _ = text_layer(data)
    found = set(re.findall(r"\b[0-9a-f]{64}\b", text))
    assert REAL_IRN in found


def test_gstn_states_the_irn_is_64_characters(data):
    """Primary-source confirmation of a fact this repo once recorded as 32.

    FAQ Q55: "IRN is a unique 64-character hash".
    """
    text, _ = text_layer(data)
    assert "64-character hash" in text
    assert len(REAL_IRN) == 64
    assert IRN_RE.match(REAL_IRN)


def test_a_government_document_is_not_accused_of_forgery(data):
    """It carries two revisions — a soft signal, never a hard failure."""
    verdict = verify(Invoice(), pdf_bytes=data)
    assert not verdict.failures

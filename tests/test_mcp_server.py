"""The MCP server, exercised through the protocol rather than as plain functions.

An agent reaches these tools via `list_tools` and `call_tool`. Testing the Python
functions directly would miss schema-generation and serialisation problems, which
are exactly where an MCP server breaks.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

pytest.importorskip("mcp")

from mcp_server.server import server  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "eval" / "fixtures"
EXPECTED_TOOLS = {"verify_document", "verify_invoice_payload", "check_gstin",
                  "verify_signed_qr", "inspect_pdf_structure", "verify_document_set"}


def call(name: str, **kwargs):
    """Invoke a tool the way an agent does, and unwrap the JSON payload."""
    res = asyncio.run(server.call_tool(name, kwargs))
    payload = res[1] if isinstance(res, tuple) else res
    if hasattr(payload, "content"):
        return json.loads(payload.content[0].text)
    return payload


def test_every_tool_is_exposed():
    tools = asyncio.run(server.list_tools())
    assert {t.name for t in tools} == EXPECTED_TOOLS


def test_every_tool_documents_itself():
    """An agent picks a tool from its description; a blank one is unusable."""
    for t in asyncio.run(server.list_tools()):
        assert t.description and len(t.description) > 60, t.name
        assert t.input_schema is not None, t.name   # MCP 2.x renamed inputSchema


# ------------------------------------------------------------------ check_gstin

def test_check_gstin_accepts_a_real_registration():
    r = call("check_gstin", gstin="27AAEPM2067P1Z9")
    assert r["valid"] is True
    assert r["state"] == "Maharashtra"
    assert r["pan"] == "AAEPM2067P"


def test_check_gstin_rejects_a_placeholder():
    r = call("check_gstin", gstin="29AAFCD5862R000")
    assert r["valid"] is False
    assert "likely_transcription_damage" not in r


def test_check_gstin_separates_ocr_damage_from_forgery():
    """The distinction that keeps scanned but legitimate invoices out of trouble."""
    r = call("check_gstin", gstin="27AABCI5538B1UU")
    assert r["valid"] is False
    assert r["likely_transcription_damage"] is True
    assert r["reads_as"] == "27AABCI5538B1ZU"
    assert "signal, not a verdict" in r["note"]


def test_check_gstin_handles_junk():
    assert "error" in call("check_gstin", gstin="")
    assert call("check_gstin", gstin="NOTAGSTIN")["valid"] is False


# ------------------------------------------------------------- verify_signed_qr

def test_verify_signed_qr_decodes_the_government_payload():
    r = call("verify_signed_qr",
             qr_payload=(FIX / "nic_sandbox_qr.txt").read_text().strip())
    assert r["signed_fields"]["DocNo"] == "DD-20200804-9"
    assert r["signed_fields"]["TotInvVal"] == 7776.3
    assert r["irn_well_formed"] is True
    assert r["irn_length"] == 64


def test_verify_signed_qr_never_claims_a_verified_signature():
    """Unimplemented crypto must not be reported as done."""
    r = call("verify_signed_qr",
             qr_payload=(FIX / "nic_sandbox_qr.txt").read_text().strip())
    assert r["signature_verified"] is False
    assert "IRP public certificate" in r["signature_note"]


def test_verify_signed_qr_rejects_junk():
    assert "error" in call("verify_signed_qr", qr_payload="not-a-jws")


# ------------------------------------------------------- verify_invoice_payload

def test_verify_invoice_payload_on_a_real_gstn_payload():
    payload = (FIX / "einvoice_json" / "debit-note.json").read_text()
    r = call("verify_invoice_payload", payload_json=payload)
    assert r["failures"] == []
    assert r["parsed"]["supplier_gstin"] == "29AAFCC9980M1ZR"
    assert r["parsed"]["total"] == "4058.0"


def test_payload_with_no_anchor_is_insufficient_not_cleared():
    """A JSON payload carries no QR and no payment record."""
    payload = (FIX / "einvoice_json" / "credit-note.json").read_text()
    assert call("verify_invoice_payload", payload_json=payload)["verdict"] == "insufficient"


def test_payment_record_can_clear_a_payload():
    payload = (FIX / "einvoice_json" / "debit-note.json").read_text()
    r = call("verify_invoice_payload", payload_json=payload,
             payment_amount="4058.0", payment_is_full_settlement=True)
    assert r["verdict"] == "cleared"


def test_overclaim_against_the_payment_is_flagged():
    payload = (FIX / "einvoice_json" / "debit-note.json").read_text()
    r = call("verify_invoice_payload", payload_json=payload,
             payment_amount="2000.00", payment_is_full_settlement=True)
    assert r["verdict"] == "flagged"
    assert any(f["check"] == "total_matches_payment_record" for f in r["failures"])


def test_malformed_payload_reports_an_error():
    assert "error" in call("verify_invoice_payload", payload_json="{oops")
    assert "error" in call("verify_invoice_payload", payload_json="[1,2,3]")


# ------------------------------------------------------------- verify_document

@pytest.fixture(scope="module")
def demo_pdf(tmp_path_factory):
    pytest.importorskip("qrcode")
    from eval.make_einvoice_pdf import build
    p = tmp_path_factory.mktemp("mcp") / "invoice.pdf"
    p.write_bytes(build())
    return str(p)


def test_verify_document_reads_the_qr_off_the_page(demo_pdf):
    r = call("verify_document", path=demo_pdf)
    assert "qr_total_matches_printed" in r["passed"]
    assert r["external_anchors_present"] == ["qr"]


def test_verify_document_catches_an_inflated_total(demo_pdf):
    r = call("verify_document", path=demo_pdf, printed_total="9776.30")
    assert r["verdict"] == "flagged"
    assert any(f["check"] == "qr_total_matches_printed" for f in r["failures"])


def test_verdict_always_reports_what_it_could_not_check(demo_pdf):
    """'Nothing failed' must never be mistaken for 'everything was checked'."""
    r = call("verify_document", path=demo_pdf)
    assert "could_not_check" in r and "coverage" in r
    assert "missing_encodings" in r
    assert r["verdict_meaning"]


def test_verify_document_accepts_base64(demo_pdf):
    import base64
    data = base64.b64encode(Path(demo_pdf).read_bytes()).decode()
    assert call("verify_document", content_base64=data, deep=False)["verdict"]


def test_verify_document_errors_are_returned_not_raised():
    assert "error" in call("verify_document", path="/does/not/exist.pdf")
    assert "error" in call("verify_document")
    assert "error" in call("verify_document", content_base64="!!!not-base64!!!")


def test_bad_numbers_are_rejected(demo_pdf):
    assert "error" in call("verify_document", path=demo_pdf, printed_total="abc")


# ------------------------------------------------------- inspect_pdf_structure

def test_inspect_pdf_structure_reports_revisions(demo_pdf):
    r = call("inspect_pdf_structure", path=demo_pdf)
    assert r["revisions"] == 1
    assert r["incrementally_updated"] is False
    assert "12.5%" in r["caveat"], "the soft-signal caveat must travel with the data"


def test_inspect_pdf_structure_on_a_real_government_pdf():
    pdf = FIX / "gstn_docs" / "gstn_einvoice_faq.pdf"
    if not pdf.exists():
        pytest.skip("fixture absent")
    r = call("inspect_pdf_structure", path=str(pdf))
    assert "Microsoft" in r["document_info"]["Producer"][0]


def test_inspect_pdf_structure_rejects_non_pdf():
    import base64
    r = call("inspect_pdf_structure",
             content_base64=base64.b64encode(b"not a pdf").decode())
    assert "error" in r


# ------------------------------------------------------- verify_document_set

def test_document_set_catches_the_real_nclt_pattern():
    """NCLT CP (IB)-443/ND/2023, through the MCP surface."""
    docs = json.dumps(
        [{"invoice_number": f"AV/2022-23/{i:03d}", "total": "829143.25"}
         for i in range(20, 28)]
        + [{"invoice_number": "AV/2022-23/028", "total": "5093032"}])
    r = call("verify_document_set", documents_json=docs, claimed_total="18866181")
    checks = {s["check"] for s in r["signals"]}
    assert "set.claim_matches_documents" in checks
    assert "set.not_threshold_dependent" in checks
    assert any("5093032" in s["detail"] for s in r["signals"])


def test_repeated_invoice_number_is_a_contradiction_not_a_signal():
    docs = json.dumps([{"invoice_number": "BW/307/2007-2008", "total": "100140"},
                       {"invoice_number": "BW/307/2007-2008", "total": "100140"}])
    r = call("verify_document_set", documents_json=docs)
    assert any(c["check"] == "set.no_duplicate_invoice_numbers" for c in r["contradictions"])


def test_a_consistent_set_reports_nothing():
    docs = json.dumps([{"invoice_number": f"INV/{i}", "total": "1000"} for i in range(1, 6)])
    r = call("verify_document_set", documents_json=docs, claimed_total="5000")
    assert r["contradictions"] == [] and r["signals"] == []


def test_document_set_input_errors_are_returned():
    assert "error" in call("verify_document_set", documents_json="{oops")
    assert "error" in call("verify_document_set", documents_json="[]")
    assert "error" in call("verify_document_set",
                           documents_json=json.dumps([{"total": "abc"}]))

"""Run every committed fixture through the verifier and emit RESULTS.md.

The table is GENERATED, not written. Every row is produced by running the code in
this repo against a file in this repo, so anyone can reproduce it:

    ./.venv/bin/python eval/run_all_fixtures.py

Fixtures that are NOT here, and why:

  * 107 personal PDFs from the author's machine. Used for the structure and
    extraction measurements in docs/13 and docs/16, reported as aggregates only.
    They are personal documents and are not published. Re-runnable by anyone
    against their own files with eval/real_pdf_validation.py.
"""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from verifier import verify  # noqa: E402
from verifier.checks.gstin import is_valid  # noqa: E402
from verifier.checks.qr import parse_signed_qr  # noqa: E402
from verifier.generic_invoice import from_file as generic_from_file  # noqa: E402
from verifier.gstn_schema import from_file as gstn_from_file  # noqa: E402
from verifier.models import Invoice  # noqa: E402
from verifier.pdfstruct import analyze  # noqa: E402

FIX = ROOT / "eval" / "fixtures"
rows: list[tuple[str, str, str, str, str]] = []   # corpus, fixture, expect, got, verdict


def add(corpus, name, expect, got, ok):
    rows.append((corpus, name, expect, got, "PASS" if ok else "FAIL"))


def run_gstn():
    for p in sorted((FIX / "einvoice_json").glob("*.json")):
        v = verify(gstn_from_file(str(p)))
        detail = next((r.detail for r in v.results if r.check == "tax_reconciles_to_total"), "-")
        add("Real GSTN e-invoice payloads", p.stem, "no failures",
            detail[:58] if not v.failures else "; ".join(r.check for r in v.failures),
            not v.failures)


def run_irp():
    import re
    JWS = re.compile(r"eyJ[A-Za-z0-9_\-]{20,}\.eyJ[A-Za-z0-9_\-]{40,}\.[A-Za-z0-9_\-]{40,}")
    from verifier.gstn_schema import from_payload
    for p in sorted((FIX / "irp_responses").glob("*.json")):
        text = p.read_text(encoding="utf-8", errors="replace")
        payloads = [q for q in (parse_signed_qr(h) for h in JWS.findall(text)) if q]
        inv_p = next((q for q in payloads if q.get_ci("ValDtls") is not None), None)
        qr_p = next((q for q in payloads if q.get_ci("TotInvVal") is not None), None)
        if inv_p is None or qr_p is None:
            add("Real IRP responses", p.stem, "2 JWS documents", "parse failed", False)
            continue
        inv = from_payload(dict(inv_p))
        rec = next(r for r in verify(inv).results if r.check == "tax_reconciles_to_total")
        add("Real IRP responses", p.stem + " · arithmetic", "reconciles",
            rec.detail[:58], rec.outcome.value == "pass")
        signed = Decimal(str(qr_p.get_ci("TotInvVal")))
        add("Real IRP responses", p.stem + " · QR vs invoice", f"both {signed}",
            f"invoice {inv.total}", inv.total == signed)


def run_nic_qr():
    payload = parse_signed_qr((FIX / "nic_sandbox_qr.txt").read_text().strip())
    add("NIC sandbox signed QR", "JWS parse", "parses", "parsed" if payload else "FAILED",
        payload is not None)
    if not payload:
        return
    irn = str(payload.get_ci("Irn"))
    add("NIC sandbox signed QR", "IRN length", "64 hex", f"{len(irn)} chars", len(irn) == 64)
    buyer = str(payload.get_ci("BuyerGstin"))
    add("NIC sandbox signed QR", f"buyer GSTIN {buyer}", "valid",
        "valid" if is_valid(buyer) else "invalid", is_valid(buyer))
    seller = str(payload.get_ci("SellerGstin"))
    add("NIC sandbox signed QR", f"seller GSTIN {seller}", "INVALID (sandbox placeholder)",
        "rejected" if not is_valid(seller) else "accepted", not is_valid(seller))


def run_third_party():
    try:
        from verifier.extract import extract
        have_extract = True
    except ImportError:
        have_extract = False

    for d in sorted((FIX / "third_party").glob("*/")):
        if not (d / "expected.json").exists():
            continue
        exp = json.loads((d / "expected.json").read_text())
        want = Decimal(str(exp["total"]))
        v = verify(generic_from_file(str(d / "expected.json")))
        add("Third-party layouts · arithmetic", d.name, "no failures",
            "clean" if not v.failures else "; ".join(r.check for r in v.failures),
            not v.failures)
        if have_extract and (d / "invoice.pdf").exists():
            ex = extract((d / "invoice.pdf").read_bytes())
            got = ex.text_layer_total if ex.text_layer_total is not None else ex.printed_total
            if got is None:
                add("Third-party layouts · total from PDF", d.name, str(want),
                    "not found (declined)", False)
            else:
                add("Third-party layouts · total from PDF", d.name, str(want), str(got),
                    abs(got - want) <= Decimal("0.01"))


def run_gov_pdfs():
    for p in sorted((FIX / "gstn_docs").glob("*.pdf")):
        s = analyze(p.read_bytes())
        v = verify(Invoice(), pdf=s)
        prod = (s.info.get("Producer") or ["?"])[0][:26]
        add("Real government PDFs", p.stem,
            "no hard failure",
            f"{s.revisions} rev · {prod} · {len(v.signals)} soft",
            s.parse_error is None and not v.failures)


def run_real_supplier():
    """The one genuinely real, issued Indian invoice."""
    sys.path.insert(0, str(ROOT / "tests"))
    try:
        from test_real_supplier_invoice import GSTIN, PDF, _invoice
    except ImportError:
        return
    inv = _invoice()
    v = verify(inv)
    add("Real Indian supplier invoice", f"supplier GSTIN {GSTIN}", "valid check digit",
        "valid" if is_valid(GSTIN) else "INVALID", is_valid(GSTIN))
    rec = next(r for r in v.results if r.check == "tax_reconciles_to_total")
    add("Real Indian supplier invoice", "arithmetic", "reconciles", rec.detail[:58],
        rec.outcome.value == "pass")
    slab = next(r for r in v.results if r.check == "tax_rate_on_a_real_slab")
    add("Real Indian supplier invoice", "mixed 28% + 18% rates", "not flagged",
        slab.detail[:58], slab.outcome.value == "pass")
    add("Real Indian supplier invoice", "overall", "no failures",
        "clean" if not v.failures else "; ".join(r.check for r in v.failures), not v.failures)
    if PDF.exists():
        s_ = analyze(PDF.read_bytes())
        add("Real Indian supplier invoice", "scanned bundle parses", "parses",
            f"{s_.revisions} rev · {(s_.info.get('Producer') or ['?'])[0][:22]}",
            s_.parse_error is None)


def main() -> int:
    run_nic_qr(); run_gstn(); run_irp(); run_real_supplier()
    run_third_party(); run_gov_pdfs()

    out = ["# Fixture results", "",
           "Generated by `eval/run_all_fixtures.py`. Every row is this repo's code run against",
           "a file committed in this repo.", "", "```bash",
           "./.venv/bin/python eval/run_all_fixtures.py", "```", ""]

    passed = sum(1 for r in rows if r[4] == "PASS")
    out += [f"**{passed}/{len(rows)} checks pass.**", ""]

    corpus = None
    for c, name, expect, got, verdict in rows:
        if c != corpus:
            corpus = c
            out += ["", f"## {c}", "",
                    "| fixture | expected | result | |", "|---|---|---|---|"]
        mark = "✅" if verdict == "PASS" else "❌"
        out.append(f"| `{name}` | {expect} | {got} | {mark} |")

    out += ["", "---", "",
            "## Not published here", "",
            "**107 personal PDFs** from the author's machine backed the structure and",
            "extraction measurements in `docs/13` and `docs/16`. They are personal documents,",
            "so only aggregates are reported. Reproduce the same measurement on your own files:",
            "", "```bash",
            "find ~/Documents ~/Downloads -maxdepth 5 -iname '*.pdf' > /tmp/pdflist.txt",
            "python3 eval/real_pdf_validation.py --from-list /tmp/pdflist.txt",
            "```", "",
            "**2,000 synthetic invoices** are generated deterministically from a seed rather",
            "than committed — `python3 eval/clean_fp_rate.py --n 2000`.", ""]

    (ROOT / "RESULTS.md").write_text("\n".join(out) + "\n")
    print(f"{passed}/{len(rows)} pass -> RESULTS.md")
    for c, name, _, got, verdict in rows:
        if verdict == "FAIL":
            print(f"  FAIL  {c} / {name}: {got}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

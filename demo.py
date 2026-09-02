"""The escalation demo — run this on camera.

Six moves a forger can make against one real invoice, each caught by a different
encoding. The last one fails nothing and still is not cleared.

The document is a GST e-invoice carrying NIC's OWN signed QR, from their published
API sandbox. The signature is the government's; it cannot be re-signed here, which
is the entire point of the layer.

    python demo.py            # step through, press Enter between moves
    python demo.py --auto     # run straight through, for recording
"""

from __future__ import annotations

import argparse
import copy
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from eval.make_einvoice_pdf import build as build_pdf          # noqa: E402
from verifier import verify                                    # noqa: E402
from verifier.models import Clearance, Invoice                 # noqa: E402

B, DIM, R = "\033[1m", "\033[2m", "\033[0m"
RED, GRN, YEL, CYN = "\033[31m", "\033[32m", "\033[33m", "\033[36m"

REAL = Decimal("7776.30")
FAKE = Decimal("9776.30")


def rule(ch="─"):
    print(DIM + ch * 78 + R)


def show(title: str, note: str, inv: Invoice, pdf: bytes | None):
    print(f"\n{B}{title}{R}")
    print(f"{DIM}{note}{R}\n")
    verdict = verify(inv, pdf_bytes=pdf, deep_extract=False)

    for r in verdict.results:
        if r.failed:
            print(f"  {RED}✗ {r.check}{R}\n      {r.detail}")
    if not verdict.failures:
        print(f"  {DIM}no check contradicted anything{R}")

    c = verdict.clearance()
    colour = {Clearance.FLAGGED: RED, Clearance.INSUFFICIENT: YEL,
              Clearance.CLEARED: GRN}[c]
    anchors = ", ".join(sorted(verdict.anchors_present())) or "none"
    print(f"\n  verdict: {colour}{B}{c.value.upper()}{R}"
          f"   {DIM}external anchors: {anchors}{R}")
    return verdict


def base_invoice() -> Invoice:
    """The invoice NIC's QR was actually signed over.

    Values taken from the SignedInvoice in the same sandbox response:
    AssVal 5970.00, IgstVal 716.40, cess 328.50 + 731.40, other charges 30.00
    (10 per item, 3 items) -> TotInvVal 7776.30.

    The seller GSTIN is left unset: this demo page does not print one, and the
    honest outcome for an absent field is NOT_APPLICABLE. NIC's sandbox seller
    value is a fabricated placeholder that fails its own check digit -- covered
    in tests/test_real_fixtures.py rather than dressed up here.
    """
    return Invoice(
        buyer_gstin="11AAACT3904F1ZZ",
        invoice_number="DD-20200804-9", invoice_date="2020-08-04",
        subtotal=Decimal("5970.00"), igst=Decimal("716.40"),
        cess=Decimal("328.50"), state_cess=Decimal("731.40"),
        other_charges=Decimal("30.00"), total=REAL,
        amount_in_words="Rupees Seven Thousand Seven Hundred Seventy Six Only",
        qr_payload=(Path(__file__).parent / "eval" / "fixtures"
                    / "nic_sandbox_qr.txt").read_text().strip(),
        text_layer_total=REAL,
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--auto", action="store_true")
    args = ap.parse_args()

    def pause():
        if not args.auto:
            input(f"\n{DIM}   [Enter]{R}")

    pdf = build_pdf()   # renders the NIC-signed invoice page

    print(f"\n{B}{CYN}THE EVIDENCE VERIFIER{R}")
    print(f"{DIM}One invoice. Six forger moves. A different encoding catches each one.{R}")
    print(f"{DIM}The QR is NIC's own signed payload — it cannot be re-signed here.{R}")
    rule("═")

    v = show("AUTHENTIC", f"as issued — total ₹{REAL}", base_invoice(), pdf)
    assert v.clearance() is Clearance.CLEARED
    pause(); rule()

    # 1 — repaint the total in the page image
    inv = base_invoice(); inv.total = FAKE
    show("MOVE 1 · inpaint the total in the image",
         f"₹{REAL} → ₹{FAKE}. The literature's best document model scores AUC 0.563 here.",
         inv, pdf)
    pause(); rule()

    # 2 — also fix the text layer
    inv = copy.deepcopy(inv); inv.text_layer_total = FAKE
    show("MOVE 2 · edit the PDF text layer too",
         "The pixels and the extracted text now agree with each other.", inv, pdf)
    pause(); rule()

    # 3 — also fix the amount in words
    inv = copy.deepcopy(inv)
    inv.amount_in_words = "Rupees Nine Thousand Seven Hundred Seventy Six Only"
    show("MOVE 3 · rewrite the amount in words",
         "The second, natural-language copy of the number now matches.", inv, pdf)
    pause(); rule()

    # 4 — also fix the arithmetic
    inv = copy.deepcopy(inv)
    inv.subtotal = Decimal("7970.00")      # +2000 on the taxable value
    show("MOVE 4 · make the arithmetic reconcile",
         "Subtotal and both tax lines adjusted so the sums close.", inv, pdf)
    pause(); rule()

    # 5 — rebuild the document cleanly; only the QR is left
    show("MOVE 5 · rebuild the PDF so there is no edit history",
         "Every printed number is now self-consistent. Only the signature disagrees.",
         inv, None)
    pause(); rule()

    # 6 — strip the QR
    inv = copy.deepcopy(inv); inv.qr_payload = None
    v = show("MOVE 6 · delete the signed QR",
             "Nothing fails now. He did not defeat the checks — he removed the evidence.",
             inv, None)
    assert not v.failures and v.clearance() is Clearance.INSUFFICIENT

    rule("═")
    print(f"""
{B}Nothing failed. It is still not cleared.{R}

  {DIM}"Clean" and "cleared" are different claims. Clearing needs an EXTERNAL
   anchor — evidence the forger does not author. He removed both.
   He gets a human reviewer, not an approval.{R}
""")
    pause()

    # the payment anchor closes it
    inv2 = copy.deepcopy(inv)
    inv2.payment_amount = REAL
    inv2.payment_id = "pay_MkT4Wq2bXn91Lz"
    inv2.payment_is_full_settlement = True
    show("THE ANCHOR OUTSIDE THE DOCUMENT",
         "For invoices with no QR, the Razorpay payment record is the anchor. "
         "You can inflate a receipt. You cannot inflate the payment it documents.",
         inv2, None)

    rule("═")
    print(f"\n  {B}I verify the facts, not the pixels.{R}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

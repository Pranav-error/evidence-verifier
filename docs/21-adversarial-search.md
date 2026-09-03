# 21 — Real inpainting, and a randomised adversary

Two things were circular, and this closes both.

## 1. The attack was simulated, never performed

Every "Attack B caught 100%" number modelled inpainting at the data layer — set
`invoice.total` to a new value, leave `text_layer_total` alone. A reasonable model. **Not a
demonstration.**

`eval/image_tamper.py` performs the edit on the **pixels**: OCR locates the printed total on the
rendered page, samples the local background, paints over the box, and redraws a different number
at a fitted font size. The result is re-encoded as a PDF and pushed through the real pipeline
with nothing told to it.

```
6,630 pixels repainted, ₹7776.30 → ₹9776.30

what the pipeline reads back, nothing supplied:
  QR decoded         yes
  OCR printed_total  9776.30      ← what the eye now reads
  text_layer_total   None         ← image-only PDF

verdict: FLAGGED
  qr_total_matches_printed
      signed total is 7776.3, document prints 9776.30 (off by 2000.00)
      — the QR cannot be re-signed
```

The detection is now a measurement rather than a model.

**Why this is not an offence tool:** it edits a synthetic invoice for a fictitious supplier
carrying NIC's *published sandbox* QR, whose signature can never verify against a real
transaction. It is a rectangle-and-redraw, not a generative model — the output would not survive
a human at full zoom. It exists to prove the detector sees a real pixel edit, and it cannot
produce a passable forgery of a real document.

## 2. Six hand-picked moves is grading your own homework

The coverage matrix tests moves chosen by hand, by the person who wrote the checks. `eval/adversary.py`
searches instead: **14 mutation types, composed up to four deep, at five magnitudes**, across
every field a forger could touch — totals, words, arithmetic, digit transposition, stripping the
QR, stripping the payment link, claiming a part payment, backdating, altering the invoice
number, swapping in a *different but valid* buyer GSTIN, adding phantom lines, dropping lines,
shifting money between CGST and SGST.

### The headline

```
category                 count  cleared    escape
--------------------------------------------------
MATERIAL overclaim        2302        0      0.0%
identity edit             1593      308     19.3%
cosmetic only             1859      584     31.4%
--------------------------------------------------
TOTAL                     5754      892     15.5%
```

**Not one of 2,302 material overclaims was cleared.** A material overclaim is a document whose
stated total exceeds the original by more than the rounding tolerance — money has actually moved.
That is the recall claim, and it now rests on attacks nobody designed.

The other two rows are the interesting ones, and neither is a hidden failure.

**Cosmetic (31.4%)** — stripping the amount-in-words, stripping the QR, claiming a part payment.
**No money moves in any of them.** They remove redundancy without changing the claim, and the
result is a document with less evidence, correctly reported as such.

**Identity edits (19.3%)** — this one found a real design flaw.

### The flaw: anchoring was per-document, and should be per-fact

A backdated invoice whose total matched its payment record was being **CLEARED** — while nothing
had verified the date at all.

`clearance()` asked "does this document have *any* external anchor?" But a payment record
corroborates the **amount** and nothing else. It says nothing about the invoice date, the invoice
number, or the buyer.

Fixed by making the mapping explicit:

| fact | anchored by |
|---|---|
| amount | `qr_total_matches_printed`, `total_matches_payment_record` |
| supplier / buyer | `qr_seller_gstin_matches`, `qr_buyer_gstin_matches` |
| invoice number | `qr_docno_matches` |
| date | `qr_date_matches_printed` |
| line count | `qr_item_count_matches` |

`CLEARED` is now explicitly a claim about **the amount**, and every verdict enumerates what it
could not corroborate:

```
payment record, no QR       anchored: [amount]
                            UNVERIFIED: buyer, date, invoice_number, line_count, supplier

signed QR present           anchored: all six
                            UNVERIFIED: (none)
```

That is the honest shape of the guarantee. The payment record is a strong anchor for the number
that matters in a dispute and a weak one for everything else — and a reviewer is now told which
is which instead of reading "cleared" as covering the whole page.

### What this changes about the pitch

The old claim — *"no tampered document is cleared"* — was true of six moves the author picked.
The claim that survives a randomised search is narrower and much stronger:

> **No document that materially overstates its amount is ever cleared** — 0 of 2,302 randomly
> composed attacks. Facts with no external corroboration are named in every verdict rather than
> covered by it.

## Status

**280 tests.** `tests/test_adversarial.py` re-runs the search in CI and asserts the material
escape rate stays at zero, so a future change that opens a hole fails the build.

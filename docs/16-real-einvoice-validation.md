# 16 — Six real GST e-invoices, and the 33% false-positive rate they exposed

`eval/fixtures/einvoice_json/` holds six **real e-invoice payloads in the official GSTN schema
v1.1** — the exact JSON a supplier's ERP submits to the Invoice Registration Portal. Downloaded
from [GSTZen's public sample library](https://my.gstzen.in/p/e-invoice-samples-list/).

Real GSTINs of registered entities, real HSN codes, and real commercial arithmetic: line
discounts, invoice-level discounts, other charges, CGST/SGST vs IGST, credit and debit notes,
and an export invoice to an unregistered buyer.

Every one is legitimate, so **every flag is a false positive**.

## First run: 2 of 6 flagged — a 33% false-positive rate

Against 0.00% on the synthetic corpus. Three distinct modelling errors, each one an assumption
that looked obviously right and was wrong.

### 1. Line-level discount

GSTN computes `AssAmt = Qty × UnitPrice − Discount`. On the real debit note that is
`1 × 3200 − 100 = 3100`. The code compared `qty × price` directly against the taxable value and
reported the line 100 rupees inconsistent.

### 2. Other charges

`OthChrg` — freight, insurance, packing — sits **between** the taxable value and the grand
total: `3100 + 558 tax + 400 charges = 4058`. The reconciliation had no term for it, so a
legitimate debit note looked 400 rupees short.

### 3. Invoice-level discount, and this is the subtle one

The code subtracted `ValDtls.Discount` from the subtotal. Plausible. Wrong.

```
sum(AssAmt) 4596.56  ==  ValDtls.AssVal 4596.56     <- discount NOT applied here
AssVal + tax 1288.44 - Discount 10 = 5875.00 == TotInvVal
```

The invoice-level discount applies **after tax**, on the way to the grand total. `AssVal` is the
plain sum of line values. Subtracting it at the subtotal made a legitimate invoice look 10
rupees short.

**A real document decided where that term belongs. A plausible guess had it in the wrong place.**

### After the fixes: 0 of 6 flagged

```
credit-note                    1.0 + tax 0.18 = 1.18
debit-note                     3100.0 + tax 558.0 + charges 400.0 = 4058.0
export-with-ship-to            64310.0 + tax 11575.8 = 75885.8
invoice-with-...-discount      4596.56 + tax 1288.44 - discount 10 = 5875
regular-b2b-cgst               5000 + tax 900 = 5900
regular-b2b-igst               5000 + tax 900 = 5900
```

## The error the synthetic corpus was hiding

Fixing the discount placement made the **synthetic** false-positive rate jump from 0.00% to
**19.75%**.

That number is the interesting one. The generator applied the invoice-level discount to the
subtotal, and the checker expected it there — **the generator and the checker shared the same
wrong assumption**, so they agreed perfectly and the corpus reported 0% while the model was
wrong. A self-generated corpus cannot find an error in the mental model that produced it.

Correcting the generator to match real GSTN semantics restored **0.00% across 2,000 synthetic
invoices**, now against the semantics real documents actually use.

## Other things real invoices taught

**`URP` is not a GSTIN.** An export invoice records an unregistered buyer as the literal string
`URP`. Feeding that to the check-digit routine fails it and accuses every legitimate export
invoice. It now maps to `None` → NOT_APPLICABLE.

**Real supplier GSTINs pass the check digit.** `29AAFCC9980M1ZR` and `29AADCG4992P1ZP` — real
registered entities — validate against the independently implemented base-36 checksum.

**A ₹1.00 credit note works.** Assessable value 1.00, tax 0.18, total 1.18. No division
surprises at the low end.

## Status

| | |
|---|---|
| Real GSTN e-invoices flagged | **0 / 6** |
| Synthetic invoices flagged | **0 / 2000** |
| Real PDFs (107) hard-flagged | **0 / 107** |
| Tests | **148** |
| Detection after every fix | inflating a real invoice's total is still caught |

## What real data has now cost, cumulatively

Seven false-positive defects, none of which synthetic data could surface:

| source | defect | rate |
|---|---|---|
| synthetic | exact amount-in-words comparison | 45.3% |
| synthetic | paise parser eating rupee words | 22.0% |
| synthetic | part payments read as overclaims | 7.75% |
| **107 real PDFs** | PDF-structure checks treated as hard failures | **12.5%** |
| **107 real PDFs** | `bytes(list)` TypeError | 10.3% unscannable |
| **6 real e-invoices** | line discount + other charges ignored | **33%** |
| **6 real e-invoices** | invoice-level discount applied at the wrong stage | (same 33%) |

## Still not validated

- **No real invoice PDF from a real supplier.** These are JSON payloads, not rendered documents.
  The layout parsers — which the `"Supplier"` bug in `docs/15` showed to be the fragile part —
  remain untested against real-world invoice layouts.
- **No signature verified.** Needs the IRP public certificate.
- **No real forgery.** Every tampered document is one this project generated.

---

# Addendum — real government PDFs

Six official PDFs downloaded from GSTN, the GST Council, CGST Hyderabad and CGST Chennai
(36 MB total, Microsoft Word / Adobe PDF Library / PowerPoint producers).

## The 37.4% gap is closed, and measured

| extractor | usable text on 113 real PDFs |
|---|---:|
| bundled regex scanner | 48 / 113 = **42.5%** |
| **pdfplumber** | 106 / 113 = **93.8%** |

`verifier.extract.text_layer()` now prefers pdfplumber and falls back to the dependency-free
scanner. The core verifier still runs on the standard library alone.

**The metric matters more than the number.** On GSTN's FAQ the regex scanner emits *more*
characters than pdfplumber — 40,971 against 38,166 — and none are usable, because it decodes a
custom-encoded font as mojibake. Asserting on character count would have passed a broken
extractor. The test asserts a known string can be found instead.

## A real IRN, from a primary source

GSTN's e-invoice FAQ, question 55, extracted through the real text path:

> **IRN is a unique 64-character hash, e.g.**
> `35054cc24d97033afc24f49ec4444dbab81f542c555f9d30359dc75794e06bbe`

That is primary-source confirmation of a fact this repo once recorded as **32 characters** from
a search summary. Now a fixture and a test.

## A defect real files exposed

PDF literal strings may be UTF-16BE with an `FE FF` BOM. Decoding as latin-1 produced
`þÿ M i c r o s o f t ® W o r d` on real Microsoft Word output — every government document in
the set.

Producer values are compared **across revisions** and printed in verdicts a human is meant to
check by hand. A mis-decoded string still compares equal to itself, so detection was unaffected
— but an unreadable explanation is a real defect in a glass-box tool. Fixed; the six producers
now read `Microsoft® Word 2010`, `Adobe PDF Library 10.0.1`, and so on.

## Also confirmed

- **No QR codes** in any of the six. They are specification documents, not issued invoices —
  the expected result, and worth stating rather than leaving as an untested assumption.
- **A real government document is not accused of forgery.** GSTN's FAQ carries two revisions;
  that raises a soft signal and no hard failure, exactly as `docs/13` designed.

## The honest remaining gap

**No rendered invoice PDF from a real Indian supplier** has been through this. What now exists:

| layer | validated against |
|---|---|
| QR decode + payload cross-checks | **NIC's own signed QR**, byte-exact off a rendered page |
| GSTIN checksum | **real registered entities'** GSTINs |
| Arithmetic, discounts, charges | **six real GSTN e-invoice payloads** |
| IRN format | **GSTN's own FAQ**, 64-hex |
| PDF structure + text extraction | **113 real PDFs** from 20+ producers |
| Layout / field parsing | ⚠️ **still only synthetic layouts** |

The last row is the gap. One real vendor invoice PDF — Tally, Zoho, or any B2B purchase — would
close it, and on the evidence of the `"Supplier"` bug in `docs/15`, layout parsing is where
parsers actually break.

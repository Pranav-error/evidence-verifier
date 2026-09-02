# 19 — A real Indian supplier invoice

`eval/fixtures/real_supplier_invoice/` holds the first **genuinely real, issued Indian GST tax
invoice** in this corpus. Everything before it was a schema payload, a specification document,
or synthetic.

| | |
|---|---|
| Supplier | VMINFOTECH, Ghatkopar West, Mumbai |
| GSTIN | `27AAEPM2067P1Z9` |
| Invoice | 198/GST/2022-23, 19 May 2022 |
| Taxable | ₹74,400.00 · CGST ₹9,496 · SGST ₹9,496 · **Total ₹93,392.00** |
| Producer | Online2PDF.com — a scan pushed through a web converter |

A **bundle**: several invoices and delivery notes in one PDF, with heavily garbled OCR
(`NTRAL GST@ 14%`, `'1,840.00`, `RUPEES N••.•~ Th~ Thou •• nd`). That mess is the point. It is
what a document actually looks like by the time it arrives as dispute evidence.

## What it confirmed

**The GSTIN check digit works on a real registered business.** `27AAEPM2067P1Z9` — expected
`9`, printed `9`, computed independently by this repo's base-36 implementation. The prefix `27`
matches the document's own printed `State Name: Maharashtra, Code: 27`.

Across every corpus now: **12 real GSTINs accepted, 4 placeholders rejected, no errors either
way.**

**The arithmetic reconciles to the rupee.** Six line items sum to ₹74,400; CGST equals SGST at
₹9,496; ₹74,400 + ₹18,992 = ₹93,392.

**The GSTIN survived OCR even when nothing else did.** It appears intact in the text layer of a
document whose tax lines came out as `NTRAL GST@ 14% 14% '1,840.00`.

> ⚠️ **Corrected in `docs/20`.** That observation was drawn from one document and was
> overstated as "a checksummed identifier is unusually robust to scanning damage". A later real
> e-way bill had its GSTIN damaged by OCR (`…B1ZU` read as `…B1UU`). The accurate claim is
> narrower and more useful: the GSTIN does **not** always survive OCR, but the check digit
> **detects the damage** instead of passing a wrong identifier through silently.

## The defect it exposed: mixed tax rates

**The invoice was flagged.** Every other check passed; `tax_rate_on_a_real_slab` fired.

A projector and screen at **28%** sit beside cables, a mounting kit and installation at **18%**.
The blended effective rate is **25.53%**, which matches no GST slab — because it is not supposed
to. Real invoices routinely carry goods at several slabs, and the check assumed one rate per
invoice.

### The fix

A blend of two slabs can produce any rate between them, so **the aggregate carries no signal
once rates differ**. When line-level rates are present and differ, each line rate is judged
against the slabs instead:

```
real mixed-rate invoice  ->  PASS  mixed-rate invoice; every line rate is a
                                   real slab (18%, 28%)
invented 17% line rate   ->  FAIL  line-level rate(s) 17% are not GST slabs
```

Detection is not weakened — an invented rate is still caught. One assumption that only held on
single-rate documents is gone.

## What it correctly declined

`find_total` returns **None** on this PDF, and that is right. It is a bundle containing several
totals (`1,27,120.00`, `2,06,915.00`, `228375.00`) with unreliable OCR. There is no single
grand total to find, and guessing one would produce a confident wrong verdict.

**The extractor declining on a genuinely ambiguous document is the behaviour the whole design
argues for**, and it is recorded as a failure in `RESULTS.md` rather than reclassified.

## Fourteen false-positive defects, by what found them

| found by | count |
|---|---|
| self-generated corpus | 3 |
| 113 real PDFs | 2 |
| 6 real GSTN e-invoices | 3 |
| 2 real IRP responses | 1 |
| 15 independently-authored layouts | 3 |
| real government documents | 1 |
| **1 real supplier invoice** | **1** |

**Eleven of fourteen were invisible to the corpus this project wrote.** The single real invoice
found a defect that 2,000 synthetic invoices, six real payloads and 128 real PDFs had all
missed — because it was the only document that mixed tax rates.

## Still not validated

- **No real forgery.** Every tampered document is generated here. This remains the largest gap
  and it is not closable without a real fraud corpus, which for obvious reasons is not published.
- **No signature verified** — needs the IRP public certificate.
- **RTL layouts unparsed** — declined, not wrong.

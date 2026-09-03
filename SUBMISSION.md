# Submission draft

Form: https://forms.gle/d9r2gvxp8cmoZhon9 · Track 02 — AI Risk Manager

Graded on four criteria: **Problem Taste · Build Quality · AI Judgment · Failure Recovery.**
Answers below are written to those.

---

## Project name

**The Evidence Verifier**

## Problem statement

Razorpay's Dispute Auto-Responder fetches evidence and submits it. Thirdwatch has scored RTO
risk since 2019. **Neither asks whether the document is real.**

In February 2026 AIForge-Doc measured the best document-specific forensic detector at
**AUC 0.563** on AI-inpainted financial documents, and GPT-4o at **0.509** — a coin flip. The
authors' word for the state of the art is *"blind."* Meanwhile AI-generated receipts went from
0% to 70.8% of detected fake receipts between March 2025 and May 2026, and India detected
**₹74,782 crore** of fake input tax credit in FY26 across 30,162 cases.

Every dispute, refund and claim is settled on documents nobody checks, and the standard way of
checking them stopped working.

**The idea:** stop asking whether the pixels are fake. A real invoice states the same fact in
several independent places — rendered pixels, PDF text layer, signed QR payload, line
arithmetic, amount-in-words, PDF structure. A forger must stay consistent across
representations no single tool shows at once. Forgery is a compression failure.

India is the one jurisdiction where this is cheap: a GST e-invoice carries a
government-signed QR, and a GSTIN carries a check digit.

## Repository

https://github.com/Pranav-error/evidence-verifier

## Video

*(unlisted URL)*

---

## What broke, and how it was resolved

**Primary answer. One story, told properly.**

### What broke

My false-positive rate was 0.00% across 2,000 invoices — and the number was a lie.

I only found out by loading six **real** GST e-invoice payloads from the public GSTN schema
library. Two of the six were flagged: a **33% false-positive rate** on real commerce against
0.00% on my own corpus.

### The investigation

Three modelling errors, each an assumption that looked obviously correct:

1. GSTN computes `AssAmt = Qty × UnitPrice − Discount`. I compared `qty × price` directly, so a
   real debit note looked ₹100 inconsistent.
2. `OthChrg` — freight, insurance, packing — sits between the taxable value and the grand
   total. I had no term for it, so the same note looked ₹400 short.
3. I subtracted the invoice-level discount from the **subtotal**. The real payload proves it
   applies **after tax**: `sum(AssAmt) == AssVal` exactly, and `AssVal + tax − Discount =
   TotInvVal`.

### The moment it actually broke

Fixing the third one made my **synthetic** false-positive rate jump from **0.00% to 19.75%**.

My generator applied the discount to the subtotal. My checker expected it there. **They shared
the same wrong assumption, agreed perfectly, and reported 0% while the model was wrong.**

> **A self-generated corpus cannot find an error in the mental model that produced it.**

### The fix

Not just the arithmetic. I changed how the project is validated. I stopped trusting any number
measured only against data I created, and went looking for corpora I did not author:

- **113 real PDFs** — found a quadratic regex taking **61 seconds** on one file, a `TypeError`
  making 10.3% of real PDFs unscannable, and a structure check firing on **12.5% of entirely
  legitimate documents**
- **15 independently-authored invoice layouts** — my field parsers scored **0/15**, with six
  **confidently wrong**. Line-anchored parsing took it to 13/15 with **zero wrong**
- **A real Indian supplier invoice** — flagged it, because a projector at 28% beside cables at
  18% blends to 25.53% and matches no GST slab. Real invoices mix rates; my check assumed one
- **Four court judgments and a CAG audit** — showed my threat model was single-document when
  real Indian invoice fraud is set-level, turning on invoice-number reuse

### What it cost, and what I learned

**24 defects found and fixed. 18 were invisible to my own corpus.**

The lesson generalised into a rule I now apply to measurement itself: *a number produced by a
system that grades its own homework is not evidence.* It changed the recall claim too — instead
of six attacks I picked by hand, a randomised search composes 14 mutation types up to four deep.
**0 of 2,302 material overclaims cleared**, against attacks I did not design.

Full register with all 24, each with what exposed it and the test pinning it:
[`FAILURES.md`](https://github.com/Pranav-error/evidence-verifier/blob/main/FAILURES.md)

---

## Two shorter ones, if there is room

**A test that would have passed a broken extractor.** I compared two text extractors by output
length. On GSTN's own FAQ the worse extractor emits **more** characters — 40,971 against 38,166
— and all of them are mojibake from a custom-encoded font. The test failed, correctly. Had I
asserted on length I would have shipped the broken one and called it validated. It now asserts
that a known string is findable.

**An anachronistic citation in a verdict.** I built a check on a real court finding — tax charged
on an invoice with no registration number — and cited *Rule 46 of the CGST Rules*. The invoice
in that case is dated **03.10.2002**; GST did not exist in India until **2017**. The principle
was sound, the statutory basis was mine, and it was fifteen years wrong. In a glass-box tool
whose verdicts are meant to be re-checked by hand, **a wrong legal basis printed in a verdict is
worse than none.**

---

## AI judgment — where AI is deliberately *not* used

The detection path uses **no ML, no network and no training.** Twenty-one deterministic checks
on the Python standard library.

That is a decision, not a limitation. The literature says the ML approach to this problem is
losing: **AUC 0.563** for the best document-specific model, **0.509** for GPT-4o. So pixel
forensics is demoted to one weak feature and everything load-bearing is arithmetic, a checksum,
or a government signature.

Where a model *is* used, it is a **glass-box additive model**, not gradient boosting with SHAP
attached. The field standard explains a black box's guess; here the inputs are already facts, so
a contribution **is** the explanation — every line re-checkable by hand in ten seconds.

And I nearly made the opposite mistake. Text extraction worked on only 37.4% of real PDFs, and
the obvious fix was to fall back to OCR. **That would have silently destroyed the core check** —
OCR reads pixels, which is the *rendered* encoding, not the text layer. On an inpainted invoice
OCR returns the forged total and agrees with the render by construction. The check passes, the
attack walks through, the suite stays green. `pdfplumber` fixed the text layer; OCR does a
different job. There is a test asserting OCR never populates that field.

## What it does not do

Stated because a panel that finds a hidden limit discounts everything else.

- **No real forgery has been run through it.** Every tampered document is one I generated. Court
  records tell me which patterns matter; they cannot give me a recall number
- **No cryptographic signature is verified** — that needs the IRP public certificate. The
  zero-key payload comparison carries the detection
- **Arabic and bilingual layouts are not parsed.** The extractor returns nothing rather than
  guessing, and that is recorded as a failure in `RESULTS.md`, not reclassified

## The measured claims

| | |
|---|---|
| False positives, all nine corpora | **0** |
| Material overclaims cleared | **0 of 2,302** randomly composed attacks |
| Attack B (diffusion inpainting) | caught **100%**, through real pixel edits |
| Real GSTINs | **15 accepted, 4 placeholders rejected** |
| Tests | **312** |
| Defects found and fixed | **24** — 18 invisible to my own corpus |

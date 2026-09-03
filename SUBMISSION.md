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

## Who this is for, and what it is worth

**The user** is the person or agent deciding whether to submit a piece of evidence to a bank —
Razorpay's Dispute Auto-Responder itself, or the risk-ops analyst behind it. Secondarily, the
merchant-onboarding reviewer: Razorpay's own blog attributes **58% of Indian payment fraud** to
faulty identity verification at onboarding.

**The pain point** is that they are deciding on documents nobody checked. The Disputes API
accepts PDF, PNG and JPG, requires at least one document to contest, and has a hard `respond_by`
deadline. Nothing in that loop asks whether the document is real — and a merchant who submits a
doctored delivery receipt escalates a lost chargeback into fraud liability.

**The business impact**, computed rather than asserted (`eval/economics.py`). Measured behaviour
in, merchant economics as explicit parameters, so nobody mistakes an assumption for a finding:

```
10,000 disputes · 25,000 evidence documents · 2% forged

MEASURED   wrongly flagged 0.00%   to review 9.50%   overclaims escaped 0.00%
ASSUMED    ₹45 per review (6 min @ ₹450/hr) · ₹8,500 avg dispute

  auto-cleared, no human time        22,172   (90.5% of genuine)
  routed to a reviewer                2,828   (283 analyst-hours)
  genuine documents wrongly accused        0   ← false-positive cost: ₹0

  loss without verification         ₹46.25 L
  review cost introduced             ₹1.27 L
  net                               ₹44.98 L
```

**The honest part is the break-even.** Below a fraud rate of **0.046%** the analyst time costs
more than the fraud avoided — computed by bisection, not estimated. That is the number that
tells a merchant whether to deploy this at all, and it exists because **abstention is the only
term in the model that spends human hours on documents that turn out to be fine.**

Which is why the design cares as much about the 9.5% abstention rate as the 0% false-positive
rate. A tool that flags nothing wrongly but sends half the queue to a human has not helped
anyone.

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

## The second thing that broke: I was inventing the threat model

**This is the answer I would give if asked what changed my mind about the problem itself.**

### The gap I could not close

Every detection number I had was against tampering **I invented**. I wrote the attacks and I
wrote the checks, so of course they met. To fix that I needed real forged invoices.

**They do not exist publicly.** DocTamper — the standard academic corpus — is licensed to
universities and research institutes only, and requires a signed form from a full-time employee
of one. I am a student. Beyond that I searched GSTN, the GST Council, two CGST zone portals,
GSTZen's sample library, and GitHub code search. Issued invoices carry real trading parties'
commercial details, so nobody publishes them — and nobody publishes fraud corpora at all.

For a while my honest position was: *"no real forgery has been tested, and that gap is not
closable from public sources."*

### The pivot

If I cannot get the forged documents, I can get the **adjudicated record of the forgeries**.

Indian courts and regulators publish judgments that describe, in detail and under adversarial
scrutiny, exactly how a fraud was detected — with the defence contesting every step. That is
better than a corpus in one specific way: **a corpus tells you what forgeries look like; a
judgment tells you what actually caught one.**

### What real fraud turned out to be

It contradicted my design.

**My threat model was single-document.** I was checking one invoice very carefully. Real Indian
invoice fraud is **set-level**, and four independent sources say so:

| source | the tell |
|---|---|
| Delhi HC CRL.A. 1142/2015 | *"the Invoice has unique number, which cannot be repeated in any other Bill given to any other Party"* |
| NCLT CP (IB)-443/ND/2023 | two invoices, same number, same date, same ₹50,93,032 |
| Jharkhand HC, Surendra Prasad v. CBI | 12 invoices sharing assignment number `20052345B001717` |
| **CAG audit of Jharkhand** | **360 fake invoices, ₹7.61 crore** — 12 sharing one code in a single example |

**Three courts and a government audit, across unrelated frauds, all turning on invoice-number
reuse — and I had no check for it.**

The NCLT case added two more I had not imagined:

- **The claim did not match the documents.** ₹1,88,66,181 claimed against nine invoices totalling
  ₹1,17,26,178 — a gap of ₹71,40,003 the petition never explained.
- **Threshold gaming.** The disputed ₹50,93,032 invoice existed to carry the claim over the
  ₹1 crore floor in Section 4 of the IBC. Without it the remainder came to ₹66,33,146 and the
  petition was dismissed.

And the CCI/NCLAT bid-rigging record showed a pattern my new check **still missed**: three
invoices to three different bidders, at `2:37 PM` on three different days. Different numbers,
different dates — so my amount/date/number fingerprint saw nothing. The investigator's own
question was *"How is the invoice submitted by your firm and that of M/s Yash Ornaments having
same time i.e. 02:37 PM?"* The answer was *"I do not know."*

### Scored against a judgment

I reconstructed the NCLT case from the figures in the order and ran the new checks, telling them
nothing about which document was disputed:

```
[FAIL] set.claim_matches_documents
       unexplained gap of 7140003.00
[FAIL] set.not_threshold_dependent
       above ₹1 crore — IBC Section 4 minimum default, but removing a single
       document of 5093032 drops it to 6633146.00. Examine that document first
```

**It named the exact invoice the Tribunal found fabricated, for the reason the Tribunal gave.**

### The discipline that came with it

I verified every factual claim against the primary source before using it. **Two did not
survive.** The CCI order was cited for invoice numbers that appear nowhere in it — they are in
the NCLAT appeal. And an audit figure was reported as 16 when the document says 12.

Verifying them also caught **two errors of my own**: a legal citation fifteen years anachronistic
to the case it rested on, and a fingerprint that missed the very case that motivated it.

### The limit, stated plainly

The judgments are public. **The exhibit scans are not.** I obtained no invoice images, so this is
an **externally verified evidence set, not an image corpus** — and **no detection metric in this
project is computed on it.** It tells me which checks should exist. The recall number remains the
one from a randomised adversary: **0 of 2,302 material overclaims cleared.**

I would rather say that than dress up six court cases as a benchmark.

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

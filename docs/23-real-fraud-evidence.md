# 23 — Court-verified fraud evidence, and what was checked

A set of real Indian invoice-fraud cases was proposed for this project. **Every factual claim
below was verified against the primary source before being used**, and two did not survive that
check. This document records what was verified, how, and what was wrong — including an error in
this project's own code.

> **What this is.** An externally verified *evidence set*: case numbers, exhibit IDs, invoice
> identifiers, amounts and the ground-truth findings of courts and regulators.
>
> **What this is not.** An image corpus. The judgments and regulatory orders are public; the
> underlying exhibit scans are generally **not** in the public electronic record. **No exhibit
> image has been obtained.** No claim here rests on one.

---

## ✅ Verified

### CBI v. M/s Dwarkadhish Spinners Ltd. — CC No. 266/19, Delhi District Court

Fetched the raw judgment and searched it directly. All confirmed verbatim:

| claim | status |
|---|---|
| Exhibit `Ex.PW8/A (D-4; page-272)` | ✅ appears verbatim, 5 occurrences |
| Amount ₹1,78,00,640 | ✅ 8 occurrences |
| Date 03.10.2002 | ✅ 11 occurrences |
| Issuer M/s AMBA Traders | ✅ 83 occurrences |
| *"the invoice dated 03.10.2002 (Ex.PW8/A) was not issued by M/s AMBA Traders"* | ✅ verbatim |
| The tax-without-a-number testimony | ✅ verbatim, see below |

> *"She disclosed that although it was claimed in the invoice that CGST was charged on the sale
> of machinery but the invoice did not contain the GST number of M/s AMBA Traders."*

### CAG audit of Jharkhand (2008) — the bitumen population

Downloaded the report and searched it. Both headline figures are verbatim:

> *"payment of Rs 7.61 crore was made for reported procurement and utilization of 4,286.295 MT
> bitumen against 360 fake invoices"*

> *"A contractor of RWD, Simdega, under agreement number 13F2/04-05, submitted **12 invoices
> bearing same code, 20052345B001717**, for Rs 19.20 lakh in support of purchase of 108.924 MT
> bitumen in December 2005."*

**A government audit finding 360 fake invoices, where the recorded tell is twelve documents
sharing one code.** That is population-level support for the duplicate-number check — no longer
just three judgments.

⚠️ One detail was wrong in the proposal: it said *"16 invoices reused the same invoice code"*.
The audit says **12**, for this contractor. Corrected.

### CCI soil-testing case — the invoice numbers are real, the citation was not

The proposal cited the **CCI order** for invoices `7000` / `7017` / `7001` at `2:37 PM`.

**Those strings do not appear in the CCI order.** Searched the downloaded PDF: zero hits for
each.

They are real — but they are in the **NCLAT appeal, Competition Appeal (AT) No. 38 of 2022**,
where the investigator puts it to the bidder directly:

> *"Invoice bearing no. 7000 dated 01.07.2017(2:37PM) issued in favour of M/s Satish Kumar
> Agarwal. Invoice bearing no. 7017 dated 17.07.2017(2:37PM) in favour of M/s Siddhi Vinayak &
> Sons & Invoice bearing no. 7001 dated 07.07.2017(2:37PM) in favour of M/s Yash Ornaments"*
>
> *"How is the invoice submitted by your firm and that of M/s Yash Ornaments having same time
> i.e. 02:37 PM?"* — *"I do not know."*

And the admission:

> *"submitted the said fake invoices with an intention to service the contract if it was awarded
> to my firms"*

**Right facts, wrong document.** Recorded because a citation that does not support its claim is
the kind of thing a panel checks.

---

## ❌ The error this found in my own code

`tax_charged_requires_gstin` cited **Rule 46 of the CGST Rules** as its legal basis, anchored to
the Dwarkadhish case.

**That invoice is dated 03.10.2002. GST did not exist in India until 1 July 2017.** The case
cannot be authority for a rule that post-dates it by fifteen years — and the witness's reference
to "CGST" on a 2002 document is modern terminology applied in testimony given decades later.

The **principle** the case supports is sound: tax charged with no registration number behind it
is a forgery indicator, and a court relied on exactly that. The **statutory citation** was mine
and it was anachronistic.

Fixed: the docstring now separates the court-cited principle from the current statutory basis,
and the verdict text no longer cites Rule 46 at a document that predates it. **A glass-box tool
that prints a wrong legal basis in its verdict is worse than one that prints none.**

---

## What the verified evidence changed in the code

### The CCI pattern was being missed entirely

The three invoices have **different numbers and different dates**. The identical-document
fingerprint — amount, date, number — misses them completely.

What they share is **the amount and the exact minute**, on three different days. Documents
produced in one sitting.

Added to `set.no_identical_documents_to_different_parties`:

```
3 documents for different parties carry the same amount (245000) and the same
time of day (14:37) on different dates — consistent with being produced in one sitting
```

That check exists because a real investigator asked a real question, and the answer was
*"I do not know."*

### Duplicate invoice numbers now have four independent sources

| source | finding |
|---|---|
| Delhi HC CRL.A. 1142/2015 | *"cannot be repeated in any other Bill given to any other Party"* |
| NCLT CP (IB)-443/ND/2023 | two invoices, same number, same date, same amount |
| Jharkhand HC, Surendra Prasad | 12 invoices sharing `20052345B001717` |
| **CAG Jharkhand audit** | **360 fake invoices**; 12 sharing one code in a single example |

Three courts and one government audit, across unrelated frauds.

---

## Cases recorded but not used

**S.G. Engineers v. Salcomp** (Madras HC 2023) — the complaint was **quashed**. Kept precisely
because it is the counterexample: an anomaly is not a fraud.

**CBI v. Rajesh Kumar Jain / Ambica Engineering** — a questioned invoice No. 218 (22.07.2007)
against a genuine No. 218 (23.06.2007), with described forensic differences in handwriting,
signature, printed vs handwritten numbering and missing contact details. **Not verified against
the primary source here**, and the proposal itself notes the court discussed deficiencies in the
comparison evidence. Classified `DISPUTED`, not used.

**DGGI Belagavi, ₹145 crore fake invoicing** (Aug 2025) — **not verified here.** Useful as
context for scale, not as evidence for any check.

**ESL / Electric Supply bankruptcy** (US) — a manipulated invoice at $144,470.35 against a
supplier-produced $70,758.71, and a two-page document whose header read *"Page 1 of 1"*.
**Not verified against the primary source here.** The header inconsistency is an interesting
structural tell and is recorded as a candidate, not a citation.

---

## The honest statement for the writeup

> We identified multiple court- and regulator-verified real-world fraudulent invoices, including
> forged supplier invoices, duplicated procurement invoices and manipulated amounts. The
> corresponding judgments and regulatory records are publicly available and every factual claim
> used here was checked against its primary source. However, the underlying exhibit images are
> generally not included in publicly accessible electronic case records, so these are maintained
> as an **externally verified real-fraud evidence set** rather than represented as an image
> corpus. **No detection metric in this project is computed on them.** They inform which checks
> exist; the measured numbers remain those in `docs/21`.

## Still true

**No real forged document has been run through this system.** The evidence set says which
patterns are worth checking — and it corrected the code twice — but it cannot produce a recall
number. The recall figure remains the one from the randomised adversary: **0 of 2,302 material
overclaims cleared.**

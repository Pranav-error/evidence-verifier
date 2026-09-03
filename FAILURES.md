# Failure register

Every defect found in this project, what it cost, what exposed it, and the test that now pins it.

**26 defects.** **Twenty were invisible to the corpus this project generated** — they required
real documents, an independently-authored corpus, or a randomised search.

| | |
|---|---|
| False-positive defects | 15 |
| Correctness / crash defects | 2 |
| Performance defects | 1 |
| Design flaws | 2 |
| Missing deliverables / wrong claims | 2 |
| Found by this project's own corpus | 6 |
| **Found only by outside data or search** | **18** |

---

## F-01 · Amount-in-words compared exactly
**Type** false positive · **Rate** 45.3% · **Found by** own synthetic corpus

Amount-in-words is conventionally whole rupees ("Rupees One Lakh Two Thousand Five Hundred
Seventy Two Only") against a total carrying paise (₹102,572.68). Ordinary Indian invoicing, read
as forgery.

**Fix** A documented sub-rupee tolerance. Safe because the check exists to catch material edits,
and none hides inside one rupee.
**Test** `test_checks.py::test_whole_rupee_rendering_is_not_a_forgery`

## F-02 · Paise splitter ate rupee words
**Type** false positive · **Rate** 22.0% · **Found by** own synthetic corpus

A greedy backward scan for "the trailing numeric run" swallowed rupee tokens, because a total
ending *"…Six Hundred Ten"* looks exactly like a trailing paise group. **₹286,610 was read as
₹286,600.10 — the parser accusing documents of its own error.**

**Fix** The paise clause is *delimited*, not inferred: after the last `and`, after the marker, or
absent.
**Test** `test_checks.py::test_paise_split_does_not_eat_rupee_words`

## F-03 · Part payments read as overclaims
**Type** false positive · **Rate** 7.75% · **Found by** own synthetic corpus

Comparing the invoice total against any captured amount. A **part payment** legitimately leaves
the total above the amount captured, and the document cannot say which case it is.

**Fix** Refuse to guess: the comparison runs only when the payment is *known* to fully settle.
**Test** `test_phase3.py::test_part_payment_is_not_an_accusation`

---

## F-04 · PDF-structure checks treated as hard failures
**Type** design flaw · **Rate** 12.5% · **Found by** 113 real PDFs

Measured on real, legitimate documents: **10.4%** carry more than one revision, **6.2%** are
modified after creation, **3.1%** change Producer. Re-saving a PDF is ordinary — a signature, a
form fill, a page rotation.

`pdfstruct.py`'s own docstring had said *"revision count is evidence, not proof"* since it was
written, while the code returned `FAIL`. **Real data proved the docstring right and the
implementation wrong.**

**Fix** `CheckResult.severity`. **HARD** = two encodings of one fact disagree, no innocent
explanation, and only these produce `FLAGGED`. **SOFT** = a circumstance more common among
forgeries that also happens innocently.
**Test** `test_phase2.py::test_structure_checks_raise_signals_not_failures`

## F-05 · `bytes(list)` TypeError
**Type** crash · **Rate** 10.3% of real PDFs unscannable · **Found by** 113 real PDFs

`bytes(raw.split())` — `bytes()` wants integers, not a list of byte strings. It **degraded
safely**: the broad `except` caught it and the file was recorded as unparseable. Nothing crashed
and nothing was wrongly accused, so the failure was invisible without real files.

**Fix** `b"".join(raw.split())`. 107/107 then scanned.

## F-06 · Quadratic regex
**Type** performance · **Cost** 61 s on a 10.7 MB file · **Found by** 113 real PDFs

`/Producer\s*\((.*?)\)` under `DOTALL`, once per info key. Where a key appears but its closing
parenthesis is far away, the engine rescans toward EOF from every start position — quadratic,
six times over. `extract_text()` had the same shape.

**A 1.5 KB synthetic PDF cannot expose this.**

**Fix** Every quantifier bounded. 61 s → 1.98 s; a 109 MB file went from timeout to 4.17 s.

**The severity was understated here for a day.** "61 seconds on one file" was the
bounded-scope measurement. The unbounded reality only became visible when two validation
runs started *before* the fix were found still executing **14 hours and 13.5 hours later**,
at 100% CPU, on the same home directory — roughly 27 CPU-hours consumed by a regex.

They were not stuck; they were making progress at a rate that would never finish. That is
the honest description of the defect: **on a real corpus it does not terminate in any
useful time**, which is why bounding the quantifiers was the only way to get a result at
all. Corrected after the processes were found and killed.

## F-07 · UTF-16 Producer mojibake
**Type** correctness · **Impact** unreadable verdicts · **Found by** real government PDFs

PDF literal strings may be UTF-16BE with an `FE FF` BOM. Decoding as latin-1 produced
`þÿ M i c r o s o f t ® W o r d` on every government Word document.

Detection was unaffected — a mis-decoded string still equals itself — but Producer values are
**printed in verdicts a human is meant to check by hand**, and an unreadable explanation is a
real defect in a glass-box tool.
**Test** `test_real_gstn_docs.py::test_producer_decodes_as_utf16_not_mojibake`

---

## F-08 · Line-level discount ignored
**Type** false positive · **Rate** 33% (with F-09, F-10) · **Found by** 6 real GSTN e-invoices

GSTN computes `AssAmt = Qty × UnitPrice − Discount`. On a real debit note that is
`1 × 3200 − 100 = 3100`. The code compared `qty × price` directly and called the line ₹100
inconsistent.
**Test** `test_real_einvoices.py::test_line_discount_is_subtracted_from_the_taxable_value`

## F-09 · Other charges ignored
**Type** false positive · **Found by** 6 real GSTN e-invoices

`OthChrg` — freight, insurance, packing — sits **between** the taxable value and the grand
total: `3100 + 558 tax + 400 = 4058`. The reconciliation had no term for it.
**Test** `test_real_einvoices.py::test_other_charges_sit_between_taxable_value_and_total`

## F-10 · Invoice-level discount applied at the wrong stage
**Type** false positive · **Found by** 6 real GSTN e-invoices · **⚑ the most important defect**

The code subtracted `ValDtls.Discount` from the subtotal. Plausible. Wrong. The real payload:

```
sum(AssAmt) 4596.56 == ValDtls.AssVal 4596.56     ← discount NOT applied here
AssVal + tax 1288.44 − Discount 10 = 5875.00 == TotInvVal
```

It applies **after tax**.

**Why this one matters most:** fixing it made the **synthetic** false-positive rate jump from
**0.00% to 19.75%**. The generator applied the discount to the subtotal and the checker expected
it there — **generator and checker shared the same wrong assumption**, agreed perfectly, and
reported 0% while the model was wrong.

> **A self-generated corpus cannot find an error in the mental model that produced it.**

**Test** `test_real_einvoices.py::test_invoice_level_discount_applies_after_tax_not_to_the_subtotal`

## F-11 · Compensation cess missing entirely
**Type** false positive · **Cost** ₹747.50 and ₹1,711.40 off · **Found by** 2 real IRP responses

Cess is levied on top of GST on tobacco, coal, aerated drinks and vehicles, in separate
`ValDtls` fields. The model had no term for it. **Six real GSTN payloads had not surfaced it,
because none carried cess** — two more real documents did.

**Fix** `cess` and `state_cess`, folded into the reconciliation and **excluded from the GST-slab
check**, since cess rates are unrelated to the slabs.
**Test** `test_real_irp_responses.py::test_arithmetic_reconciles_including_cess`

---

## F-12 · Field parsers scored 0/15
**Type** false positive · **Rate** 40% *confidently wrong* · **Found by** 15 independent layouts

Nine not found and **six confidently wrong**. The wrong half is the serious one — a missing
total degrades safely; a wrong total flows into a comparison and produces a confident wrong
verdict.

Three causes, all visible in one line — `Total AED 63.00`:

| cause | detail |
|---|---|
| Currency codes | The pattern knew `INR`, `Rs`, `₹`. Gulf invoices print `AED`, `SAR`, `KWD` |
| "Subtotal" contains "total" | A substring match read the subtotal as the grand total |
| Column headers | A header ending `… Unit Price Total` ran the match into row data |

**Fix** Line-anchored parsing — on every real layout the grand total is a labelled line with its
value at the end. **13/15 correct, 0 wrong.** The two misses are RTL layouts returning `None`.
**Test** `test_third_party_layouts.py::test_grand_total_extracted_from_the_pdf`

## F-13 · Discount semantics assumed one convention
**Type** false positive · **Found by** 15 independent layouts

"Discount" does not mean the same thing in two formats. GSTN applies it after tax; this schema
sometimes reports line discounts *already netted* into the subtotal. Subtracting blindly
reconciles one case and breaks the other **by exactly twice the discount**.

**Fix** Attribution: if the line discounts account for the invoice discount, it is
informational. Each loader owns its format's semantics.
**Test** `test_third_party_layouts.py::test_discount_semantics_are_format_specific`

## F-14 · GST slab check had no jurisdiction gate
**Type** false positive · **Found by** 15 independent layouts

A legitimate **Saudi invoice at 15% VAT** was flagged, because 0 / 0.25 / 3 / 5 / 12 / 18 / 28
are **Indian GST** slabs. UAE VAT is 5%.

**Fix** The check requires a supplier GSTIN before it will judge a rate.
**Test** `test_third_party_layouts.py::test_gst_slab_check_does_not_fire_on_a_saudi_invoice`

## F-15 · Mixed tax rates on one invoice
**Type** false positive · **Found by** 1 real Indian supplier invoice

A projector at **28%** beside cables and installation at **18%** blends to an effective
**25.53%**, matching no slab — because it is not supposed to. **Every other check passed on a
real invoice; this one flagged it.**

A blend of two slabs can produce any rate between them, so the aggregate carries no signal once
rates differ.

**Fix** Judge line-level rates when they differ. An invented 17% line rate is still caught.
**Test** `test_real_supplier_invoice.py::test_mixed_rate_invoice_is_not_flagged`

---

## F-16 · Anchoring treated as per-document
**Type** design flaw · **Rate** 19.3% of identity edits cleared · **Found by** randomised search

A **backdated invoice whose total matched its payment record was being CLEARED** — while nothing
had verified the date. `clearance()` asked "does this document have *any* external anchor?", but
a payment record corroborates the **amount** and nothing else.

**Fix** An explicit fact→check mapping. `CLEARED` is now a claim about the amount specifically,
and every verdict enumerates what it could not corroborate.
**Test** `test_adversarial.py::test_a_payment_record_anchors_only_the_amount`

## F-17 · Invoice-number parser matched a heading
**Type** correctness · **Found by** a real e-invoice render

`invoice_number` came back as **"Supplier"** — the pattern matched `INVOICE` in the heading
*"TAX INVOICE"* and took the next token.

**A field parser that confidently returns a wrong value is worse than one returning `None`.**
**Fix** Require an explicit `no` / `number` / `#` after the label word.
**Test** `test_extraction.py::test_invoice_number_requires_an_explicit_label`

## F-18 · A test asserted on character count
**Type** test defect · **Found by** a real government PDF

Comparing text extractors by output length. The regex scanner emits **more** characters than
pdfplumber on GSTN's FAQ (40,971 vs 38,166) and all of them are mojibake.

**The test failed correctly. Asserting on length would have passed a broken extractor.**
**Fix** Assert a known string is findable.

## F-19 · Cross-check broken by an unpassed argument
**Type** test defect · **Found by** an implausible result

The InterpretML comparison reported **0/6 feature-ranking overlap**, which looked like a
refutation. `feature_names` was never passed, so `term_names_` came back as `feature_0000…` and
every importance lookup silently returned `0.0` — the "ranking" was the columns in alphabetical
order.

**The tell:** the EBM's top six were exactly the first six alphabetically.
**Fix** Raise if term names do not match the columns. Corrected result: **top-3 identical, AUCs
within 0.004.**

## F-20 · The threat model was single-document
**Type** design gap · **Found by** two real Indian court judgments

Every check examined one document. Two adjudicated fraud cases say that is the wrong
unit.

**NCLT CP (IB)-443/ND/2023** — a claim of ₹1,88,66,181 rested on nine invoices
totalling ₹1,17,26,178, an unexplained gap of ₹71,40,003. The disputed invoice
`AV/2022-23/028` for ₹50,93,032 existed to carry the claim over the ₹1 crore
statutory floor; without it the remainder came to ₹66,33,146 and the petition was
dismissed. The tell was a second invoice `AV/2022-23/-28`, same date, same amount.

**Delhi HC CRL.A. 1142/2015** — the supplier's own witness deposed that *"the Invoice
has unique number, which cannot be repeated in any other Bill given to any other
Party"*, and the same number appeared on a bill to a different company.

**Both turn on invoice-number reuse. Neither is visible from a single document.**

**Fix** `verifier/document_set.py` — five cross-document checks: repeated numbers
(hard), near-duplicate numbers, claim vs sum of documents, threshold dependence, date
span. Scored against the NCLT figures, the threshold check names the exact invoice the
Tribunal found fabricated, for the same reason.
**Test** `test_document_set.py::test_threshold_dependence_points_at_the_disputed_invoice`

## F-21 · GST charged with no GSTIN went unchecked
**Type** missing check · **Found by** CBI v. Dwarkadhish Spinners, CC 266/19

On a fabricated invoice supporting a ₹7 crore loan: *"GST was charged on the sale of
machinery but the invoice did not contain the GST number of M/s AMBA Traders."* Only a
registered person may collect GST, and Rule 46 of the CGST Rules requires the number on
the invoice.

**Fix** `tax_charged_requires_gstin`, **soft** — a missing GSTIN is also exactly what OCR
damage looks like (see F-20's e-way bill).
**Test** `test_checks.py::test_gst_charged_without_a_gstin_is_a_signal`

## F-22 · The jurisdiction bug, made twice
**Type** false positive · **Found by** the third-party corpus, again

Adding F-21's check reintroduced **F-14** in a new place: it quoted the **Indian** CGST
Rules at a **Dubai** VAT invoice, because the generic loader carries a single foreign tax
line in `igst`, a field named after an Indian tax.

**The same mistake in two different checks.** The first fix gated one check on a GSTIN
being present; it did not establish a general rule, so the next check citing Indian law
repeated it.

**Fix** An explicit `tax_regime` on the document, set by the loader. Any check citing
Indian law must require it.
**Test** `test_checks.py::test_a_foreign_vat_invoice_is_not_judged_by_indian_rules`

## F-23 · An anachronistic legal citation in a verdict
**Type** correctness · **Found by** verifying a proposed source against the primary record

`tax_charged_requires_gstin` cited **Rule 46 of the CGST Rules**, anchored to CBI v.
Dwarkadhish Spinners. That invoice is dated **03.10.2002**; GST did not exist in India
until **1 July 2017**. The case cannot be authority for a rule that post-dates it by
fifteen years.

The principle the case supports is sound — a court did rely on tax being charged with no
registration number. The statutory citation was mine, and it was wrong.

**Why it matters:** this is a glass-box tool whose verdicts are meant to be re-checked by
hand. **A wrong legal basis printed in a verdict is worse than no legal basis.**

**Fix** The docstring separates the court-cited principle from the current statutory
basis; the verdict text no longer cites Rule 46.

## F-24 · The identical-document fingerprint missed the real case
**Type** missed detection · **Found by** verifying the CCI/NCLAT record

`set.no_identical_documents_to_different_parties` fingerprinted on amount, date and
number. The three invoices in Competition Appeal (AT) No. 38 of 2022 differ in **both
number and date** — 7000/01.07, 7017/17.07, 7001/07.07 — so the check missed them
entirely.

What they share is the amount and **the exact minute, 2:37 PM**, across three different
days and three different buyers. The investigator's own question was *"How is the invoice
submitted by your firm and that of M/s Yash Ornaments having same time i.e. 02:37 PM?"*

**Fix** Added a timestamp-collision fingerprint: same amount, same minute, different
parties.
**Test** `test_document_set.py::test_same_amount_and_minute_across_parties_is_caught`

## F-25 · False-positive COST was never computed
**Type** missing deliverable · **Found by** auditing against the track's stated bar

Track 02 asks for *"honest metrics including false-positive cost"*. This project had
exhaustive false-positive **rates** across nine corpora and had converted none of them
into money or review load. `docs/04` had even listed *"false-positive cost in rupees,
with teeth"* as a number to report, and it was never produced.

A rate is not a cost. 0.00% means nothing to a merchant until it is expressed as what
they pay and what they save.

**Fix** `eval/economics.py` — measured behaviour in, merchant economics as explicit
parameters, measured and assumed inputs printed separately so neither is mistaken for
the other.

Related: **Problem Taste** asks for target user, pain point and business impact, and the
README and submission draft scored **zero mentions** of any of them. A technically deep
project that never says who uses it.

## F-26 · An asserted break-even, contradicted by the table beneath it
**Type** wrong claim · **Found by** reading my own output

The economics model closed with *"below roughly 0.5% fraud the tool costs more in analyst
time than it saves."* The sensitivity table printed **directly underneath** showed a net
saving of **₹3.54 lakh at 0.2%** — contradicting the sentence by an order of magnitude.

The real figure is **0.046%**. I was wrong by a factor of ten, in prose, immediately above
the numbers that disproved it.

**Fix** `break_even_fraud_rate()` solves it by bisection, so the prose and the arithmetic
cannot disagree again.
**Test** `test_economics.py::test_break_even_is_computed_not_asserted`

**The pattern, for the fourth time in this project:** a plausible number written instead
of computed. F-10 was a discount stage assumed rather than read from a real payload; F-23
was a statute cited without checking its date; this was a break-even estimated with the
answer already on screen.

---

## Two bad ideas stopped by measuring first

Neither became a defect, because the measurement came before the code.

**"If one edit makes a GSTIN valid, call it OCR damage."** Measured: an invalid GSTIN has on
average **14.4 valid single-edit neighbours** out of 525, because the check digit constrains one
character in 36. The rule is worthless and would have opened a hole. Narrowed to position 13,
where `Z` is the convention and the coincidence is 1-in-36.

**"Use OCR as a fallback where the text layer is missing."** That would have **collapsed two
independent encodings into one**. OCR reads pixels — encoding #1, not the text layer. On an
inpainted invoice OCR returns the *forged* total and agrees with the render by construction: the
check passes, the attack walks through, and the suite stays green. Worse than no check, because
it looks like coverage.
**Test** `test_extraction.py::test_ocr_never_populates_the_text_layer_field`

---

## What found what

| source | defects |
|---|---|
| Own synthetic corpus | F-01, F-02, F-03 |
| 113 real PDFs | F-04, F-05, F-06 |
| Real government PDFs | F-07, F-18 |
| 6 real GSTN e-invoices | F-08, F-09, **F-10** |
| 2 real IRP responses | F-11 |
| 15 independently-authored layouts | F-12, F-13, F-14 |
| 1 real Indian supplier invoice | F-15 |
| A real e-invoice render | F-17 |
| Randomised adversarial search | F-16 |
| An implausible result, chased | F-19 |
| **Two real Indian court judgments** | **F-20** |
| **Four further judgments (CBI, CCI, Madras HC)** | **F-21, F-22** |
| **Verifying a proposed source against the primary record** | **F-23, F-24** |
| **Auditing against the track's stated bar** | **F-25, F-26** |

**6 of 26 came from this project's own corpus. 20 did not.**

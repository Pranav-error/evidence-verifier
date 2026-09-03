# 22 — Two court judgments, and the layer they say was missing

Until now every check in this project examined **one document**. Two real Indian judgments say
that is the wrong unit — and one of them lets the checks be scored against a conclusion a
Tribunal actually reached.

| case | what it is |
|---|---|
| **NCLT CP (IB)-443/ND/2023** | Section 9 IBC petition, New Delhi Bench-IV (Avik Televentures) |
| **Delhi HC CRL.A. 1142/2015** | CBI prosecution; a contractor's bill alleged forged |
| **Jharkhand HC, Surendra Prasad v. CBI** (2024) | Forged Indian Oil invoices for bitumen |
| **CBI v. Dwarkadhish Spinners**, CC 266/19 | Fabricated invoice + CA certificate for a ₹7 crore loan |
| **CCI Suo Motu 01/2020** | Bid-rigging; forged supplier invoices for tender eligibility |
| **Madras HC, S.G. Engineers v. Salcomp** (2023) | Alleged forged invoices — **complaint quashed** |

These are not invoices, and they are not a forgery corpus. They are something more useful:
**adjudicated records of how invoice fraud in India is actually detected.**

---

## What the NCLT case says

An operational creditor claimed **₹1,88,66,181** in default. The nine invoices actually filed
totalled **₹1,17,26,178** — a gap of **₹71,40,003** the petition never explained.

One invoice, `AV/2022-23/028` dated 07.10.2022 for **₹50,93,032**, was alleged forged. The tell,
in the Tribunal's words:

> *"the operational creditor had forged two invoices of same amount bearing same number"*

A second invoice `AV/2022-23/-28`, same date, same amount, also existed.

And the motive was arithmetic:

> *"the total of remaining 8 invoices is Rs. 66,33,146/- which is below the threshold limit as
> per Section 4 of the IBC"*

**₹1 crore is the statutory floor for admitting the petition at all.** Without the disputed
invoice the claim does not reach it. The petition was dismissed.

## What the Delhi HC case says

The prosecution rested on `Invoice No. BW/307/2007-2008`. The supplier's own witness deposed:

> *"the Ledger Account regarding the material sold to the parties, is maintained and the Invoice
> has unique number, which cannot be repeated in any other Bill given to any other Party"*

The same number appeared on a bill issued to a different company.

---

## The gap: real fraud is set-level

**Both cases turn on invoice-number reuse**, and one adds set arithmetic and threshold gaming.
**None of that is visible from a single document, however carefully it is checked.**

`verifier/document_set.py` adds five cross-document checks:

| check | severity | grounded in |
|---|---|---|
| `no_duplicate_invoice_numbers` | **hard** | Delhi HC — unique by construction, no innocent reading |
| `no_near_duplicate_invoice_numbers` | soft | NCLT — `AV/2022-23/028` vs `AV/2022-23/-28` |
| `claim_matches_documents` | soft | NCLT — the ₹71,40,003 gap |
| `not_threshold_dependent` | soft | NCLT — does the claim survive removing any one document? |
| `dates_consistent` | soft | — |

Only the exact-duplicate check is hard. A document set can be incomplete for innocent reasons —
a partial disclosure, a filtered date range, a document still in transit.

## Scored against the judgment

Reconstructing the case from the figures in the order, and running the checks:

```
[FAIL] set.claim_matches_documents
       claim of 18866181 is more than the 9 documents produced, which total
       11726178.00 — unexplained gap of 7140003.00

[FAIL] set.not_threshold_dependent
       the set totals 11726178.00, above ₹1 crore — IBC Section 4 minimum default,
       but removing a single document of 5093032 drops it to 6633146.00 — below
       that threshold. Examine that document first

[FAIL] set.no_near_duplicate_invoice_numbers
       AV/2022-23/-28 and AV/2022-23/028 reduce to the same number
```

**Given only the numbers, and told nothing about which document was disputed, the threshold
check names the exact invoice the Tribunal found fabricated — for the same reason the Tribunal
gave.**

That is the closest thing to a real detection result this project has. It is not a benchmark
score; it is one adjudicated case. But it is a case decided by a court, on evidence, and the
reasoning reproduces.

## The claim this supports, and the one it does not

**Supports:** the arithmetic and identity signals this project relies on are the ones that
actually decide Indian invoice-fraud matters. That was an assumption; it is now evidenced.

**Does not support:** any accuracy rate. One case is one case. `not_threshold_dependent` in
particular will fire on legitimate claims that happen to sit near a threshold — which is why it
is **soft**, and why its message says *"examine that document first"* rather than accusing
anything.

## Also exposed as a threat-model gap

The cases describe fraud this project still cannot see:

- **Circular trading** — invoices between related entities creating paper turnover. Needs a
  counterparty graph, not a document.
- **A genuine invoice used twice** — no document-level tampering at all. Only a ledger reveals it.
- **Backdating within a valid range** — the NCLT invoices span 08.04.2021 to 07.10.2022; nothing
  in a document proves it was issued when it says.

These are recorded in the threat model rather than left implicit, because a reviewer who has
read a real judgment will ask about them.

## MCP

Exposed as `verify_document_set`, so an agent that has fetched several evidence documents from a
dispute can cross-check them as a group rather than one at a time.

---

## Four further judgments

**Jharkhand HC, Surendra Prasad v. CBI (2024)** — forged Indian Oil invoices for bitumen.
Multiple invoices carried the identical assignment number `20052345B001717`:

> *"every invoice challan bears separate serial number and in any circumstance, it cannot be
> the same"*

**A third independent judgment on invoice-number reuse.** Three courts, three unrelated frauds,
one tell.

**CBI v. Dwarkadhish Spinners, CC 266/19** — a fabricated invoice from "M/s AMBA Traders"
supporting a ₹7 crore loan. The witness's own words:

> *"GST was charged on the sale of machinery but the invoice did not contain the GST number of
> M/s AMBA Traders."*

A concrete, single-document check this project did not have. Only a registered person may
collect GST, and Rule 46 of the CGST Rules requires the number on the invoice. Now
`tax_charged_requires_gstin` — **soft**, because a missing GSTIN is also exactly what OCR damage
looks like, as `docs/20` measured on a real e-way bill.

**CCI Suo Motu Case No. 01 of 2020** — bid-rigging in UP soil-testing e-tenders:

> *"the tax invoices issued by Today Tech Solutions for lab consumables to Yash Solutions, M/s
> Siddhi Vinayak and M/s Satish Kumar were identical in each and every aspect and appeared to be
> forged by these entities to obtain technical eligibility"*

A different fraud class. No single document was implausible — the tell was that three supposedly
competing bidders shared one. Now `set.no_identical_documents_to_different_parties`. The order
also relied on a common IP address, a shared login and a common auditor: **independence
violations between parties who should share nothing.**

**Madras HC, S.G. Engineers v. Salcomp (2023)** — and this one matters because the allegation
**failed**. Seven invoices, an alleged excess payment of ₹5,41,702.69, and an invoice that
*"does not find a mention in any of the statement issued by the Accused… handed over for the
first time"* a year later. The High Court **quashed the complaint**, finding no credible
evidence and directing the parties to civil remedies.

That is the counterexample this project needs on record. **An anomaly is not a fraud.** A
document appearing late has innocent explanations, courts say so, and it is why every set-level
finding here is soft and phrased as *"examine that document first"*.

### The jurisdiction bug, caught again

Adding the Rule 46 check reintroduced **F-14** in a new place: it quoted the Indian CGST Rules at
a Dubai VAT invoice, because the generic loader carries a single foreign tax line in a field
named after an Indian one. Fixed with an explicit `tax_regime` on the document — the check now
abstains unless the document actually claims the Indian GST regime.

**The same mistake, twice, in two different checks.** Recorded rather than quietly patched.

## Still not visible

The six cases together describe fraud this project cannot see:

- **Circular trading** between related entities, and **shared IP addresses, logins and auditors**
  — these need a counterparty graph, not a document
- **A genuine invoice used twice** — no tampering at all; only a ledger reveals it
- **Backdating within a valid range**, and a document produced late — the Salcomp signal, which
  needs a record of what was disclosed when
- **Signature and letterhead forensics** — Surendra Prasad turned partly on forensic signature
  comparison, and Dwarkadhish on a letterhead and stamp that did not match the firm's own

**308 tests.**

# 22 — Two court judgments, and the layer they say was missing

Until now every check in this project examined **one document**. Two real Indian judgments say
that is the wrong unit — and one of them lets the checks be scored against a conclusion a
Tribunal actually reached.

| case | what it is |
|---|---|
| **NCLT CP (IB)-443/ND/2023** | Section 9 IBC petition, New Delhi Bench-IV (Avik Televentures) |
| **Delhi HC CRL.A. 1142/2015** | CBI prosecution; a contractor's bill alleged forged |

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

**302 tests.**

# 20 — Three more real documents: OCR damage is not forgery

Three further real Indian documents — a merged e-way-bill/invoice set, a computer-purchase bill
bundle, and a sales-invoice manual. 33 MB, all scans, all `PDF 1.3`, single revision.

## Four more real GSTINs

| GSTIN | verdict | state |
|---|---|---|
| `27AAATV2239C1ZP` | **valid** | Maharashtra |
| `27AAACO2048K1ZF` | **valid** | Maharashtra |
| `27AAATM1969L1Z4` | **valid** | Maharashtra |
| `27AABCI5538B1UU` | **invalid** — expected `4`, got `U` | Maharashtra |

Three more real registered entities validating against the independently implemented base-36
check digit. **Total across every corpus: 15 real GSTINs accepted, 4 placeholders rejected.**

The fourth is the interesting one.

## The fourth: OCR damage, not forgery

Its context in the document:

```
Place of Dolivery SINDHI SOCIETY, GHEMBUR,MAHARASHTRA.4OOOTI
Document No. 26?3-2A24t11t          Documont Date 2St04t2A2S
Vslue of Goods 247820               H$N Code 8525 ... WlTlt CoNFERENCE
Reason ior Transporlatlon Outward - $upply
Transporter 27AABCI5538B1UU & INFOVISIOH SOLUTIONS PVT LTD
```

`Dolivery`. `GHEMBUR`. `4OOOTI` for 400071. `2St04t2A2S` for 25/04/2025. `INFOVISIOH`.

And **`27AABCI5538B1ZU` is a valid GSTIN.** The OCR read the `Z` as a `U`.

So the checksum failure is real, and its cause is a scanner — not a forger.

### Why this matters more than it looks

Flagging it as a hard failure would **accuse an honest merchant because their invoice was
scanned** — and scanned documents are precisely the population this tool is aimed at. A
check-digit failure has two causes, and conflating them is a false-positive engine.

### The rule, and the measurement that constrained it

The tempting fix is "if a single character edit makes it valid, call it damage." **That was
measured before it was built, and it is worthless:**

```
average valid single-edit neighbours of an INVALID GSTIN: 14.4 of 525 candidates
```

The check digit constrains only one character in 36, so almost every invalid GSTIN has a dozen
or more valid neighbours. "One edit fixes it" is no evidence at all.

The narrow case **is** evidence. **Position 13 is `Z` on essentially every real GSTIN** — it is
not a free variable. If that position holds something else *and* substituting `Z` yields a valid
check digit, that is a **1-in-36** coincidence rather than a 1-in-14 one.

So the repair is restricted to position 13, and the finding is reported as **soft** — it informs
the score and never condemns a document alone.

```
27AABCI5538B1UU  [soft]  reads as 27AABCI5538B1ZU with the conventional 'Z'
                         — consistent with transcription damage
27AAEPM2067P1Z9  [pass]  valid (Maharashtra)
29AAFCD5862R000  [HARD]  check digit is '0', expected 'R'
27AAPFU0939F1ZX  [HARD]  check digit is 'X', expected 'V'
```

Developer placeholders and wrong check digits stay hard. Only the specific signature of
transcription damage is softened.

## A correction to `docs/19`

`docs/19` said, from a single document: *"the GSTIN survives OCR even when nothing else does…
a checksummed identifier is unusually robust to scanning damage."*

**That was overstated from one sample, and this document disproves it.** The accurate claim is
narrower and more useful:

> The GSTIN does **not** always survive OCR. When OCR damages it, the check digit **detects the
> damage** rather than passing a wrong identifier through silently — which is what a check digit
> is for.

That is a better argument for the design than the original overclaim, and it only exists because
a second real document contradicted the first.

## Fifteen false-positive defects, by what found them

| found by | count |
|---|---|
| self-generated corpus | 3 |
| 113 real PDFs | 2 |
| 6 real GSTN e-invoices | 3 |
| 2 real IRP responses | 1 |
| 15 independently-authored layouts | 3 |
| real government documents | 1 |
| 1 real supplier invoice | 1 |
| **3 more real scanned documents** | **1** |

**Twelve of fifteen were invisible to the corpus this project wrote.**

## Not committed

These three PDFs are **not** vendored. They are 33 MB of third-party commercial documents
belonging to businesses that did not publish them for this purpose, and the fixture value is
fully captured by the GSTIN strings and the transcription-damage test. `docs/19`'s single
invoice is retained because it is the only end-to-end real example; these are cited, not copied.

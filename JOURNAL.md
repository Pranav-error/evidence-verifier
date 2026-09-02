# Build journal

What was built, in what order, and what went wrong. Written to be read by someone deciding
whether to trust the numbers — so the mistakes are here too, and there are a lot of them.

**Status:** 245 tests · 52/54 fixture checks · 0.00% false positives on every corpus ·
15 real GSTINs accepted, 4 placeholders rejected · **no tampered document cleared in any mode**

---

## How the idea was chosen

Track 02 prints four example directions. **Razorpay already ships two of them** — the Dispute
Auto-Responder, and Thirdwatch for RTO risk since 2019. The examples describe a problem space
they have largely solved, not a list of gaps.

The track sentence reads *"detector, **verifier** or auto-responder."* Verifier was the unclaimed
word, and the track's own "why now" explains why: AI-enabled fraud means **the evidence is now
synthetic**. Razorpay's responder fetches and submits evidence; nothing asks whether it is real.

**The idea:** a document states the same fact in several independent places — rendered pixels,
PDF text layer, signed QR payload, line arithmetic, amount-in-words, PDF structure. A forger must
stay consistent across representations no single tool shows at once. *Forgery is a compression
failure.*

DocForge-Bench (Mar 2026) lists exactly this as open: *"No existing method handles visual,
textual, and structural forgery modalities simultaneously."*

---

## Phases

| phase | built | outcome |
|---|---|---|
| **1** | L1 checksums, L2 arithmetic | 0% FP after fixing two bugs at 45.3% and 22.0% |
| **2** | L0 signed QR, L3 PDF structure | Attack B caught 100%; two holes remained |
| **3** | Real PDF bytes, payment anchor, three-way verdict | **No tampered document cleared** |
| **4** | Glass-box model, conformal thresholds | Worst held-out-mode AUC 0.9831 |
| **5** | QR decode, OCR, pdfplumber | Government QR decoded byte-exact off a page |
| **6** | Real-data validation | Ten more defects, none findable synthetically |

### The design decision that carried the most weight

Phase 2 ended with two tamper modes at **0% caught**. The instinct is to add a check that fires
on them — and that would have destroyed the false-positive rate.

Those forgers do not defeat the checks. They **remove the evidence**: strip the QR, flatten the
page, rebuild the PDF, and every check returns NOT_APPLICABLE. The document comes back spotless
because there is nothing left to check.

So the verdict became three-way — **FLAGGED / INSUFFICIENT / CLEARED** — where clearing requires
an *external anchor*: evidence the forger does not author. Two definitions were measured and
rejected first: a raw coverage floor routed **39% of authentic invoices** to review, and counting
the PDF text layer as an anchor **cleared a coherent rebuild 500/500**, because a forger who
rebuilds the file authors the text layer too.

What survived: the **signed QR** (needs a government key) and the **payment record** (lives in
Razorpay, not the document).

---

## Every false-positive defect, and what found it

Fifteen. **Twelve were invisible to the corpus this project generated.**

| # | defect | rate | found by |
|---|---|---|---|
| 1 | exact amount-in-words comparison | 45.3% | own corpus |
| 2 | paise parser eating rupee words | 22.0% | own corpus |
| 3 | part payments read as overclaims | 7.75% | own corpus |
| 4 | PDF-structure checks treated as hard failures | 12.5% | 113 real PDFs |
| 5 | `bytes(list)` TypeError | 10.3% unscannable | 113 real PDFs |
| 6 | quadratic regex — 61 s on one file | perf | 113 real PDFs |
| 7 | UTF-16 Producer mojibake | readability | real government PDFs |
| 8 | line discount ignored | 33% | 6 real GSTN e-invoices |
| 9 | other charges ignored | (same) | 6 real GSTN e-invoices |
| 10 | invoice discount applied at the wrong stage | (same) | 6 real GSTN e-invoices |
| 11 | **compensation cess missing entirely** | ₹747 / ₹1,711 off | 2 real IRP responses |
| 12 | field parsers **0/15**, six confidently wrong | 40% wrong | 15 independent layouts |
| 13 | discount semantics assumed one convention | — | 15 independent layouts |
| 14 | GST slab check had no jurisdiction gate | Saudi 15% VAT flagged | 15 independent layouts |
| 15 | **mixed tax rates** — 28% + 18% blends to 25.53% | real invoice flagged | 1 real supplier invoice |

### The single most important measurement

Fixing #10 made the **synthetic** false-positive rate jump from **0.00% to 19.75%**.

The generator applied the discount to the subtotal and the checker expected it there. **Generator
and checker shared the same wrong assumption**, agreed perfectly, and reported 0% while the model
was wrong.

> **A self-generated corpus cannot find an error in the mental model that produced it.**

That is the argument for real data in one number, and it is why the corpus kept expanding.

---

## Corpora, and what each is

| corpus | n | real? | flagged |
|---|---|---|---|
| Synthetic invoices | 2,000 | generated here | 0 |
| Real PDFs (personal, not published) | 113 | **real documents** | 0 hard |
| GSTN e-invoice payloads | 6 | **real schema, real GSTINs** | 0 |
| IRP responses | 2 | **real wire format**, `iss: NIC` | 0 |
| NIC signed QR | 1 | **government-signed** | passes |
| Government PDFs | 5 | **real documents** | 0 hard |
| Third-party layouts | 15 | synthetic, **independently authored** | 0 |
| Real supplier invoice | 1 | **real, issued** | 0 |
| Real scanned documents | 3 | **real, badly OCR'd** | 0 hard |

---

## Things this project got wrong, and corrected

Kept because a reader should be able to see the correction rate, not only the final numbers.

**IRN length recorded as 32 characters.** Taken from a search summary. GSTN's own FAQ, extracted
from a real PDF by this repo's text path, says *"IRN is a unique 64-character hash"*. Fixed, and
now a test.

**"A checksummed identifier is unusually robust to OCR."** Claimed in `docs/19` from a single
document. A later real e-way bill had its GSTIN damaged by OCR (`…B1ZU` read as `…B1UU`).
Corrected in `docs/20` to something narrower and more useful: the GSTIN does **not** always
survive OCR, but the check digit **detects the damage** instead of passing a wrong identifier
through silently.

**A test asserted on character count.** Comparing text extractors by output length — the bundled
regex scanner emits *more* characters than pdfplumber on GSTN's FAQ (40,971 vs 38,166) and all of
them are mojibake. The test failed correctly; asserting on length would have passed a broken
extractor. It now asserts that a known string is findable.

**A cross-check reported 0/6 feature-ranking overlap** against InterpretML, which looked like a
refutation of the hand-rolled additive model. `feature_names` was never passed to the EBM, so
`term_names_` came back as `feature_0000…` and every importance lookup silently returned `0.0` —
the "ranking" was the columns in alphabetical order. It now raises rather than comparing garbage.
Corrected result: **top-3 identical, AUCs within 0.004.**

**Test fixtures with invented GSTIN check digits.** Four tests failed on first run because the
fixture GSTINs were made up. The checker was right and the fixture was wrong — which is the same
job it does against a forger, at 1-in-36 odds.

**A blanket `*.pdf` gitignore** silently excluded 20 PDF fixtures. The tests passed locally
against untracked files; a fresh clone would have failed.

## Measurements that stopped a bad idea

**Was going to treat "one edit makes the GSTIN valid" as evidence of OCR damage.** Measured
first: an invalid GSTIN has on average **14.4 valid single-edit neighbours** out of 525, because
the check digit constrains one character in 36. The rule is worthless and would have opened a
hole. Restricted to position 13, where `Z` is the convention and the coincidence is 1-in-36.

**Was going to use OCR as a fallback for the 37.4% text-layer gap.** That would have collapsed
two independent encodings into one: OCR reads pixels, which is encoding #1, not the text layer.
On an inpainted invoice OCR returns the forged total and agrees with the render by construction —
the check passes, the attack walks through, the suite stays green. `pdfplumber` fixes the text
layer; OCR does a different job. There is a test asserting OCR never populates `text_layer_total`.

---

## Where it stands

**Validated against something real:** QR decode and payload cross-checks (NIC's signed QR,
byte-exact off a rendered page) · GSTIN checksum (15 real registered entities) · arithmetic
including discounts, charges and cess (6 GSTN payloads + 2 IRP responses + 1 real invoice) ·
IRN format (GSTN's own FAQ) · PDF structure and text extraction (113 real PDFs, 20+ producers) ·
layout parsing (15 independently-authored layouts).

**Not validated, stated plainly:**

- **No real forgery.** Every tampered document is generated here. This is the largest remaining
  gap and it is not closable from public sources — nobody publishes fraud corpora.
- **No signature verified.** Needs the IRP public certificate. The zero-key payload comparison
  carries the detection regardless.
- **RTL layouts unparsed** — the extractor returns `None` on Arabic and bilingual invoices.
  Declining, not guessing, and recorded as a failure in `RESULTS.md` rather than reclassified.

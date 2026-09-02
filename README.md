# The Evidence Verifier

**Is this document real?** — verification for dispute evidence, refund claims and GST invoices,
using cryptographic and arithmetic ground truth instead of pixel forensics.

Built for the Razorpay AI Buildathon, Track 02 — AI Risk Manager.

---

**Tested against 9 corpora — every one either real, or written by someone else.** A real
government-signed QR, six real GSTN e-invoice payloads, two real IRP responses, a real Indian
supplier invoice, 115 real PDFs, and 15 independently-authored layouts.
**15 real GSTINs accepted, 4 placeholders rejected, 0 false positives anywhere.**
Fifteen false-positive defects were found and fixed along the way — [twelve of them invisible to
this project's own corpus](#fifteen-false-positive-defects-and-what-found-each).

---

## Why pixel forensics is the wrong question now

In February 2026, [AIForge-Doc](https://arxiv.org/html/2602.20569v1) tested the state of the art
against AI-inpainted financial documents:

| detector | AUC on AI-inpainted | AUC on traditional forgery |
|---|---:|---:|
| TruFor — general SOTA | 0.751 | 0.96 |
| DocTamper — document-specific | **0.563** | 0.98 |
| GPT-4o — zero-shot | **0.509** ← coin flip | — |

The authors' word for the state of the art is **"blind."** Diffusion inpainting produces
statistically consistent pixels — no compression seam, no cloning signature, nothing classical
forensics was built to find.

Meanwhile AI-generated receipts went from **0% of detected fake receipts in March 2025 to 70.8%
by May 2026** (AppZen), and India detected **₹74,782 crore** of fake input tax credit in FY26
across 30,162 cases — more than double the prior year.

Every dispute, refund and claim is settled on documents nobody checks.

---

## The idea

**A real invoice states the same fact in several independent places. Ask whether they agree.**

A ₹6,200 total exists in six independent encodings, each written by a different actor with a
different tool at a different moment:

| # | Encoding | What can edit it |
|---|---|---|
| 1 | Rendered page pixels | image editor, diffusion inpainting |
| 2 | PDF text layer | PDF text editing — *a different object entirely* |
| 3 | Signed QR payload (JWS) | **nothing** — re-signing needs a government key |
| 4 | Line-item arithmetic | editing every line coherently |
| 5 | **Amount in words** | a second, natural-language copy of the number |
| 6 | PDF structure — xref, `/Producer`, `ModDate` | rebuilding the file |

### The forger runs out of moves

| move | what catches it |
|---|---|
| Inpaint the pixels | text layer still says ₹4,720 |
| Edit the text layer instead | OCR of the render disagrees |
| Edit both | amount-in-words still reads "Four Thousand Seven Hundred Twenty" |
| Edit all three | line items no longer sum |
| Edit all four | the signed QR carries the original, and cannot be re-signed |
| Rebuild the PDF to fix everything | xref chain, `/Producer` and `ModDate` all changed |

A document is a **redundant** encoding of a small set of facts, and forgery is a compression
failure. The forger must stay consistent across representations no single tool shows at once.

[DocForge-Bench](https://arxiv.org/html/2603.01433v2) (March 2026) lists this as an open
problem, verbatim: *"No existing method handles visual, textual, and structural forgery
modalities simultaneously."*

---

## Results

400 synthetic Indian GST invoices per mode, rendered to real PDF bytes, through the full cascade.

```
mode                              flagged  insuff  cleared
----------------------------------------------------------
AUTHENTIC (false positives)         0.0%    9.5%    90.5%
inpaint pixels only  ← the 0.563   100.0%   0.0%     0.0%
PDF-editor edit (incremental)     100.0%    0.0%     0.0%
coherent edit (incremental)       100.0%    0.0%     0.0%
coherent edit, rebuilt clean       90.5%    9.5%     0.0%
coherent, rebuilt, QR removed      77.5%   22.5%     0.0%
print-and-rescan                   77.5%   22.5%     0.0%
```

**No tampered document was cleared, in any mode. 0.00% of authentic documents wrongly flagged.**

The claim is deliberately narrow. **Not** "every forgery is detected" — a coherent rebuild with
the QR stripped is *genuinely indistinguishable* from an authentic B2C invoice, because there is
no evidence in either. It simply never gets **cleared**; it gets a human. The cost is 9.5% of
genuine documents sent to review — the abstention rate, and the honest price of never guessing.

### Generalisation: hold out a whole tamper mode

Random splits measure whether a model memorised one generator. Mode splits measure whether it
learned tampering. The cross-dataset forgery literature reports **100%→47%** collapses on this
test.

| held-out mode | AUC |
|---|---:|
| coherent edit, rebuilt clean | **0.9831** (worst) |
| coherent, rebuilt, QR removed | 0.9913 |
| print-and-rescan | 0.9938 |
| all others | 1.0000 |

No collapse — because the features are semantic facts, not learned pixel textures, so there is
no generator fingerprint to overfit to.

### False-positive cost, promised rather than observed

Split-conformal calibration on held-out authentic documents. **Distribution-free, finite-sample.**

| promised FPR | threshold | recall on tampered |
|---:|---:|---:|
| 0.1% | *refused — n too small* | — |
| 0.5% | 0.9333 | 89.5% |
| 2.0% | 0.9283 | 90.8% |
| 10.0% | 0.9171 | 95.7% |

At α=0.1% with n=200, no threshold can honour the bound, so the code **refuses** rather than
returning a number it cannot stand behind. That refusal is tested.

---

## See it work

```bash
python3 -m venv .venv && ./.venv/bin/pip install -r requirements-extract.txt
./.venv/bin/python demo.py
```

Six forger moves against one invoice carrying **NIC's own signed QR**. Every failure line is
real output. The failures peel off one at a time as the forger fixes each encoding — until only
the government signature is left standing, and then he deletes it:

```
MOVE 1  inpaint the total          qr_total · tax_reconciles · words · text_layer
MOVE 2  edit the text layer too    qr_total · tax_reconciles · words
MOVE 3  rewrite amount-in-words    qr_total · tax_reconciles
MOVE 4  make the arithmetic close  qr_total
MOVE 5  rebuild the PDF clean      qr_total   ← the QR cannot be re-signed
MOVE 6  delete the QR              nothing fails — and it is INSUFFICIENT, not CLEARED
```

> **"Clean" and "cleared" are different claims.** He did not defeat the checks; he removed the
> evidence. He gets a human reviewer, not an approval. And for invoices with no QR, the Razorpay
> payment record is the anchor — you can inflate a receipt, you cannot inflate the payment it
> documents.

## Run the tests

```bash
python3 -m venv .venv && ./.venv/bin/pip install pytest
./.venv/bin/python -m pytest tests/ -q          # 96 passed

python3 eval/clean_fp_rate.py --n 2000          # false positives on authentic invoices
python3 eval/pdf_coverage.py --n 400            # coverage matrix, real PDF bytes
./.venv/bin/python eval/train_model.py --n 400  # held-out mode + conformal thresholds
```

The shipped detector (`verifier/`) uses **the Python standard library only** — no ML, no
network, no training in the detection path. `interpret-core` and `scikit-learn` are optional and
used only by `eval/cross_check_ebm.py`.

---

## Design decisions that produced the 0%

**Three-valued outcomes.** A check that cannot run returns `NOT_APPLICABLE`, never `FAIL`.
Conflating *absent* with *inconsistent* is the fastest way to build a detector that fires on
genuine paperwork. Three false-positive bugs were caught this way and fixed before they could
reach a demo — **45.3%** (exact amount-in-words comparison), **22.0%** (the paise parser eating
rupee words, so the parser accused documents of its own error) and **7.75%** (part payments read
as overclaims). Each is now a regression test.

**"Clean" and "cleared" are different claims.** A forger who strips the QR and flattens the page
does not defeat the checks — they *remove the evidence*, and every check returns N/A. So the
verdict is three-way: `FLAGGED` / `INSUFFICIENT` / `CLEARED`, where clearing requires an
**external anchor**: evidence the forger does not author — the signed QR, or the payment record.
Two other definitions were measured and rejected, including counting the PDF text layer, which
cleared a coherent rebuild 500/500.

**A glass box, not SHAP over a black box.** The inputs are already facts, so an additive model's
contribution *is* the explanation:

```
shipping_proof_TXN8841.pdf                                    0.87
  GSTIN check digit failed                                   +0.41
  3 incremental updates, /Producer changed between them      +0.28
  Line items sum ₹4,720; stated total ₹6,200                 +0.18
```

Every line is a fact a reviewer can re-check in ten seconds.

---

## What it was tested against

Nine corpora. **Every one either real, or written by someone else.**

| corpus | n | what it is | flagged |
|---|---|---|---|
| **NIC signed QR** | 1 | The **government's own** signed e-invoice QR, from NIC's API sandbox docs. Authentic IRP wire format, RS256, `iss: NIC` | passes |
| **GSTN e-invoice payloads** | 6 | Official GSTN schema v1.1 — the exact JSON an ERP submits to the IRP. **Real GSTINs of registered entities.** Credit note, debit note, export, discounts | **0** |
| **IRP responses** | 2 | Two independent **real IRP responses** from unrelated public repos, both `iss: NIC`, both dual-JWS (`SignedInvoice` + `SignedQRCode`) | **0** |
| **Real Indian supplier invoice** | 1 | A genuinely issued invoice — VMINFOTECH Mumbai, GSTIN `27AAEPM2067P1Z9`, ₹93,392, scanned via Online2PDF | **0** |
| **Real scanned Indian documents** | 3 | E-way bills, purchase bundles. Badly degraded OCR — `Dolivery`, `GHEMBUR`, `4OOOTI`, `INFOVISIOH` | **0** hard |
| **Government PDFs** | 5 | GSTN, GST Council, CGST zones. Real Word/Adobe producers | **0** hard |
| **Personal PDFs** | 107 | 183 MB, 20+ producers, real-world diversity | **0** hard |
| **Third-party layouts** | 15 | Synthetic but **independently authored**, with ground truth. UAE/Saudi/Kuwait, Arabic, multi-page, poor-scan | **0** |
| Synthetic invoices | 2,000 | Generated here | **0** |

Committed under [`eval/fixtures/`](eval/fixtures/). [`RESULTS.md`](RESULTS.md) is **generated** by
`eval/run_all_fixtures.py` — every row is this repo's code run against a file in this repo.

### The GSTIN check digit, on real registrations

**15 real GSTINs accepted, 4 developer placeholders rejected. No errors in either direction.**

```
27AAEPM2067P1Z9  VMINFOTECH, Mumbai — a real issued invoice        valid
29AAFCC9980M1ZR  29AADCG4992P1ZP  27AAEFP4570C1ZE  33AABCR0347P1ZA  valid
06AAMCS8709B1ZA  29AAACK5675N1ZU  29AEEPL0813J1ZK  11AAACT3904F1ZZ  valid
27AAATV2239C1ZP  27AAACO2048K1ZF  27AAATM1969L1Z4                   valid

29AAFCD5862R000  developer placeholder — three trailing digits    rejected
37BZNPM9430M1KL  03BZNPM9430M1KL  29AWGPV7107B1Z1                 rejected
```

### End to end, on a government-signed payload

An e-invoice PDF carrying **NIC's own signed QR** as a real scannable image. Everything read
back off the page with nothing supplied:

```
QR decoded : YES   900 bytes   byte-exact through render → raster → decode
[PASS] qr_total_matches_printed    signed 7776.3 matches printed 7776.30
[PASS] qr_seller_gstin_matches     [PASS] qr_buyer_gstin_matches
[PASS] qr_docno_matches            [PASS] qr_date_matches_printed
[PASS] irn_well_formed
```

Then inflate the printed total and leave the QR alone — the move a forger actually makes,
because re-signing needs the IRP private key:

```
FAIL: signed total is 7776.3, document prints 9776.30 (off by 2000.00)
      — the QR cannot be re-signed
```

---

## Fifteen false-positive defects, and what found each

**Twelve were invisible to the corpus this project generated.**

| defect | rate | found by |
|---|---|---|
| Exact amount-in-words comparison | 45.3% | own corpus |
| Paise parser eating rupee words | 22.0% | own corpus |
| Part payments read as overclaims | 7.75% | own corpus |
| PDF-structure checks treated as hard failures | **12.5%** | 107 real PDFs |
| `bytes(list)` TypeError | 10.3% unscannable | 107 real PDFs |
| Quadratic regex — **61 s** on one file | performance | 107 real PDFs |
| UTF-16 Producer mojibake | readability | government PDFs |
| Line discount ignored | **33%** | 6 real GSTN e-invoices |
| Other charges ignored | (same) | 6 real GSTN e-invoices |
| Invoice discount applied at the wrong stage | (same) | 6 real GSTN e-invoices |
| **Compensation cess missing entirely** | ₹747 / ₹1,711 off | 2 real IRP responses |
| **Field parsers 0/15, six confidently wrong** | 40% wrong | 15 independent layouts |
| Discount semantics assumed one convention | — | 15 independent layouts |
| GST slab check had no jurisdiction gate | Saudi 15% VAT flagged | 15 independent layouts |
| **Mixed tax rates** — 28% + 18% blends to 25.53% | real invoice flagged | 1 real supplier invoice |

### The measurement that justifies all of it

Fixing the invoice-discount bug made the **synthetic** false-positive rate jump from
**0.00% to 19.75%**.

The generator applied the discount to the subtotal; the checker expected it there. Generator and
checker **shared the same wrong assumption**, agreed perfectly, and reported 0% while the model
was wrong.

> **A self-generated corpus cannot find an error in the mental model that produced it.**

### Two examples of what real documents actually teach

**Compensation cess.** Two real IRP responses would not reconcile — off by ₹747.50 and
₹1,711.40. Cess is levied on top of GST on tobacco, coal, aerated drinks and vehicles, in
separate `ValDtls` fields. The model had no term for it. Six real GSTN payloads had not surfaced
it, because none of them carried cess.

**OCR damage is not forgery.** A real e-way bill's GSTIN failed its check digit — and
`27AABCI5538B1ZU` *is* valid. The OCR read `Z` as `U`, in a document that also produced
`Dolivery` and `INFOVISIOH`. Flagging that hard would accuse an honest merchant because their
invoice was scanned. The tempting fix — "if one edit makes it valid, call it damage" — was
**measured first and is worthless**: an invalid GSTIN has ~14.4 valid single-edit neighbours out
of 525. Position 13 is `Z` by convention, so that *specific* repair is 1-in-36 evidence, and only
that case is softened.

Full account in [`JOURNAL.md`](JOURNAL.md).

## Known limits, stated rather than found

- **Print-and-rescan** destroys the text layer and the QR's machine readability.
- **B2C receipts** below the e-invoicing threshold carry no signed QR at all.
- **A coherent rebuild with the QR removed** cannot be distinguished from a genuine B2C invoice
  — there is no evidence in either. It is never cleared, but it is not detected.
- **Text extraction**: the dependency-free scanner yields usable text on **42.5%** of 113 real
  PDFs; `pdfplumber` on **93.8%**. The core verifier still runs on the standard library alone.
- **No real forgery has been tested.** Every tampered document is generated by this project.
  This is the largest remaining gap and it is not closable from public sources — nobody
  publishes fraud corpora.
- **No signature verified.** Needs the IRP public certificate. The zero-key payload comparison
  carries the detection either way.
- **RTL layouts are unparsed.** The extractor returns `None` on Arabic and bilingual invoices —
  declining rather than guessing, and recorded as a failure in `RESULTS.md` rather than
  reclassified.
- **Shadow attacks** — well-formed, standard-compliant incremental updates — leave a revision
  chain, but so do legitimate workflows. Revision count is evidence, not proof, and is weighted
  as one feature among many.

---

## Defence only

This is a **detector**. The tamper generators that build the evaluation corpus live in the
quarantined `eval/` harness and are **not part of the shipped package**. Every document produced
is a synthetic invoice for a fictitious supplier, carrying a QR whose signature bytes are random
and could never verify against the IRP certificate.

**Nothing here forges a government signature, and nothing here could** — that needs a private key
held by the Invoice Registration Portal, which is the entire reason the layer works.

---

## Documents

| File | Contents |
|---|---|
| [`JOURNAL.md`](JOURNAL.md) | **The whole build, honestly** — every phase, all 15 false-positive defects, and what was got wrong and corrected |
| [`RESULTS.md`](RESULTS.md) | Generated pass/fail table over every committed fixture |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Fact-flow diagram, layer table, integration surface |
| [`docs/02-threat-model.md`](docs/02-threat-model.md) | Attack A vs Attack B; the six-encoding trap; coverage matrix |
| [`docs/03-verification-stack.md`](docs/03-verification-stack.md) | Layers L0–L4 in detail |
| [`docs/04-metrics-and-calibration.md`](docs/04-metrics-and-calibration.md) | The calibration finding; conformal risk control |
| [`docs/05-corpus.md`](docs/05-corpus.md) | Dataset licences; corpus design; the ethics boundary |
| [`docs/09`](docs/09-phase1-results.md)–[`12`](docs/12-phase4-results.md) | Measured results, phase by phase, including every bug found |
| [`docs/13-real-data-validation.md`](docs/13-real-data-validation.md) | **107 real PDFs** — four defects found, one design decision invalidated |
| [`research/sources.md`](research/sources.md) | Full bibliography with what each source established |

# The Evidence Verifier

**Is this document real?** — verification for dispute evidence, refund claims and GST invoices,
using cryptographic and arithmetic ground truth instead of pixel forensics.

Built for the Razorpay AI Buildathon, Track 02 — AI Risk Manager.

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

## Run it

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

## Validated against real documents

Every number above comes from a corpus this project generated, so the scanner was pointed at
**107 real PDFs — 183 MB, 20 distinct producers, no forgeries.** Every flag is a false positive
by construction. It found four defects synthetic data structurally could not expose:

| defect | effect |
|---|---|
| Quadratic regex (`(.*?)` under `DOTALL`) | 10.7 MB file took **61 s**; bounded, 1.98 s |
| `bytes(raw.split())` `TypeError` | **10.3%** of real PDFs unscannable — degraded *safely*, so no test caught it |
| **PDF-structure checks fired on 12.5% of legitimate documents** | forced the hard/soft split below |
| Text-layer extraction | usable on only **37.4%** of real PDFs |

**The design change.** 10.4% of genuine PDFs carry more than one revision, 6.2% are modified
after creation, 3.1% change Producer. Re-saving a PDF is ordinary. `pdfstruct.py`'s docstring
had said *"revision count is evidence, not proof"* since it was written — while the code
returned `FAIL`. Real data proved the docstring right and the implementation wrong.

Findings now carry a severity. **HARD** — two encodings of one fact disagree, no innocent
explanation, and only these produce `FLAGGED`. **SOFT** — a circumstance more common among
forgeries that also happens innocently; it feeds the score and never condemns alone. All three
structure checks are soft; the text-layer check stays hard.

```
real legitimate PDFs scanned      107 / 107
hard failures (false positives)     0 / 107 = 0.0%
soft signals (informative only)    14 / 107 = 13.1%
```

Cost: `coherent edit (incremental)` went from 100% to 90.5% hard-flagged, the remainder becoming
`INSUFFICIENT` rather than `CLEARED`. **No tampered document is cleared in any mode** — the
load-bearing property is unchanged.

```bash
find ~/Documents ~/Downloads -maxdepth 5 -iname '*.pdf' > /tmp/pdflist.txt
python3 eval/real_pdf_validation.py --from-list /tmp/pdflist.txt   # aggregates only
```

## Known limits, stated rather than found

- **Print-and-rescan** destroys the text layer and the QR's machine readability.
- **B2C receipts** below the e-invoicing threshold carry no signed QR at all.
- **A coherent rebuild with the QR removed** cannot be distinguished from a genuine B2C invoice
  — there is no evidence in either. It is never cleared, but it is not detected.
- **`verifier/textlayer.py`** yields a usable text layer on **37.4% of real PDFs** — measured,
  not estimated. CID fonts, custom encodings and object streams defeat a regex scanner;
  `pdfplumber` is a drop-in swap behind `extract_text()` and belongs there before production use.
- **No real GST invoice has been through this.** The 107 real PDFs validated the structure and
  extraction layers — where the bugs were — but they are papers and reports, not invoices. The
  signed-QR path, the GSTIN check digit and the arithmetic layer remain validated on synthetic
  documents only. **No real forgery has been tested.**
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

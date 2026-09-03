# The Evidence Verifier

**Razorpay AI Buildathon — Track 02, AI Risk Manager**
Planning and research repo. Build spec, threat model, and the full research trail.

> Every dispute, refund and claim is settled on documents nobody checks. As of 2026 those
> documents are AI-generated — and the best document-specific forensic detector scores
> **AUC 0.563** against them.
>
> Stop asking whether the pixels are fake. Ask whether the document's **six independent
> copies of the same fact** agree.

---

## The trap — this is the one idea

Document forensics asks: *is this pixel fake?* That is a statistical question, and it is the
question that is currently losing.

**A real invoice states the same fact in several independent places. Ask whether they agree.**

Take a ₹6,200 total on a GST invoice. That number exists in six independent encodings:

| # | Encoding | What can edit it |
|---|---|---|
| 1 | Rendered page pixels | Image editor, diffusion inpainting |
| 2 | PDF text layer | PDF text editing — *a different object entirely* |
| 3 | Signed QR payload (JWS) | **Nothing** — the forger does not hold the IRP key |
| 4 | Line-item arithmetic | Requires editing every line coherently |
| 5 | **Amount in words** — "Rupees Six Thousand Two Hundred Only" | A second, natural-language copy of the same number |
| 6 | PDF structure — xref chain, `/Producer`, `ModDate` | Rebuilding the file |

### The adversary runs out of moves

| Forger's move | What catches it |
|---|---|
| Inpaint the pixels | Text layer still says ₹4,720 — deterministic, no model |
| Edit the text layer instead | OCR of the rendered image disagrees |
| Edit both | Amount-in-words still reads "Four Thousand Seven Hundred Twenty" |
| Edit all three | Line items no longer sum |
| Edit all four | QR payload, which cannot be re-signed, carries the original |
| Rebuild the PDF to fix everything | xref chain, `/Producer` and metadata all scream |

**There is no move that escapes all six.** Not because the model is good — because a document
is a *redundant* encoding of a small set of facts, and forgery is a compression failure. The
forger must stay consistent across representations no single tool shows them at once.

### A March 2026 benchmark named this as the open gap

From DocForge-Bench's own future-work section, verbatim:

> **"No existing method handles visual, textual, and structural forgery modalities simultaneously."**

That is a literal description of this system, printed as an unsolved problem in the benchmark
that evaluated 14 methods across 8 datasets and concluded none of them work out of the box.

---

## Documents

| File | Contents |
|---|---|
| [`SUBMISSION.md`](SUBMISSION.md) | Draft answers for the application form |
| [`DIAGRAM.md`](DIAGRAM.md) | **Architecture reference** — the idea, the pipeline, the verdict, as diagrams |
| [`FAILURES.md`](FAILURES.md) | **Failure register** — all 19 defects, what exposed each, and the test pinning it |
| [`TESTS.md`](TESTS.md) | **Test inventory** — 282 tests by file and by kind, generated from source |
| [`JOURNAL.md`](JOURNAL.md) | **The whole build, honestly** — every phase, all 15 defects, and everything got wrong and corrected |
| [`docs/01-track-decision.md`](docs/01-track-decision.md) | Why Track 02 verifier; why not the four printed example directions |
| [`docs/02-threat-model.md`](docs/02-threat-model.md) | Attack A vs Attack B; the six-encoding trap; the coverage matrix |
| [`docs/03-verification-stack.md`](docs/03-verification-stack.md) | Layers L0–L4, cheapest and most certain first |
| [`docs/04-metrics-and-calibration.md`](docs/04-metrics-and-calibration.md) | The DocForge-Bench calibration finding; conformal risk control; the three numbers to report |
| [`docs/05-corpus.md`](docs/05-corpus.md) | Dataset licence findings; corpus design; the offence-capability boundary |
| [`docs/06-razorpay-integration.md`](docs/06-razorpay-integration.md) | Disputes API, the MCP dispute-tool gap, `razorpay/ifsc`, Blade, `ai-playbook` |
| [`docs/07-build-plan.md`](docs/07-build-plan.md) | Phases, and the three submission deliverables |
| [`docs/08-open-questions.md`](docs/08-open-questions.md) | What is still unverified and must be checked before committing |
| [`docs/09-phase1-results.md`](docs/09-phase1-results.md) | **Phase 1 results** — 0.00% clean-document FP rate, and the two bugs the experiment caught |
| [`docs/10-phase2-results.md`](docs/10-phase2-results.md) | **Phase 2 results** — L0 signed QR + L3 PDF structure; Attack B caught 100%; the two remaining holes |
| [`docs/11-phase3-results.md`](docs/11-phase3-results.md) | **Phase 3 results** — real PDF bytes, the payment anchor, and the three-way verdict: no tampered document cleared |
| [`docs/12-phase4-results.md`](docs/12-phase4-results.md) | **Phase 4 results** — glass-box model, conformal thresholds, held-out-mode generalisation, EBM cross-check |
| [`RESULTS.md`](RESULTS.md) | **Generated pass/fail table** — every committed fixture, every check |
| [`docs/13-real-data-validation.md`](docs/13-real-data-validation.md) | 107 real PDFs — four defects, one design decision invalidated |
| [`docs/16-real-einvoice-validation.md`](docs/16-real-einvoice-validation.md) | Six real GSTN e-invoices — 33% false positives |
| [`docs/17-real-irp-responses.md`](docs/17-real-irp-responses.md) | Two real IRP responses — the cess gap |
| [`docs/18-third-party-layouts.md`](docs/18-third-party-layouts.md) | 15 independent layouts — field parsers were 0/15 |
| [`docs/19-real-supplier-invoice.md`](docs/19-real-supplier-invoice.md) | **A real Indian supplier invoice** — the mixed-rate defect |
| [`docs/20-ocr-damage-vs-forgery.md`](docs/20-ocr-damage-vs-forgery.md) | Three more real scans — telling OCR damage from forgery |
| [`research/sources.md`](research/sources.md) | Full bibliography with what each source established |
| [`research/findings-log.md`](research/findings-log.md) | Every research finding from the session, with numbers |

---

## Status

**Phases 1–4 complete.** L0 (signed QR), L1 (checksums), L2 (arithmetic, amount-in-words),
L3 (PDF structure, text layer) and the cross-document payment anchor are built and measured
over real PDF bytes, with a glass-box model and conformal calibration on top —
**21 checks, 96 tests.** The detection layer itself uses no ML, no network and no training.

```bash
python3 -m venv .venv && ./.venv/bin/pip install pytest
./.venv/bin/python -m pytest tests/ -q          # 96 passed
python3 eval/clean_fp_rate.py --n 2000          # 0.00% false positives
python3 eval/pdf_coverage.py --n 400            # corpus-scale, real PDF byte path
./.venv/bin/python eval/train_model.py --n 400  # held-out mode + conformal thresholds
```

```
mode                              flagged  insuff  cleared
----------------------------------------------------------
AUTHENTIC (false positives)         0.0%    9.5%    90.5%
inpaint pixels only               100.0%    0.0%     0.0%
PDF-editor edit (incremental)     100.0%    0.0%     0.0%
coherent edit (incremental)       100.0%    0.0%     0.0%
coherent edit, rebuilt clean       90.5%    9.5%     0.0%
coherent, rebuilt, QR removed      77.5%   22.5%     0.0%
print-and-rescan                   77.5%   22.5%     0.0%
```

- **No tampered document was cleared, in any mode.** 0.00% of authentic documents wrongly
  flagged; 9.5% routed to human review
- **Attack B — diffusion inpainting — caught 100%** through the real PDF byte path, by three
  independent checks and no model. AIForge-Doc measured AUC **0.563** for the best
  document-specific pixel model and **0.509** for GPT-4o on this attack
- **The claim is deliberately narrow.** Not "every forgery is detected" — a coherent rebuild
  with the QR stripped is genuinely indistinguishable from an authentic B2C invoice, because
  there is no evidence in either. The claim is that **none of them is cleared**
- **Worst held-out-mode AUC 0.9831** — trained with a tamper mode entirely removed, then
  tested on it. No collapse, against the 100%→47% drops the cross-dataset literature reports
- **Conformal thresholds**: choose the false-positive rate you can live with and the threshold
  is derived, with a distribution-free finite-sample bound. At a promised 0.5% FPR, recall on
  tampered documents is 89.5%
- Three measured false-positive bugs were caught and fixed before they could reach a demo:
  45.3% (exact amount-in-words comparison), 22.0% (paise parser eating rupee words), 7.75%
  (part payments read as overclaims)

Two constraints found during research that change day one:

- **DocTamper is unusable** — non-commercial, universities and research institutions only,
  requires a signed form from a full-time employee of such an institute. See `docs/05-corpus.md`.
- **Razorpay test mode cannot create disputes** — no `POST /disputes` endpoint exists.
  A synthetic fixture set is required regardless. See `docs/06-razorpay-integration.md`.

Both point the same way: **no Indian GST invoice forgery corpus exists anywhere.** Building
one removes the licensing blocker and is a citable artifact in its own right.

---

## Ethics boundary

This is a **detector**. The track disqualifies anything offence-capable.

Any tampering generator used to build the evaluation corpus stays in a **non-shipped eval
harness**. Only the detector ships. This boundary gets its own section in the final README,
in the style of the `leakwatch` repo's "the line this tool does not cross."

# 12 — Phase 4 results: the model layer, and what it is honestly for

**Status: complete.** Glass-box additive model, split-conformal calibration, held-out-mode
generalisation, and a cross-check against a real InterpretML EBM. **96 tests.**

```bash
./.venv/bin/python -m pytest tests/ -q          # 96 passed
./.venv/bin/python eval/train_model.py --n 400  # the three evaluations
./.venv/bin/python eval/cross_check_ebm.py      # needs interpret-core
```

---

## What the model is for, stated before the numbers

The deterministic cascade already decides FLAGGED / INSUFFICIENT / CLEARED, with no training,
at 0% false positives and 0% cleared-in-error. **The model does not improve detection, and
claiming it does would be false.** It adds two things the cascade cannot:

1. **A ranking.** A reviewer facing 500 flagged documents needs to know which to open first.
   One contradiction from the signed QR is near-conclusive; a lone tax-slab miss is weak. The
   cascade calls both "flagged".
2. **A continuous score**, which is what conformal calibration needs to derive a threshold with
   a bounded false-positive rate.

---

## 1. In-distribution AUC: 0.9961 — and it means nothing

Reported because hiding it would be the dishonest move, and labelled degenerate because it is.
The deterministic checks separate this corpus without training, so a near-perfect
in-distribution number was guaranteed before any model was fitted. It is a baseline for the
held-out result, not evidence.

## 2. Held-out mode — the real test

Train with one tamper mode entirely removed, then test on it. Random splits measure whether the
model memorised *this generator*; mode splits measure whether it learned *tampering*.
Cross-dataset forgery literature reports **100%→47%** and **99%→50%** collapses that a random
split would never have revealed.

| held-out tamper mode | AUC | recall @ α=0.02 |
|---|---:|---:|
| inpaint pixels only | 1.0000 | 100.0% |
| PDF-editor edit (incremental) | 1.0000 | 100.0% |
| coherent edit (incremental) | 1.0000 | 100.0% |
| coherent edit, rebuilt clean | **0.9831** | 79.0% |
| coherent, rebuilt, QR removed | 0.9913 | 83.5% |
| print-and-rescan | 0.9938 | 87.8% |

**No collapse.** Worst held-out AUC 0.9831, against 0.9961 in-distribution.

**Do not oversell this.** The absence of collapse is a *property of the feature design*, not a
triumph of the model. The features are semantic facts — "the signed QR says a different total"
— not learned pixel textures, so there is no generator fingerprint available to overfit to. The
literature's collapses happen to models trained on textural artifacts specific to one forgery
tool. This design cannot make that mistake, which is the argument for it.

## 3. Conformal calibration

Threshold derived on 200 **held-out** authentic documents, never seen in training.

| promised FPR | threshold | recall on tampered |
|---:|---:|---:|
| 0.1% | *n too small* | — |
| 0.5% | 0.9333 | 89.5% |
| 1.0% | 0.9296 | 90.2% |
| 2.0% | 0.9283 | 90.8% |
| 5.0% | 0.9223 | 93.1% |
| 10.0% | 0.9171 | 95.7% |

The bound is **distribution-free and finite-sample**: it assumes only exchangeability, nothing
about the model or the score distribution.

**The 0.1% row is the method working, not failing.** With n=200 calibration points, no
threshold can honour α < 1/(n+1) ≈ 0.005, and the code says so instead of returning a number it
cannot stand behind. That refusal is tested.

This is the answer to Track 02's false-positive-cost bar: *choose your tolerance for wrongly
accusing a real customer, and the threshold is derived rather than tuned.*

## 4. What the model learned

Log-odds contributions, largest first:

```
total_matches_payment_record   contradicted +2.64   passed -2.72   n/a +0.25
qr_total_matches_printed       contradicted +1.53   passed -1.51   n/a +0.15
tax_reconciles_to_total        contradicted +0.61   passed -0.44   n/a +0.00
text_layer_matches_printed     contradicted +0.42   passed -0.46   n/a +0.21
pdf_producer_stable            contradicted +0.51   passed -0.34   n/a +0.00
pdf_single_revision            contradicted +0.51   passed -0.34   n/a +0.00
```

The two external anchors dominate, exactly as the threat model predicted — and the model was
never told they were special. Every row is a fact a reviewer can re-check by hand, which is the
difference between a glass box and SHAP over a black box.

---

## Why the model is hand-rolled, and the test that justifies it

Every feature takes three values (−1 could not run, 0 passed, 1 contradicted). For a
three-valued feature **an EBM's shape function degenerates to a three-entry lookup table**, so
the model is exactly:

```
score = sigmoid( intercept + Σ_f  w[f][value_of_f] )
```

That is what an EBM would learn on this feature space, written out — no dependency in the
shipped package, and directly readable weights.

That was a *claim*, so it was tested against the real thing:

| evaluation | ours | InterpretML EBM | delta |
|---|---:|---:|---:|
| in-distribution AUC | 0.9961 | 0.9969 | −0.0008 |
| held out: coherent edit, rebuilt clean | 0.9837 | 0.9880 | −0.0043 |

Top-6 feature ranking overlap: **4/6**, with the **top 3 identical**. The dependency-free
implementation costs ~0.004 AUC. The claim stands.

### A bug worth recording

The cross-check first reported **0/6 ranking overlap**, which looked like a flat refutation. It
was a wiring bug: `feature_names` was not passed to the EBM, so `term_names_` came back as
`feature_0000…` and every importance lookup silently returned `0.0` — producing a "ranking"
that was just the columns in alphabetical order.

The tell was that the EBM's top six were exactly the first six alphabetically. The script now
**raises** if the term names do not match the columns, rather than comparing garbage.

Same failure shape as the phase 1 and phase 3 false positives: a silent default producing a
confident wrong answer.

---

## Also fixed: a false statement on the verdict card

The explanation printed `has_external_anchor: contradicted`, because the three-value labels
(`could not run` / `passed` / `contradicted`) were applied to two derived features that carry
no check semantics. **A glass box that prints a wrong explanation is worse than a black box.**
Derived features now have their own labels, with a regression test.

---

## What was built

```
verifier/score.py         glass-box additive model: fit, score, explain, shape functions, AUC
verifier/conformal.py     split-conformal calibration with the finite-sample refusal
eval/build_dataset.py     QUARANTINED — feature matrix, mode-labelled for held-out splits
eval/train_model.py       QUARANTINED — the three evaluations
eval/cross_check_ebm.py   QUARANTINED — hand-rolled GAM vs InterpretML EBM
tests/test_phase4.py      23 tests: conformal bounds, the finite-sample refusal, AUC, GAM
```

---

## Next

- **MCP server** — `verify_document`, `check_gstin`, `verify_irn`, `explain_verdict`,
  `coverage_report`, composing with `mcp.razorpay.com`, which has no dispute tools.
- **Verdict UI** using Razorpay's Blade design system.
- The 5-minute video: the escalation demo, then the coverage matrix with its three honest holes.
- Still unresolved and unchanged: `docs/08-open-questions.md`, of which **Buildathon logistics
  is the one that actually gates a submission.**

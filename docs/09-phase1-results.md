# 09 — Phase 1 results

**Status: complete.** L1 + L2 built, measured, and tested. No ML, no network, no training —
every verdict is a fact a human can re-derive by hand.

```bash
python3 -m venv .venv && ./.venv/bin/pip install pytest
./.venv/bin/python -m pytest tests/ -q          # 29 passed
python3 eval/clean_fp_rate.py --n 2000          # false-positive experiment
python3 eval/detection_check.py --n 300         # adversary coverage
```

---

## Result 1 — clean-document false-positive rate: 0.00% on 2,000 authentic invoices

This experiment ran **before any forgery was built**, which is why it was worth running.

| check | ran | coverage | FP rate |
|---|---:|---:|---:|
| `gstin_valid.supplier` | 2000 | 100.0% | 0.00% |
| `gstin_valid.buyer` | 1308 | 65.4% | 0.00% |
| `gstin_state_matches_address` | 2000 | 100.0% | 0.00% |
| `ifsc_well_formed` | 1003 | 50.1% | 0.00% |
| `line_items_sum_to_subtotal` | 2000 | 100.0% | 0.00% |
| `line_amounts_internally_consistent` | 2000 | 100.0% | 0.00% |
| `tax_reconciles_to_total` | 2000 | 100.0% | 0.00% |
| `cgst_sgst_split_even` | 1400 | 70.0% | 0.00% |
| `tax_rate_on_a_real_slab` | 2000 | 100.0% | 0.00% |
| `words_match_numeral` | 1512 | 75.6% | 0.00% |

**Document-level FP rate: 0/2000 = 0.00%** against a 2% budget.

It did not start there.

### Two bugs it caught, both of which would have sunk the submission

**45.3% FP — exact comparison of amount-in-words against the numeral.**
Amount-in-words is conventionally written in whole rupees ("Rupees One Lakh Two Thousand Five
Hundred Seventy Two Only") against a total carrying paise (₹102,572.68). Ordinary Indian
invoicing, read as forgery.
**Fix:** a documented sub-rupee tolerance. Safe because the check exists to catch material
edits — inpainting 4,720 to 6,200 — and no such edit hides inside one rupee.

**22.0% FP — the paise splitter eating rupee words.**
A greedy backward scan for "the trailing numeric run" swallowed rupee tokens, because a total
ending in *"…Six Hundred Ten"* looks exactly like a trailing paise group. It read ₹286,610 as
₹286,600.10 — **the parser accusing documents of its own error.**
**Fix:** the paise clause is now *delimited*, not inferred — after the last `and`, or after the
marker, or absent entirely.

Both are locked in as regression tests.

### Why this experiment came first

A detector with a high clean-document FP rate is worthless regardless of how well it catches
forgeries, and no downstream calibration rescues it. Learning this on day one costs an hour.
Learning it the night before the video costs the submission.

**It is also a reportable result.** "Here is how often each layer misfires on genuine
documents" is exactly the honest-metrics posture Track 02 asked for, and almost nobody will
show it.

---

## Result 2 — adversary move-coverage (n=300 per move)

```
move                            caught      by
------------------------------------------------------------------------------
raise total only                100.0%      tax reconcile 100%, words match 77%
raise total, fix words          100.0%      tax reconcile 100%
raise total, fix words + tax     42.3%      tax rate on slab 42%          <-- HOLE
raise total, fix everything     100.0%      line items sum 100%
swap GSTIN (naive)              100.0%      gstin.supplier 100%
swap GSTIN (valid checksum)     100.0%      gstin state match 100%
inflate one line amount         100.0%      line amounts 100%, line sum 100%
```

### The hole is the most valuable finding here

**"Raise total, fix words + tax" is caught only 42.3% of the time.** The forger raises the
total, updates the amount-in-words footer, and pads a tax line so `subtotal + tax = total`
still holds. Only `tax_rate_on_a_real_slab` catches it — and only when the inflated effective
rate does not happen to land near another GST slab.

**This is the redundancy argument demonstrated rather than asserted.** L1+L2 leave exactly one
gap, and it is precisely the gap **L0 closes**: the signed QR payload still carries the
original total, and the forger cannot re-sign it. Phase 2 should show this move going from
42.3% to 100% when L0 comes online.

That is a far better demo than any F1 — a measured hole, then the layer that closes it.

### Also honest

"Raise total, fix everything" is caught at 100% only because that mutation raises the subtotal
without touching the line items. A forger who edits a line as well would defeat it too, and
would then also need to defeat L0. **Model that move in phase 2** rather than claiming coverage
the corpus did not test.

---

## What was built

```
verifier/
  models.py              Invoice, LineItem, CheckResult, Verdict
  engine.py              runs the cascade; a crashing check degrades to N/A, never FAIL
  checks/gstin.py        base-36 check digit, state codes, address cross-check
  checks/ifsc.py         format + razorpay/ifsc registry lookup (degrades without dataset)
  checks/arithmetic.py   line sums, tax reconciliation, CGST/SGST split, slab plausibility
  checks/words.py        Indian-scale words parser + comparison
eval/                    QUARANTINED — generators and experiments, never shipped
  generate_authentic.py  valid invoices with realistic mess (discounts, rounding, B2C gaps)
  clean_fp_rate.py       the false-positive experiment
  detection_check.py     the adversary coverage matrix
tests/test_checks.py     29 tests, including both FP regressions
```

### The design decision that produced the 0%

**Three-valued outcomes: `PASS` / `FAIL` / `NOT_APPLICABLE`.**

A check that cannot run — no amount-in-words printed, no buyer GSTIN on a B2C sale, no IFSC
dataset installed, an unparseable phrasing — returns `NOT_APPLICABLE`, never `FAIL`. Conflating
*absent* with *inconsistent* is the fastest way to build a detector that fires on a third of
genuine documents.

The feature vector encodes this as `1 = failed, 0 = passed, -1 = could not run`, so the EBM in
phase 3 can learn that inapplicability is its own signal rather than silently imputing a pass.

---

## Ethics boundary, as implemented

The mutations in `eval/detection_check.py` are **single-field edits to synthetic dataclasses**.
There is no rendering, no PDF, no image — nothing that could be passed off as a real document.
It is a test fixture, not a forgery tool, and it lives in the quarantined harness rather than
the shipped package. Phase 2's document-level tampering must hold the same line.

---

## Next: phase 2

- **L0 zero-key QR check** — QR payload vs printed fields. Expected to take the 42.3% hole to
  100%, which is the headline demo.
- **L3 PDF structure forensics** — `pdfid` / `qpdf`, xref chain, `/Producer` drift,
  text-layer-vs-OCR.
- Model the smarter forger who edits a line item as well.
- Re-run both experiments after each addition; the FP budget stays at 2%.

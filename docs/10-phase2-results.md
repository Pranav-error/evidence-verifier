# 10 — Phase 2 results

**Status: complete.** L0 (signed QR) and L3 (PDF structure + text layer) built, measured,
tested. 19 checks, **56 tests**, still **0.00% clean-document false positives**.

```bash
./.venv/bin/python -m pytest tests/ -q          # 56 passed
python3 eval/clean_fp_rate.py --n 2000          # 0.00% FP across 19 checks
python3 eval/detection_check.py --n 400         # 10 adversary moves
```

---

## Correction to earlier docs

**The IRN is 64 hex characters (a SHA-256 digest), not 32.** Earlier docs recorded 32 from a
search-result summary; the primary sources are unambiguous. The signed QR is JWS with
**SHA256RSA**, carrying `SellerGstin`, `BuyerGstin`, `DocNo`, `DocTyp`, `DocDt`, `TotInvVal`,
`ItemCnt`, `MainHsnCode`, `Irn`, `IrnDt`.

Also newly established, and worth a future check: **the IRN is itself a SHA-256 over the
supplier GSTIN, document number, document type and financial year.** If the exact preimage
concatenation can be confirmed, that is a *second* zero-key cryptographic check — recompute the
hash and compare. Logged in `docs/08-open-questions.md` rather than guessed at.

---

## Result 1 — L0 closed the phase 1 hole

The move that beat every L1/L2 check in phase 1 — raise the total, fix the amount-in-words,
pad a tax line so it reconciles — went from **42.3% → 93.5%** caught.

The remaining 6.5% is exactly the population with **no signed QR and no text layer**: a scanned
B2C receipt below the e-invoicing threshold. That is not a detector failure, it is a document
that carries fewer independent encodings to cross-check. The verdict reports it as degraded
coverage rather than as a pass.

## Result 2 — full coverage matrix (n=400 per move)

```
move                              caught      by
--------------------------------------------------------------------------------
inpaint pixels only (Attack B)    100.0%   tax reconcile 100%, text layer 78%, words 75%
raise total only                  100.0%   tax reconcile 100%, text layer 78%, words 75%
raise total, fix words            100.0%   tax reconcile 100%, text layer 78%, qr total 57%
raise total, fix words + tax       93.5%   text layer 78%, qr total 57%, tax slab 35%
raise total, fix everything       100.0%   line items sum 100%, text layer 78%, qr total 57%
swap GSTIN (naive)                100.0%   check digit 100%, qr seller 57%
swap GSTIN (valid checksum)       100.0%   state cross-check 100%, qr seller 57%
inflate one line amount           100.0%   line amounts 100%, line sum 100%
coherent print layer               57.5%   qr total 57%                          <-- HOLE
coherent + strip the QR             0.0%   NOTHING                               <-- HOLE
```

**Attack B — the attack the literature cannot solve — is caught 100%.** AIForge-Doc measured
the best document-specific pixel model at AUC 0.563 on diffusion inpainting and GPT-4o at 0.509.
Here it is caught deterministically, by three independent checks, with no model involved:
inpainting repaints the rendered total but cannot touch the text layer, the amount-in-words, or
the arithmetic.

---

## Result 3 — the two remaining holes, and this is the honest part

### Hole A — "coherent print layer": 57.5%

A forger who raises a line item, the subtotal, the tax, the total *and* the words together,
keeping the effective rate on its GST slab, defeats every arithmetic check by construction.
**Only the signed QR catches them** — and only on the ~60% of documents that carry one.

This is the redundancy argument working exactly as designed: internal consistency can be
forged, an external signature cannot.

### Hole B — "coherent + strip the QR": 0.0% at the data layer

The forger who realises the QR betrays them and deletes it. At the data layer, **nothing
catches this.** Reported rather than hidden.

Deliberately *not* fixed by making a missing QR a FAIL. The e-invoicing mandate keys off the
supplier's aggregate annual turnover, not the invoice value, so **whether a given document is
required to carry a QR is not inferable from the document itself.** Making absence a failure
would fire on every legitimate B2C receipt and destroy the 0% false-positive rate — trading a
real property for a fake one.

**The closure is structural, and it is tested.** Removing a QR from a PDF means saving the PDF,
which appends a revision:

```python
def test_stripping_the_qr_requires_a_resave_which_structure_catches():
    coherent_but_qr_stripped = _invoice(qr_payload=None)
    assert run(coherent_but_qr_stripped).clean                              # data layer: missed
    assert not run(coherent_but_qr_stripped, pdf=analyze(INCREMENTAL)).clean # with L3: caught
```

L3 catches it on `pdf_single_revision`, `pdf_producer_stable` and `pdf_moddate_consistent`.

**Open honestly:** the corpus has no PDFs behind it yet, so the coverage matrix runs with L3
structure checks inapplicable. The closure is proven on hand-built PDF fixtures, not measured
at corpus scale. Rendering the corpus to real PDFs is the next task, and until it is done the
matrix must be reported with that caveat attached.

---

## What was built

```
verifier/checks/qr.py        L0 — JWS decode, payload-vs-printed on total, seller GSTIN,
                                  buyer GSTIN, doc number, date, item count; IRN format
verifier/pdfstruct.py        L3 — raw-byte PDF scan: %%EOF and xref counting, /Prev chain,
                                  Producer/Creator/ModDate extraction and cross-revision diff
verifier/checks/structure.py L3 — checks over that scan, plus text-layer-vs-render
tests/test_phase2.py         27 tests including hand-built PDF revision fixtures
```

### Design decisions worth keeping

**Signature verification is declared, not stubbed.** `qr_signature_valid` returns
NOT_APPLICABLE with the reason, never a silent PASS. An unimplemented cryptographic check that
reports success is worse than no check.

**Case-insensitive QR field lookup.** Field casing varies between the IRP response, GSP
wrappers and ERP exports (`SellerGstin` / `sellerGstin`), so lookups do not assume one vendor's
convention.

**Raw-byte PDF scanning, no dependency.** A parsing library silently repairs malformed
structure, which is exactly the evidence we want to see. The byte scan also survives files that
break a given parser.

**Missing QR is NOT_APPLICABLE, never FAIL.** See Hole B above. This is the same discipline
that produced the 0% false-positive rate in phase 1.

---

## A note on the test fixtures

Four phase 2 tests failed on first run because the GSTINs in the fixture had invented check
digits. **The checker was right and the fixture was wrong** — `29AAPFU0939F1ZP` should have
been `29AAPFU0939F1ZR`.

Worth recording: the check digit caught a hand-written GSTIN on the first attempt, which is the
same job it does against a forger. One in thirty-six odds of guessing it.

---

## Next: phase 3

- **Render the corpus to real PDFs** so L3 is measured rather than only unit-tested, and the
  coverage matrix can report structure checks at scale.
- Model the print-and-rescan attack, which destroys the text layer and the QR — the third
  honest hole from the threat model, currently unmeasured.
- **EBM over the 19-feature vector**, with the `-1 / 0 / 1` encoding so inapplicability stays a
  signal rather than an imputed pass.
- **Conformal risk control** for a bounded false-positive rate with a finite-sample guarantee.
- Held-out forgery type as the generalisation test.

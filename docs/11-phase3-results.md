# 11 — Phase 3 results: real PDFs, the payment anchor, and the three-way verdict

**Status: complete.** The corpus now renders to real PDF bytes, so L3 is measured rather than
unit-tested. 21 checks, **73 tests**.

```bash
./.venv/bin/python -m pytest tests/ -q      # 73 passed
python3 eval/pdf_coverage.py --n 400        # corpus-scale, real PDF byte path
```

## The headline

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

**No tampered document was cleared, in any mode.** Authentic documents: **0.00% wrongly
flagged**, 9.50% routed to human review.

---

## The idea that made it work: "clean" and "cleared" are different claims

Phase 2 ended with two modes at **0% caught**. The instinct is to add a check that fires on
them. That instinct is wrong, and following it would have destroyed the false-positive rate.

Look at what those forgers actually do. They do not *defeat* the checks — they **remove the
evidence**. Strip the signed QR, flatten the page to an image, rebuild the PDF cleanly, and
every check returns NOT_APPLICABLE. The document comes back spotless because there is nothing
left to check.

So the verdict became three-way:

| Verdict | Meaning |
|---|---|
| `FLAGGED` | a check contradicted another |
| `INSUFFICIENT` | nothing failed, but no **external anchor** was available |
| `CLEARED` | checks ran, against external evidence, and they agreed |

An **external anchor** is evidence the forger does not author. The definition took two failed
attempts to get right, and both failures are instructive:

**Attempt 1 — a raw coverage floor.** At 0.55 it routed **39% of authentic invoices** to review,
because a genuine B2C receipt legitimately carries no QR. Low coverage is not the signal.

**Attempt 2 — counting the PDF text layer as an anchor.** It is not one. The text layer anchors
only against a forger who edits *pixels*; against one who **rebuilds** the file, they author
the text layer too. Measured: a coherent rebuild was **cleared 500/500**. Internal consistency
is exactly what a forger controls — that is the whole point.

What survived is narrow and true: **the signed QR** (needs a government private key) and
**the payment record** (lives in Razorpay, not in the document).

---

## The payment anchor, and the false positive it caused first

For the ~40% of documents with no signed QR, the anchor is the **Razorpay payment record**. A
receipt inflated from ₹4,720 to ₹6,200 to support a dispute contradicts the payment it claims
to document — and the forger does not control that record. This is available exactly where the
product runs: `dispute.payment_id` on the Disputes API.

**It introduced a 7.75% false-positive rate on first implementation.** Cause: ordinary commerce.
A **part payment** legitimately leaves the invoice total above the amount captured, and the
document cannot say which case it is.

The fix was not a tolerance. It was refusing to guess: the comparison runs **only when the
payment is known to fully settle the invoice** (derivable in production from `order.amount` vs
`payment.amount`, or the dispute amount). Unknown stays unknown.

That is the third time this discipline has paid: **never accuse on ambiguity, even at the cost
of coverage.** It restored 0.00% and still took the two blind spots from 0% to 77.5%.

---

## What the numbers actually claim

Stated precisely, because the precise version is defensible and the loose version is not:

- **Not** "every forgery is detected." A coherent rebuild with the QR stripped and the page
  flattened is *genuinely indistinguishable* from an authentic B2C invoice at the document
  layer — because it is. There is no evidence in either.
- **The claim is narrower and true: none of them is cleared.** 0.0% across every tamper mode.
  A forger who removes the evidence gets a human reviewer, not an approval.
- The cost is **9.5% of authentic documents sent to review** — those carrying neither a signed
  QR nor a known full-settlement payment. That is the abstention rate, and it is the honest
  price of not guessing.

This is the conformal-abstention idea from the plan, arrived at empirically rather than
imported: bound the error you care about, and abstain on the rest.

---

## Attack B, end to end on real bytes

The attack the literature cannot solve — **AUC 0.563** for the best document-specific pixel
model, **0.509** for GPT-4o — is caught **100%**, through the real PDF byte path, by three
independent checks and no model:

- `tax_reconciles_to_total` (100%) — the arithmetic no longer closes
- `text_layer_matches_printed` (100%) — the pixels moved, the text layer did not
- `total_matches_payment_record` (77%) — the payment says otherwise

---

## What was built

```
verifier/textlayer.py          PDF text-layer extraction (Tj/TJ/'/", FlateDecode)
verifier/checks/payment.py     cross-document anchor against the payment record
verifier/models.py             Clearance enum, anchors_present(), payment fields
verifier/engine.py             pdf_bytes drives both the structure scan and the text layer
eval/pdf_writer.py             QUARANTINED — real PDF output, incremental update, rebuild,
                               flatten-to-scan
eval/pdf_coverage.py           QUARANTINED — corpus-scale matrix over real PDF bytes
tests/test_phase3.py           17 tests: payment anchor, clearance, real PDF round-trip
```

### Scope limit, stated plainly

`verifier/textlayer.py` reads uncompressed and FlateDecode content streams with the common text
operators. That is enough to exercise the real byte path end to end. **Production invoices from
Tally, Zoho and SAP bring CID fonts and custom encodings** — `pdfplumber` or `pdftotext` are the
right tools there, and swapping one in is a drop-in change behind `extract_text()`.

What is proven: the pipeline and the cross-check. **What is not proven: extraction robustness
against real-world PDF diversity.** Do not claim otherwise in the video.

---

## Next

- **EBM over the 21-feature vector**, using the `-1 / 0 / 1` encoding so inapplicability stays a
  signal. The deterministic layer already separates cleanly, so the honest framing is that the
  model *ranks and calibrates*, it does not rescue a weak base signal.
- **Conformal risk control** to set the flag threshold with a finite-sample guarantee, and to
  put a bound on the abstention rate rather than the current fixed anchor rule.
- **Held-out forgery type** as the generalisation test.
- The **MCP server** wrapping (`verify_document`, `check_gstin`, `verify_irn`, `explain_verdict`,
  `coverage_report`) and the verdict UI.

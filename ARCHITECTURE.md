# Architecture

**The Evidence Verifier** — Razorpay AI Buildathon, Track 02.

The system asks one question: **does the document's own evidence agree with itself?**

Not "do the pixels look fake". That question is losing — AIForge-Doc (Feb 2026) measured the
best document-specific forensic model at **AUC 0.563** on diffusion-inpainted financial
documents, and GPT-4o at **0.509**, a coin flip.

---

## The fact flow

One number — the invoice total — exists in six independent encodings. Each is written by a
different actor, with a different tool, at a different moment. The verifier compares them.

```mermaid
flowchart TD
    DOC[["Invoice PDF<br/>dispute evidence"]]

    DOC --> E1["1 · Rendered pixels<br/><i>what the eye reads</i>"]
    DOC --> E2["2 · PDF text layer<br/><i>a different object</i>"]
    DOC --> E3["3 · Signed QR payload<br/><i>JWS, government key</i>"]
    DOC --> E4["4 · Line-item arithmetic"]
    DOC --> E5["5 · Amount in words"]
    DOC --> E6["6 · PDF structure<br/><i>xref, Producer, ModDate</i>"]
    PAY[["Razorpay payment record<br/><i>outside the document</i>"]]

    E1 --> C{{"21 cross-checks<br/>each compares two encodings"}}
    E2 --> C
    E3 --> C
    E4 --> C
    E5 --> C
    E6 --> C
    PAY --> C

    C --> V["Verdict<br/>PASS / FAIL / NOT-APPLICABLE per check"]
    V --> S["Glass-box additive model<br/><i>ranking + calibrated score</i>"]
    S --> K["Conformal threshold<br/><i>bounded false-positive rate</i>"]
    K --> OUT{"FLAGGED · INSUFFICIENT · CLEARED"}
```

**The forger must stay consistent across all of them, using tools that never show more than one
at a time.** Inpainting repaints (1) and cannot touch (2), (3) or (5). Editing the text layer
contradicts (1). Rebuilding the file to fix everything leaves (3) stale, because re-signing
needs a key held by the government. That is the trap, and it is arithmetic, not inference.

---

## Layers, cheapest and most certain first

A cost-aware cascade: every layer below is deterministic, free, and runs before any model.

| Layer | What it reads | Example checks |
|---|---|---|
| **L0** | Signed e-invoice QR (JWS) | payload total / GSTIN / doc no / date / item count vs printed; IRN is a 64-hex SHA-256 |
| **L1** | Checksums and registries | GSTIN base-36 check digit; state code vs printed address; IFSC against `razorpay/ifsc` (MIT, RBI/NPCI data) |
| **L2** | Arithmetic and content | line sums, tax reconciliation, CGST=SGST, GST-slab plausibility, **amount-in-words vs numeral** |
| **L3** | PDF bytes and text layer | `%%EOF` / xref counting, `/Prev` chain, Producer drift, ModDate; **text layer vs rendered total** |
| **X** | Outside the document | printed total vs the **Razorpay payment record** (`dispute.payment_id`) |
| **L4** | Pixels *(deliberately last)* | TruFor as one weak feature; a VLM only on what survives |

L4 is demoted on purpose. Given AUC 0.563 on the attack that matters, the product is not built
on it.

---

## The three-way verdict

This is the design decision that closes the last hole.

```
FLAGGED       a check contradicted another
INSUFFICIENT  nothing failed, but no EXTERNAL anchor was available
CLEARED       checks ran, against external evidence, and they agreed
```

A forger who strips the signed QR and flattens the page to an image does not *defeat* the
checks — they **remove the evidence**. Every check returns NOT-APPLICABLE and the document
looks spotless. So "nothing failed" and "this can be cleared" are kept as different claims.

An **external anchor** is evidence the forger does not author: the **signed QR** (government
key) and the **payment record** (lives in Razorpay). Internal consistency is exactly what a
forger controls — two earlier definitions were measured and rejected, including counting the
PDF text layer, which cleared a coherent rebuild 500/500.

---

## Measured results

Corpus of synthetic Indian GST invoices rendered to real PDF bytes. n=400 per mode.

```
mode                              flagged  insuff  cleared
----------------------------------------------------------
AUTHENTIC (false positives)         0.0%    9.5%    90.5%
inpaint pixels only  ← Attack B   100.0%    0.0%     0.0%
PDF-editor edit (incremental)     100.0%    0.0%     0.0%
coherent edit (incremental)       100.0%    0.0%     0.0%
coherent edit, rebuilt clean       90.5%    9.5%     0.0%
coherent, rebuilt, QR removed      77.5%   22.5%     0.0%
print-and-rescan                   77.5%   22.5%     0.0%
```

**No tampered document was cleared, in any mode. 0.00% of authentic documents wrongly flagged.**

The claim is deliberately narrow. Not "every forgery is detected" — a coherent rebuild with the
QR stripped is *genuinely indistinguishable* from an authentic B2C invoice, because there is no
evidence in either. It simply does not get cleared; it gets a human.

### Generalisation — held-out tamper mode, not a random split

| held-out mode | AUC |
|---|---:|
| coherent edit, rebuilt clean | **0.9831** (worst) |
| coherent, rebuilt, QR removed | 0.9913 |
| print-and-rescan | 0.9938 |
| all others | 1.0000 |

No collapse, against the **100%→47%** drops the cross-dataset forgery literature reports. That
is a property of the feature design — the features are semantic facts, not learned pixel
textures, so there is no generator fingerprint to overfit to.

### False-positive cost, as a promise rather than an observation

| promised FPR | threshold | recall on tampered |
|---:|---:|---:|
| 0.1% | *refused — n too small* | — |
| 0.5% | 0.9333 | 89.5% |
| 2.0% | 0.9283 | 90.8% |
| 10.0% | 0.9171 | 95.7% |

Split-conformal calibration on held-out authentic documents. The bound is **distribution-free
and finite-sample**. At α=0.1% with n=200 the code *refuses* rather than returning a threshold
it cannot stand behind — and that refusal is tested.

---

## Where it plugs into Razorpay

Razorpay's Dispute Auto-Responder fetches evidence and submits it. Thirdwatch scores RTO risk.
**Neither asks whether the document is real.**

- **Outbound** — before a merchant's `shipping_proof` is submitted to a bank. A doctored
  delivery receipt escalates a lost chargeback into fraud liability.
- **Inbound** — the customer's claim documents, and merchant-onboarding KYC, where Razorpay's
  own blog puts **58% of Indian payment fraud** on faulty identity verification at onboarding.

The Disputes API accepts **PDF, PNG, JPG** — exactly this threat surface — and the official
`razorpay-mcp-server` exposes ~45 tools with **zero dispute tools**, so this ships as MCP tools
composing with `mcp.razorpay.com`.

---

## Stack

Python 3, standard library only in the shipped detector — no ML, no network, no training in the
detection path. `interpret-core` and `scikit-learn` are used **only** in the quarantined eval
harness, to cross-check the hand-rolled additive model against a real EBM (AUCs within 0.004,
top-3 features identical).

```
verifier/          shipped detector — 21 checks, no dependencies
  checks/          qr · gstin · ifsc · arithmetic · words · structure · payment
  pdfstruct.py     raw-byte PDF forensics
  textlayer.py     text-layer extraction
  score.py         glass-box additive model
  conformal.py     calibrated thresholds
eval/              QUARANTINED — generators and experiments, never shipped
tests/             96 tests
```

---

## Defence-only

This is a **detector**. The tamper generators used to build the evaluation corpus live in the
quarantined `eval/` harness and are not part of the shipped package. Every document produced is
a synthetic invoice for a fictitious supplier, carrying a QR whose signature bytes are random
and could never verify against the IRP certificate. Nothing here forges a government signature,
and nothing here could.

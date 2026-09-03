# Architecture reference

Three views: the **idea**, the **pipeline**, and the **verdict**. Mermaid renders inline on
GitHub.

---

## 1 · The idea — one fact, six independent encodings

A forger must stay consistent across representations that no single tool shows at once.

```mermaid
flowchart LR
    F(["₹7,776.30<br/>one fact"])

    F --- E1["① rendered pixels"]
    F --- E2["② PDF text layer"]
    F --- E3["③ signed QR payload"]
    F --- E4["④ line arithmetic"]
    F --- E5["⑤ amount in words"]
    F --- E6["⑥ PDF structure"]
    F --- X(["⑦ payment record<br/><i>outside the document</i>"])

    E1 -.->|"image editor<br/>diffusion inpainting"| T1[/"forger can edit"/]
    E2 -.->|"PDF text editing"| T1
    E4 -.->|"edit every line"| T1
    E5 -.->|"rewrite the words"| T1
    E6 -.->|"rebuild the file"| T1
    E3 ==>|"needs the IRP<br/>private key"| T2[/"forger CANNOT edit"/]
    X  ==>|"lives in Razorpay"| T2

    style E3 stroke-width:3px
    style X stroke-width:3px
    style T2 stroke-width:3px
```

**Forgery is a compression failure.** The two heavy-bordered encodings are the *external
anchors* — evidence the forger does not author. Everything else is internal consistency, and a
careful forger makes internal consistency hold.

---

## 2 · The pipeline — cheapest and most certain first

```mermaid
flowchart TD
    IN[["invoice PDF<br/>dispute evidence"]]

    IN --> R{{"render · decode · extract"}}
    R --> P1["pixels → OCR"]
    R --> P2["text layer → pdfplumber"]
    R --> P3["QR → OpenCV"]
    R --> P4["bytes → xref scan"]
    PAY[["Razorpay payment<br/>dispute.payment_id"]]

    P1 & P2 & P3 & P4 & PAY --> C

    C{{"21 deterministic checks<br/>no ML · no network · no training"}}

    C --> L0["<b>L0</b> signed QR<br/>payload vs printed"]
    C --> L1["<b>L1</b> GSTIN check digit<br/>IFSC · state code"]
    C --> L2["<b>L2</b> arithmetic · cess<br/>discounts · words"]
    C --> L3["<b>L3</b> xref · Producer<br/>text layer vs render"]
    C --> LX["<b>X</b> payment record"]

    L0 & L1 & L2 & L3 & LX --> V["PASS / FAIL / NOT-APPLICABLE<br/>each finding HARD or SOFT"]

    V --> M["glass-box additive model<br/><i>ranking + calibrated score</i>"]
    M --> K["conformal threshold<br/><i>bounded false-positive rate</i>"]
    K --> OUT{{"FLAGGED · INSUFFICIENT · CLEARED"}}

    L4["<s>L4 pixel forensics</s><br/><i>demoted — AUC 0.563</i>"] -.->|"one weak feature"| M

    style L0 stroke-width:3px
    style LX stroke-width:3px
    style L4 stroke-dasharray: 4 4
```

L0–L3 are deterministic and carry the detection. **L4 is demoted on purpose**: AIForge-Doc
measured the best document-specific pixel model at **AUC 0.563** on AI-inpainted financial
documents. The product is not built on the layer that is losing.

---

## 3 · The verdict — why it is three-valued

```mermaid
flowchart TD
    S{"any HARD finding?<br/><i>two encodings of one<br/>fact disagree</i>"}
    S -->|yes| FL["<b>FLAGGED</b><br/>a contradiction"]
    S -->|no| A{"is the AMOUNT<br/>externally anchored?"}
    A -->|no| IN["<b>INSUFFICIENT</b><br/>nothing failed, but nothing<br/>could corroborate it either<br/><i>→ human review</i>"]
    A -->|yes| CL["<b>CLEARED</b><br/>the amount agreed with<br/>outside evidence"]

    CL --> U["every verdict also lists<br/><b>unverified_facts</b><br/><i>date · buyer · invoice no…</i>"]

    style FL stroke-width:3px
    style IN stroke-width:3px
```

**"Clean" and "cleared" are different claims.** A forger who strips the QR and flattens the page
does not defeat the checks — he *removes the evidence*, and every check returns NOT-APPLICABLE.
The document comes back spotless because there is nothing left to check.

**Anchoring is per-fact, not per-document.** A payment record corroborates the amount and nothing
else, so a backdated invoice with a matching payment is `CLEARED` on the amount while `date`
appears in `unverified_facts`. A signed QR anchors all six.

---

## Measured

| | |
|---|---|
| Material overclaims cleared | **0 of 2,302** randomly composed attacks |
| False positives, every corpus | **0** |
| Real GSTINs | **15 accepted**, 4 placeholders rejected |
| Tests | **282** ([`TESTS.md`](TESTS.md)) |
| Defects found and fixed | **19** ([`FAILURES.md`](FAILURES.md)) — 13 invisible to the own corpus |

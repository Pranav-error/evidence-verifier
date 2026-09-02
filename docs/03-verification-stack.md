# 03 — The verification stack

Five layers, **cheapest and most certain first**, escalating only what survives. This is the
InfrX cost-aware cascade retargeted — the architecture already validated on 2,295 pages
(pdfplumber → heuristics → VLM, with most pages never reaching the LLM).

**L0–L3 are deterministic and carry most of the detection power.** They work without a single
trained parameter, which means there is always a demo.

---

## L0 — Cryptographic ground truth
`free` · `deterministic` · `India-only`

A GST e-invoice carries a signed QR in **JWS/JWT form** — three parts: signature parameters,
data, signature. The payload covers supplier GSTIN, buyer GSTIN, invoice number, invoice date,
invoice value, HSN code, and the unique IRN (64 hex chars), digitally signed by the Invoice Registration
Portal (IRP). The IRP assigns a 64-character IRN (SHA-256) and returns the enriched signed JSON.

It verifies **offline** — GSTN's own e-Invoice QR Code Verifier app validates the digital
signature with no live server call. Verifying the signature requires the public key of the
certificate used to sign.

### The zero-key version — build this one first

**The QR payload must match the printed fields.**

Inpaint the total on the invoice image and the QR still carries the original value. Caught,
with no certificate, no API, no model, no key management.

This is the single strongest defence against Attack B that exists, and it is a string
comparison. Full signature verification is an *enhancement* on top, not a prerequisite.

**Feature outputs:** `qr_present`, `qr_parses_as_jws`, `qr_payload_matches_printed_total`,
`qr_payload_matches_gstin`, `qr_payload_matches_date`, `qr_signature_valid` (when cert
available), `irn_format_valid`.

---

## L1 — Checksums and registry facts
`free` · `deterministic`

- **GSTIN** — 15 characters: state code (2) + PAN (10) + entity number (1) + `Z` + **check
  digit** (1). The checksum algorithm is published on the GSTN portal. Computable offline,
  no API call.
- **IFSC** — validate against [`razorpay/ifsc`](https://github.com/razorpay/ifsc): MIT
  licensed, scraped from RBI NEFT and RTGS lists and NPCI live-member lists, shipped as npm,
  gem, composer package and Docker image, with a public API at `ifsc.razorpay.com`.
  Using Razorpay's own open-source RBI dataset as the verification oracle, inside a Razorpay
  hackathon, costs nothing and reads well.
- **PAN format**, **HSN code validity**, **state code vs stated address consistency**.

**Feature outputs:** `gstin_checksum_valid`, `gstin_state_matches_address`, `pan_format_valid`,
`ifsc_exists_in_rbi_registry`, `hsn_valid`.

---

## L2 — Arithmetic and content consistency
`free` · `deterministic`

Per GPT4o-Receipt this is **the dominant forensic signal**, present in 97.2% of AI-generated
receipts, and invisible to human reviewers.

- Line items sum to subtotal
- Subtotal + CGST + SGST (or IGST) = total
- Tax rate applied matches the stated rate for the HSN
- **Amount in words matches the numeric total** ← the sleeper check; Indian invoices carry
  this by convention and it is a second, natural-language encoding of the same number
- Invoice date matches the stated weekday
- Invoice numbers in plausible sequence
- AWB / delivery timestamp does not precede the order timestamp
- Cross-document: dispute `amount` vs invoice total vs payment amount

**Feature outputs:** `line_items_sum_to_subtotal`, `tax_reconciles`, `words_match_numeral`,
`date_weekday_consistent`, `delivery_after_order`, `amount_matches_payment`.

---

## L3 — PDF structure forensics
`free` · `deterministic`

PDF is **append-only on edit** — each modification appends a new revision without erasing the
previous one. This leaves a revision history embedded in the file structure.

- Count `%%EOF` markers and `xref` sections — a file with three xref sections was saved three
  times
- Follow `/Prev` in the trailer to walk the incremental-update chain
- Diff `/Producer`, `/Creator`, `CreationDate`, `ModDate`, XMP metadata — a Producer change
  between revisions is a strong signal
- Font subset consistency across the page
- Object generation numbers
- Embedded thumbnail vs rendered page mismatch
- **Text layer vs OCR of the render** — the cross-modal check that closes the trap

Tools: `pdfid.py`, `qpdf`, `pikepdf`. Advanced systems run multiple independent PDF parsers
against the same file and cross-compare structural dimensions.

### State the limitation before a judge does

**Shadow attacks** are well-formed incremental updates that fully comply with the PDF standard,
unlike most attacks on PDF signatures which produce malformed updates. They are harder to
distinguish from legitimate edits.

`DocForge-Bench` lists **"missing PDF forensics"** in its own future-work gaps — you can cite a
March 2026 benchmark saying the thing you built is absent from the field.

**Feature outputs:** `xref_section_count`, `eof_marker_count`, `producer_changed_between_revs`,
`moddate_after_creationdate`, `font_subset_inconsistent`, `textlayer_vs_ocr_mismatch`.

---

## L4 — Pixel forensics and VLM — demoted on purpose
`metered` · `last resort`

State of the art, for reference:

- **General:** TruFor, CAT-Net, ManTraNet, MVSS-Net, PSCC-Net, IML-ViT, SAFIRE
- **Document-specific:** DocTamper, DTD, FFDN, CAFTB-Net, TIFDM, ASCFormer, ADCD-Net
- **Newer (2025–26):** Mesorch (mesoscopic — parallel CNNs + Transformers, multi-scale
  orchestration), FASA (frequency-aware semantic alignment; outperforms CAT-Net, TruFor and
  MaskCLIP across evaluated generators)
- Classical signals: JPEG ghost / double-compression, error level analysis, resampling traces,
  copy-move, EXIF-vs-pixel contradiction

**Run TruFor as one weak feature into the EBM, and a VLM pass only on what survives L0–L3.**
Given AUC 0.563–0.751 on AI forgery, never build the product on this layer.

Note from `Can Multi-modal (reasoning) LLMs detect document manipulation?` (arXiv:2508.11021):
top M-LLMs show superior zero-shot generalisation on out-of-distribution data, but are prone to
**hallucination and overthinking**, may flag non-tampered regions as altered, and cannot combine
low-level statistical features to localise evidence. Model size and reasoning capability
correlate weakly with detection accuracy.

**Report the fraction of documents resolved before any model call.** That number is the InfrX
result restated, and it is what makes the system economically real rather than a demo burning
API spend per dispute.

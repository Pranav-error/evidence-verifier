# 05 — The corpus

## BLOCKER: DocTamper is unusable for this project

**Verified 2026-09-02** via `gh api repos/qcf-568/DocTamper`.

- `license` field: **`null`** — no SPDX licence declared
- 213 stars, last pushed 2026-08-02

From the repository's own terms, verbatim:

> "The original data of the dataset is sourced from public channels such as the Internet, and
> its copyright shall remain with the original providers. The collated and annotated dataset
> presented in this case is **for non-commercial use only and is currently licensed to
> universities and research institutions**. To apply for the use of this dataset, please fill
> in the corresponding application form in accordance with the requirements specified on the
> dataset's official website. **The applicant must be a full-time employee of a university or
> research institute** and is required to sign the application form. For the convenience of
> review, it is recommended to affix an official seal (a seal of a secondary-level department
> is acceptable)."

**You are an enrolled B.Tech student, not a full-time employee of a university or research
institute.** Do not train on it. Do not cite it as a training set. Referencing its *published
benchmark numbers* is fine — that is citation, not use.

### Check every other dataset individually

Do not assume any of these inherit a permissive licence from the paper that used them:

| Dataset | Contents | Status |
|---|---|---|
| DocTamper | ~170k tampered doc images, EN + ZH, pixel masks | ❌ **blocked** — see above |
| T-SROIE | First dataset localising AIGC-style tampering in scanned receipts (SR-Net) | ⬜ unverified |
| SROIE | 946 English receipts (ICDAR 2019 lineage) | ⬜ unverified |
| CORD v2 | 1,000 Indonesian receipts | ⬜ unverified |
| WildReceipt | 1,696 English receipts | ⬜ unverified |
| XFUND | 419 multilingual forms, 7 languages | ⬜ unverified |
| AIForge-Doc | 4,061 diffusion-inpainted financial/form docs | ⬜ unverified |
| RealTextManipulation, Tampered-IC13, ReceiptForgery, MixTamper, FSTS-1.5k, FantasyID | DocForge-Bench constituents | ⬜ unverified |

---

## The blocker IS the idea

Every dataset above is Chinese, English, Indonesian or Singaporean.

**No Indian GST invoice forgery corpus exists.**

Building one:

1. removes the licensing blocker entirely — you own what you generate
2. becomes a citable artifact in its own right
3. is the *only* corpus on which the L0 cryptographic layer (signed QR / IRN) is even testable,
   because that layer is India-specific

The constraint and the contribution are the same object.

---

## Corpus design

### Authentic side
- Real Indian GST tax invoices and payment receipts you hold rights to
- Synthetic-but-**valid** documents generated to spec: correct GSTIN check digits, reconciling
  arithmetic, matching amount-in-words, well-formed signed-QR payloads, single-revision PDFs

### Forged side — Attack A
Whole documents generated end to end. These naturally carry the arithmetic tells (97.2% per
GPT4o-Receipt), so they establish the easy baseline.

### Forged side — Attack B
Field-level edits on authentic documents, in three independent modes:

| Mode | Leaves behind | Which layer catches it |
|---|---|---|
| PDF-editor text edit | xref chain, Producer change | L3 |
| Image / diffusion inpainting | nothing visual; text layer untouched | L0, L3 (text-vs-OCR) |
| Full PDF rebuild | clean structure, but QR payload stale | L0 |

**Hold one mode out entirely as the generalisation test set.**

### Labels
Externally checkable, not subjective judgements you invented:
- which field(s) were altered
- from what value to what value
- which of the six encodings were made consistent and which were left stale
- which specific requirement each violates

---

## Ethics boundary — write this into the README

The track states: **"Strictly defense-only: anything offense-capable is disqualified."**

Generating forgeries to train a detector is standard defensive practice, but the generator is
the offence-capable part. Therefore:

- **Every tampering generator stays in a non-shipped eval harness.** Not in the package, not in
  the installable path, not in the demo.
- **Only the detector ships.**
- The boundary gets its own README section, in the style of the `leakwatch` repo's
  *"The line this tool does not cross"* — which already states, for a comparable dual-use tool:
  never stores a raw secret, never uses a secret, never contacts anyone automatically.

That paragraph has been written once before. Write it again.

---

## Scope discipline

**Indian GST tax invoices and payment receipts only.**

Twenty-seven mortgage document types across 100–2,000-page packages taught what breadth costs.
Depth on one document class beats shallow coverage of five.

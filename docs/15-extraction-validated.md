# 15 — Reading the document: OCR, QR decode, and the trap in between

Until this phase, `Invoice.total`, `text_layer_total` and `qr_payload` were **supplied by the
caller**. The verifier compared them faithfully, but nothing read them off a page — so the
pitch line *"we read the signed QR"* was not true of the code. This closes that.

**120 tests.**

---

## The trap OCR must not fall into

The obvious move is: text extraction only works on 37.4% of real PDFs, so use OCR as a fallback
wherever the text layer is missing.

**That would silently destroy the core check.**

The text-layer check earns its keep by comparing two *independent* encodings:

```
#1  what the eye reads   ->  the rendered pixels
#2  the embedded text    ->  the PDF text layer
```

**OCR reads pixels. So OCR produces #1, not #2.**

On an inpainted invoice, OCR returns the *forged* total — and it agrees with the render by
construction. The two independent encodings collapse into one, the check passes, diffusion
inpainting walks straight through, and the test suite stays green. That is worse than having no
check at all, because it looks like coverage.

So the two are kept in separate fields and `Extraction.sources` records the route:

| field | filled by | encoding |
|---|---|---|
| `printed_total` | OCR of the render, or the caller | **#1** |
| `text_layer_total` | the embedded text layer **only** | **#2** |

`text_layer_total` is never populated by OCR. No text layer means the check reports
NOT_APPLICABLE and coverage drops — the honest answer for a scan.

There is a test for exactly this: the fixture PDF is image-only, so OCR succeeds while
`text_layer_total` must stay `None`.

## Where OCR does belong

1. **Reading encoding #1 honestly.** `Invoice.total` was previously a given. On a real document
   somebody has to read the render, and OCR is how.
2. **Scanned documents.** Print-and-rescan is one of the honest holes: no text layer, no
   machine-readable QR. OCR still recovers the arithmetic and the amount-in-words, so coverage
   degrades to partial instead of nothing.
3. **pdfplumber, separately, fixes the 37.4%** — CID fonts, custom encodings, object streams
   that a regex scanner cannot reach. That is a *text layer* fix, not an OCR one.

---

## Validated end to end against a government-signed payload

`eval/make_einvoice_pdf.py` renders a GST e-invoice PDF carrying **NIC's own sandbox signed QR**
as a real scannable QR image — 900 bytes, 101×101 modules. Then everything is read back off the
page with nothing supplied:

```
sources        : {'qr': 'opencv', 'printed': 'tesseract-ocr'}
QR decoded     : YES        length 900        byte-exact: True
printed_total  : 7776.30    (OCR of render   = encoding #1)
text_layer_tot : None       (image-only PDF  = encoding #2 absent)
supplier_gstin : 37ARZPT4384Q1MT
buyer_gstin    : 11AAACT3904F1ZZ
invoice_number : DD-20200804-9
invoice_date   : 2020-08-04
```

The 900-byte government payload survives render → raster → decode **byte-identical**.

### The authentic document

```
[PASS] qr_present
[PASS] qr_total_matches_printed      signed 7776.3 matches printed 7776.30
[PASS] qr_seller_gstin_matches       both say 37ARZPT4384Q1MT
[PASS] qr_buyer_gstin_matches        both say 11AAACT3904F1ZZ
[PASS] qr_docno_matches              both say DD-20200804-9
[PASS] qr_date_matches_printed       both say 2020-08-04
[PASS] irn_well_formed
[FAIL] gstin_valid.supplier          check digit is 'T', expected 'X'
```

Six independent cross-checks against a payload the government signed. The single failure is
**correct**: NIC's sandbox supplier GSTIN is a fabricated test value that genuinely fails its
own check digit — the buyer GSTIN in the same sample passes.

### The forgery

Inflate the printed total 7,776.30 → 9,776.30, leave the QR alone — the move a forger actually
makes, because re-signing needs the IRP private key:

```
FAIL: signed total is 7776.3, document prints 9776.30 (off by 2000.00)
      — the QR cannot be re-signed
```

**That is the demo, running against a real government signature rather than a synthetic one.**

---

## A bug the real document exposed

`invoice_number` came back as **"Supplier"**.

The pattern matched the word `INVOICE` in the heading *"TAX INVOICE"* and took the next
plausible token. Fixed by requiring an explicit `no` / `number` / `#` after the label word.

**A field parser that confidently returns a wrong value is worse than one returning `None`**,
because the wrong value flows into a comparison and produces a confident wrong verdict. Locked
in as a regression test.

---

## Dependency discipline

Everything here is **optional**. `verify(..., deep_extract=False)` — the default — runs on the
standard library alone, and there is a test asserting the verifier works without pdfplumber,
OpenCV or tesseract installed. `requirements-extract.txt` carries the extras.

Caller-supplied values always win; extraction only fills gaps. A dispute record knows the
payment amount, and extraction must not overwrite it. Also tested.

---

## What is still not validated

- **No invoice from a real Indian supplier has been through this.** The QR payload is genuine
  and government-signed; the page it sits on was composed here. A real Tally or Zoho e-invoice
  PDF would test the text-layer path and the field parsers against real-world layout diversity —
  which, on the evidence of the "Supplier" bug, is where parsers break.
- **No signature verified.** Still needs the IRP public certificate (`docs/08`). The zero-key
  payload comparison carries the detection either way.
- **OCR accuracy is unmeasured.** It read this document correctly. One document is not a rate.

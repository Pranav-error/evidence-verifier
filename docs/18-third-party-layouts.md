# 18 — Third-party layouts: the field parsers were 0/15

`eval/fixtures/third_party/` vendors the **Synthetic Shopify Invoice Test Pack** (CC BY 4.0,
Salorworks) — 15 invoices with PDF, PNG and `expected.json` ground truth. UAE / Saudi / Kuwait,
English / Arabic / bilingual, multi-page, poor-scan, multi-column, discounts, freight and duty.

**These are not real invoices, and the repo says so on its first line.** Their value is a
different property: **they were authored independently.**

A corpus this project generates cannot find an error in the mental model that produced it —
already proven here, when a discount bug hid behind a generator and a checker that shared the
same wrong assumption and agreed perfectly at 0%. An independent author cannot share that model.

It immediately exposed three defects that the self-generated corpus, six real GSTN payloads and
two real IRP responses had all missed.

---

## 1. The field parsers scored 0/15

```
correct 0/15    not found 9/15    WRONG 6/15
```

**The six wrong are the serious half.** A missing total degrades to NOT_APPLICABLE; a *wrong*
total flows into a comparison and produces a confident wrong verdict.

Three causes, all visible in one line of a real layout — `Total AED 63.00`:

| cause | detail |
|---|---|
| **Currency codes** | The pattern knew `INR`, `Rs`, `₹`. Every Gulf invoice prints `AED`, `SAR`, `KWD` — no match. |
| **"Subtotal" contains "total"** | A substring match read the subtotal as the grand total. Same class as matching `INVOICE` inside the heading `TAX INVOICE`. |
| **Column headers** | A table header ending `... Unit Price Total` put the label immediately before the first row, so the match ran into line-item data. |

### The fix: line-anchored parsing

Free-text regex over a whole document is the wrong tool. On every real invoice layout the grand
total is a **labelled line with its value at the end**, so match line starts, take the last
number on the line, and prefer explicit labels (`grand total`, `amount payable`) over bare
`total`.

```
correct 13/15    not found 2/15    WRONG 0/15
```

**Zero wrong is the number that matters.** The two misses are the Arabic and bilingual RTL
layouts, which return `None` — declining, not guessing.

## 2. "Discount" is format-specific

| format | meaning of the top-level discount |
|---|---|
| GSTN e-invoice | invoice-level, applied **after** tax |
| this schema, `09` and `15` | line discounts **already netted** into the subtotal — informational |
| this schema, `10` | a genuine invoice-level discount, **must be subtracted** |

Subtracting blindly reconciles one case and breaks the other by exactly twice the discount.

The distinguishing rule is **attribution**: if the line discounts account for the invoice
discount, it has already been applied. That rule is not invented — it is what the corpus's own
notes describe, *"Subtotal is net of line discounts"* versus *"invoice-level discount applied
after line totals"*.

**A checker with one hardcoded convention fires on every format it was not written against.**
Each loader now owns its format's semantics — `verifier/gstn_schema.py` and
`verifier/generic_invoice.py` — and both produce a canonical `Invoice` where the identity holds.

## 3. The GST slab check had no jurisdiction gate

A legitimate **Saudi invoice at 15% VAT** was flagged, because the slabs 0 / 0.25 / 3 / 5 / 12 /
18 / 28 are **Indian GST**. UAE VAT is 5%; rates elsewhere differ again.

The check now requires a supplier GSTIN before it will judge a rate. Absent that, the document
is not identifiably an Indian GST invoice, the slabs are not the right yardstick, and the honest
answer is NOT_APPLICABLE.

---

## Status across every corpus

| corpus | source | flagged |
|---|---|---|
| Synthetic invoices (2,000) | self-generated | **0** |
| Real GSTN e-invoice payloads (6) | GSTZen | **0** |
| Real IRP responses (2) | GitHub, `iss: NIC` | **0** arithmetic |
| Real PDFs (113) | 20+ producers | **0** hard |
| Third-party layouts (15) | Salorworks, CC BY 4.0 | **0** |
| Grand total extracted from PDF | 15 independent layouts | **13/15, 0 wrong** |

**189 tests.**

## Thirteen false-positive defects, and where they came from

| found by | count |
|---|---|
| self-generated corpus | 3 |
| real PDFs | 2 |
| real GSTN e-invoices | 3 |
| real IRP responses | 1 |
| **independently-authored corpus** | **3** |
| real government documents | 1 |

**Ten of thirteen were invisible to the corpus this project wrote.**

## Still not validated

- **No rendered invoice PDF from a real Indian supplier.** Every layer is now validated against
  something real or something independent; this specific combination is not.
- **RTL layouts are unparsed** — declined, not wrong, and stated rather than hidden.
- **No signature verified**, and **no real forgery** — every tampered document is generated here.

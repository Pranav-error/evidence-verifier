# Real GST e-invoice payloads

Downloaded 2026-09-02 from GSTZen's public e-invoice sample library:
https://my.gstzen.in/p/e-invoice-samples-list/

These are **real payloads in the official GSTN e-invoice schema** (version 1.1) — the exact
JSON a supplier's ERP submits to the Invoice Registration Portal. They carry real GSTINs of
demo entities, real HSN codes, and real commercial arithmetic including discounts, rounding,
CGST/SGST vs IGST splits, credit and debit notes, and an export invoice with an unregistered
buyer (`URP`).

They are published openly by GSTZen as reference material for developers implementing
e-invoicing, and are used here unmodified as a validation corpus.

| file | type | notable property |
|---|---|---|
| `regular-b2b-cgst-...` | INV | intra-state, CGST+SGST split |
| `regular-b2b-igst-...` | INV | inter-state, IGST only |
| `credit-note` | CRN | ₹1.00 assessable value — a genuine edge case |
| `debit-note` | DBN | line-item discount of ₹100 |
| `invoice-with-...-discount` | INV | 2 items, line-item AND invoice-level discount |
| `export-with-ship-to` | INV | buyer GSTIN is `URP` (unregistered person) |

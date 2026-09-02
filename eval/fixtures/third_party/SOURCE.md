# Third-party invoice corpus

**Synthetic Shopify Invoice Test Pack v1.0.0** — https://github.com/SalorWorks/shopify-invoice-test-pack
Licence: **CC BY 4.0**, © 2026 Salorworks. Vendored 2026-09-02.

15 fictional supplier invoices with `invoice.pdf`, `invoice.png` and `expected.json` ground
truth. UAE / Saudi / Kuwait, English / Arabic / bilingual, including multi-page, poor-scan,
multi-column, line and invoice discounts, freight and duty.

## Why this matters even though it is synthetic

These are **not real invoices** and are not claimed to be. Their value is a different property:
**they were authored independently.** A corpus this project generates cannot find an error in
the mental model that produced it — proven earlier, when a discount bug hid behind a generator
and a checker that shared the same wrong assumption and agreed perfectly at 0%.

An independent author cannot share that model. That is what makes this corpus useful, and it
immediately exposed two defects the self-generated corpus and the six real GSTN payloads had
both missed.

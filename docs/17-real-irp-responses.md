# 17 — Two more real IRP responses, and the cess gap

Found via GitHub code search: two **independent real IRP responses** in unrelated public
repositories, both carrying `iss: "NIC"` and the authentic dual-JWS structure the Invoice
Registration Portal returns — a `SignedInvoice` (the full invoice) and a `SignedQRCode` (the
compact QR payload).

| fixture | source | notable |
|---|---|---|
| `irp_response_a.json` | `IMPranshu/gst-qr-code` | compensation cess + state cess + rounding |
| `irp_response_b.json` | `sujianalytics/gst-e-invoicing-sap` | SAP integration; cess, export details, e-way bill |

These are developer test payloads, not issued invoices — the GSTINs are placeholders. What is
genuine is the **wire format and the commercial arithmetic**, and both exposed a gap that the
GSTZen corpus did not.

## The gap: compensation cess

Neither reconciled. Off by **747.50** on one, **1,711.40** on the other.

```
irp_response_a  ValDtls: AssVal 14950, IgstVal 747.5, CesVal 747.5,
                         Discount 100, OthChrg 200, RndOffAmt 5, TotInvVal 16650
irp_response_b  ValDtls: AssVal 9978.84, IgstVal 1197.46, CesVal 508.94,
                         StCesVal 1202.46, Discount 10, OthChrg 20,
                         RndOffAmt 0.3, TotInvVal 12908
```

**Compensation cess and state cess are levied on top of GST** on select goods — tobacco,
aerated drinks, coal, motor vehicles — and carried as separate `ValDtls` fields. The model had
no term for them at all.

After adding `cess` and `state_cess`, both reconcile exactly:

```
14950    + tax 747.5    + cess 747.5   + charges 300 - discount 100 = 16650
9978.84  + tax 1197.46  + cess 1711.40 + charges 30  - discount 10  = 12908
```

### The design decision inside the fix

**Cess is excluded from the GST-slab plausibility check.** Cess rates are unrelated to the GST
slabs (0 / 0.25 / 3 / 5 / 12 / 18 / 28), so folding it into the effective rate would push every
cess-bearing invoice off every slab and flag legitimate tobacco, coal and vehicle invoices.

`tax_total` is GST only; `cess_total` is separate. The reconciliation uses both; the slab check
uses only GST. Tested.

## A clean separation on real GSTINs

The remaining failures on these two payloads are **correct**. Their GSTINs are fabricated —
`29AAFCD5862R000` ends in three digits, which no real GSTIN does.

| set | result |
|---|---|
| 7 GSTINs of real registered entities (GSTZen payloads) | **7/7 pass** |
| 4 developer placeholders (these GitHub payloads) | **4/4 fail** |

Eleven real-world GSTINs, no errors in either direction. That is the base-36 check digit doing
exactly the job it exists for, measured rather than asserted.

## The trap, visible inside a single response

Each IRP response contains **two independently signed documents**. The `SignedInvoice` total and
the `SignedQRCode` `TotInvVal` must agree — and they do, in both.

That is the redundancy argument appearing in the government's own wire format: the same fact,
signed twice, checkable against itself. Tested.

## Cumulative arithmetic model

Every term below was added because a **real document** disproved a plausible assumption:

| term | learned from |
|---|---|
| line-level discount (`AssAmt = Qty × Price − Discount`) | real GSTN debit note |
| other charges (`OthChrg`, line and invoice level) | real GSTN debit note |
| invoice-level discount applies **after** tax | real GSTN discount invoice |
| **compensation cess + state cess** | **these two IRP responses** |
| cess **excluded** from the slab check | reasoning forced by the above |

## Status

| | |
|---|---|
| Real GSTN e-invoice payloads flagged | 0 / 6 |
| Real IRP response arithmetic | 2 / 2 reconcile exactly |
| Real GSTIN check digit | 11 / 11 correct, both directions |
| Real PDFs hard-flagged | 0 / 113 |
| Synthetic invoices flagged | 0 / 2000 |
| Tests | **169** |

# Real IRP responses with signed JWS payloads

Two independent IRP responses collected 2026-09-02 from public GitHub repositories, found via
GitHub code search. Both carry `iss: "NIC"` and the authentic dual-JWS structure the Invoice
Registration Portal returns: a `SignedInvoice` (the full invoice) and a `SignedQRCode` (the
compact QR payload).

| file | source repo | notable |
|---|---|---|
| `irp_response_a.json` | `IMPranshu/gst-qr-code` | compensation cess + state cess + rounding |
| `irp_response_b.json` | `sujianalytics/gst-e-invoicing-sap` | SAP integration; cess, export details, e-way bill |

These are **developer test payloads**, not issued invoices — the GSTINs are placeholders and
fail their check digits, which the verifier correctly reports. What is genuine and valuable is
the **wire format and the commercial arithmetic**: cess fields, other charges, rounding, and the
nested `data`-as-JSON-string JWS shape.

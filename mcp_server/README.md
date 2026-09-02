# MCP server

Exposes the verifier as agent tools, over stdio.

```bash
./.venv/bin/pip install mcp
./.venv/bin/python -m mcp_server.server
```

## Why it composes rather than competes

Razorpay's official [`razorpay-mcp-server`](https://github.com/razorpay/razorpay-mcp-server)
exposes ~45 tools — payments, orders, refunds, settlements, payouts, tokens.
**It has zero dispute tools.** No `fetch_dispute`, no `contest_dispute`, no evidence handling.

Their Dispute Auto-Responder fetches evidence and submits it. Nothing in that loop asks whether
the evidence is authentic. So an agent uses **both**: theirs to fetch the dispute and the
payment, these to verify the document before it goes to a bank.

## Tools

| tool | what it does |
|---|---|
| `verify_document` | Full cascade on a PDF — reads the signed QR off the rendered page, the text layer, the revision history, and cross-checks them |
| `verify_invoice_payload` | Verifies a GSTN e-invoice JSON payload (schema v1.1) |
| `check_gstin` | Offline check digit, state code, PAN — and distinguishes OCR damage from forgery |
| `verify_signed_qr` | Decodes a signed QR (JWS) and returns the fields the IRP signed |
| `inspect_pdf_structure` | Revision history and document-information metadata |

## Two design rules

**Every verdict reports what it could *not* check.** `coverage`, `could_not_check` and
`missing_encodings` ride along with every result. A tool that answers "clean" after examining
nothing is worse than one that admits it had no evidence — so `verdict` is three-valued, and
`verdict_meaning` spells out which claim is being made:

```json
{
  "verdict": "insufficient",
  "verdict_meaning": "nothing failed, but no external anchor was available
                      to clear it against — route to human review",
  "coverage": 0.46,
  "external_anchors_present": []
}
```

**Caveats travel with the data.** `inspect_pdf_structure` returns its own caveat — *"Soft signals
only — 12.5% of legitimate real PDFs trip these"* — because an agent reading revision counts
without that number will draw the wrong conclusion. There is a test asserting the caveat is
present.

`verify_signed_qr` always returns `signature_verified: false` and says why. Unimplemented
cryptography reported as done would be the worst possible bug in this tool.

## Claude Desktop

```json
{
  "mcpServers": {
    "evidence-verifier": {
      "command": "/absolute/path/to/.venv/bin/python",
      "args": ["-m", "mcp_server.server"],
      "cwd": "/absolute/path/to/evidence-verifier"
    },
    "razorpay": {
      "command": "npx",
      "args": ["mcp-remote", "https://mcp.razorpay.com/mcp",
               "--header", "Authorization:${AUTH_HEADER}"],
      "env": { "AUTH_HEADER": "Basic <base64(key:secret)>" }
    }
  }
}
```

With both loaded, an agent can fetch a dispute and its payment from Razorpay, then verify the
evidence document before contesting — which is the workflow this whole project argues for.

## Example

```
check_gstin("27AABCI5538B1UU")

{ "valid": false,
  "check_digit_expected": "4", "check_digit_actual": "U",
  "likely_transcription_damage": true,
  "reads_as": "27AABCI5538B1ZU",
  "note": "Fails its check digit, but reads as 27AABCI5538B1ZU with the
           conventional 'Z' at position 13 — consistent with OCR damage
           rather than forgery. Treat as a signal, not a verdict." }
```

Read off a real e-way bill whose OCR also produced `Dolivery`, `GHEMBUR` and `INFOVISIOH`.

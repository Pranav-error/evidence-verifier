# 14 — Validated against the government's own format

`eval/fixtures/nic_sandbox_qr.txt` is the signed QR published in **NIC's e-invoice API sandbox
documentation** for the Generate IRN endpoint. It is the authentic IRP wire format — RS256
header with `kid` and `x5t`, payload, signature — not something this project constructed.

Every other test in this repo checks the verifier against documents it generated. This one
checks it against the government's.

## What it confirmed

| | |
|---|---|
| **JWS parsing** | The IRP nests the invoice as a **JSON string** under `data`, alongside `iss: "NIC"`. The parser already handled that shape; now it is proven against the real thing rather than assumed. |
| **Field names** | `SellerGstin`, `BuyerGstin`, `DocNo`, `DocTyp`, `DocDt`, `TotInvVal`, `ItemCnt`, `MainHsnCode`, `Irn` — all nine extracted. |
| **`TotInvVal` is a JSON number** | `7776.3`, unquoted. Decimal conversion via `str()` copes; had the code assumed a string, it would have broken on the first real invoice. |
| **`DocDt` is `DD/MM/YYYY`** | `"04/08/2020"` — matches the parser. |
| **IRN is 64 hex** | `11f8ef70…c47acb`, exactly 64 characters. Settles the earlier note that recorded 32 from a search summary. Primary sources matter. |
| **The check-digit implementation is correct** | NIC's buyer GSTIN `11AAACT3904F1ZZ` passes a check digit this project computes **independently**. That is the base-36 algorithm validated against a government sample, not against itself. |

## What it exposed

NIC's **seller** GSTIN, `37ARZPT4384Q1MT`, was rejected — and the rejection was right, but for
one wrong reason.

- It carries **`M`** where position 13 is conventionally `Z`.
- It also **fails the check digit**: expects `X`, carries `T`.

So it is a fabricated sandbox value and it should be rejected. But the regex was rejecting it on
the `Z` *before* the checksum ever ran, and position 13 is documented as a **default, not a
constant**. Rejecting a GSTIN on that character means condemning a legitimate but unusual
registration on a structural assumption instead of on evidence.

**Fix:** the shape check is now loose at position 13, and the checksum does the work. Detection
is unchanged — `37ARZPT4384Q1MT` still fails, on the check digit, which is the honest reason.
One over-strict assumption is gone.

This is the same lesson as the PDF-revision finding in `docs/13`: a rule that looks free on
generated data quietly costs false positives on real data.

## What this still does not validate

- **No QR was read from an actual document image.** The fixture is the JWS *string*. Getting
  there from a real invoice PDF needs page rendering plus a QR decoder (`pyzbar` / OpenCV),
  which this build does not have. `Invoice.qr_payload` is supplied, not extracted.
- **No signature was verified.** That needs the IRP public certificate — still open in
  `docs/08`. The zero-key payload comparison carries the detection either way.
- **No real invoice PDF end to end.** The layers are each validated against something real; the
  full path from a genuine e-invoice PDF to a verdict is not.

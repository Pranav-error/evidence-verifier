# Test corpora

Every file the verifier is measured against, committed so the numbers can be reproduced.
`RESULTS.md` at the repo root is generated from these by `eval/run_all_fixtures.py`.

| directory | what | source | licence |
|---|---|---|---|
| `nic_sandbox_qr.txt` | 1 signed QR, authentic IRP wire format | [NIC e-invoice API sandbox docs](https://einv-apisandbox.nic.in/version1.03/generate-irn.html) | published by NIC |
| `einvoice_json/` | 6 e-invoice payloads, official GSTN schema v1.1 | [GSTZen sample library](https://my.gstzen.in/p/e-invoice-samples-list/) | publicly published reference material |
| `irp_responses/` | 2 real IRP responses, dual-JWS, `iss: NIC` | public GitHub repos (see `SOURCE.md`) | as published |
| `gstn_docs/` | 5 official government PDFs | GSTN, GST Council, CGST Hyderabad | government publications |
| `third_party/` | 15 invoices, PDF + PNG + ground truth | [Salorworks test pack](https://github.com/SalorWorks/shopify-invoice-test-pack) | **CC BY 4.0** |

## What is real and what is not

| corpus | real? |
|---|---|
| NIC signed QR | **Real wire format**, government-signed, fictitious supplier |
| GSTN e-invoice payloads | **Real schema, real GSTINs** of registered entities |
| IRP responses | **Real wire format**; GSTINs are developer placeholders |
| Government PDFs | **Real documents** from real producers |
| Third-party invoices | **Synthetic** — and their value is that they were authored *independently* |

No corpus here is an issued invoice from a real Indian supplier. Issued invoices carry real
trading parties' commercial details, so they are not published anywhere — that gap is stated in
`docs/18` rather than papered over.

## Deliberately not committed

**107 personal PDFs** from the author's machine backed the measurements in `docs/13` and
`docs/16`. Personal documents, so only aggregates are reported. Reproduce on your own files:

```bash
find ~/Documents ~/Downloads -maxdepth 5 -iname '*.pdf' > /tmp/pdflist.txt
python3 eval/real_pdf_validation.py --from-list /tmp/pdflist.txt   # aggregates only
```

**2,000 synthetic invoices** are generated deterministically from a seed rather than stored:
`python3 eval/clean_fp_rate.py --n 2000`.

## Held back from the public repository

Two directories of **real third-party commercial documents** — a real supplier's issued invoice
and three real scanned Indian documents — are not published here. They carry other businesses'
GSTINs, addresses, phone numbers, invoice numbers and amounts: ordinary information printed on
any invoice, but information those businesses did not publish for this purpose.

Nothing is lost. What they established is fully captured in the repository:

- the real GSTIN strings and the transcription-damage rule — `tests/test_transcription_damage.py`
- the real invoice transcribed to its values — `tests/test_real_supplier_invoice.py`
- the measurements themselves — `docs/19` and `docs/20`

Every test that would load those files is guarded with `skipif`, so the suite runs clean without
them: **238 passed, 9 skipped.**

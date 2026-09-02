# 13 — Real-data validation

Every number before this document came from a corpus this project generated. That is a real
weakness, and it hides a specific class of error: a generator that emits single-revision PDFs
with one Producer will make the structure checks look flawless whether or not they survive
documents made by the actual world.

So: **107 real PDFs, 183 MB, 20 distinct producers, none of them forgeries.** Every flag is a
false positive by construction.

It found four defects. Two were performance, one was a crash, and one invalidated a design
decision.

---

## Defect 1 — quadratic regex, 61 seconds on one file

The first run never finished. `analyze()` took minutes on multi-megabyte files.

Cause: `/Producer\s*\((.*?)\)` with `re.DOTALL`, run once per info key. Where a key appears but
its closing parenthesis is far away or absent, the engine rescans toward end-of-file from every
start position — quadratic, six times over. `extract_text()` had the same shape in its text
operators.

**A 1.5 KB synthetic PDF cannot expose this.** Real files are megabytes.

Fixed by bounding every quantifier. No legitimate Producer string or drawn text run approaches
the bounds.

| file | before | after |
|---|---:|---:|
| 10.67 MB `extract_text` | **61.3 s** | 1.98 s |
| 109 MB `analyze` | timed out | 4.17 s |

## Defect 2 — `TypeError` on 10.3% of real PDFs

11 of 107 files reported as unscannable. `bytes(raw.split())` — `bytes()` wants integers, not a
list of byte strings. It raised, the broad `except` caught it, and the file was recorded as
unparseable.

It **degraded safely**, which is exactly why no synthetic test caught it: nothing crashed and
nothing was wrongly accused, so the failure was invisible without real files.

Fixed to `b"".join(raw.split())`. **107/107 now scan.**

## Defect 3 — the design decision real data invalidated

This is the one that mattered.

Measured across 96 legitimate documents that scanned cleanly before the fix:

| structure check | fires on legitimate documents |
|---|---:|
| `pdf_single_revision` (>1 revision) | **10.4%** |
| `pdf_moddate_consistent` (modified after creation) | 6.2% |
| `pdf_producer_stable` (Producer changed) | 3.1% |
| **any of the three** | **12.5%** |
| `/Prev` chain present | 21.9% |

**A 12.5% false-positive rate**, against a synthetic-corpus measurement of 0%.

Re-saving a PDF is ordinary: a signature, a form fill, a page rotation, a compression pass. The
`pdfstruct.py` docstring had said so from the beginning — *"Revision count is therefore evidence,
not proof"* — and the code returned `FAIL` anyway. **Real data proved the docstring right and
the implementation wrong.**

### The fix: hard findings vs soft findings

`CheckResult` now carries a severity.

- **HARD** — two encodings of the same fact disagree. The signed QR says one total, the page
  says another. There is no innocent explanation. Only hard findings produce `FLAGGED`.
- **SOFT** — a circumstance more common among tampered documents that also occurs innocently.
  All three PDF-structure checks. They feed the score and never condemn a document alone.

The text-layer check stays **hard**: an extracted text layer disagreeing with the printed total
is a contradiction, not a circumstance.

### Result on real documents

| | |
|---|---:|
| real legitimate PDFs scanned | **107 / 107** |
| **hard failures — false positives** | **0 / 107 = 0.0%** |
| soft signals — informative only | 14 / 107 = 13.1% |

## Defect 4 — text extraction is weaker than claimed

| | |
|---|---:|
| used FlateDecode compression | 87.9% |
| **yielded an extractable text layer** | **37.4%** |
| yielded a parseable money total | 0.9% |

The 0.9% is expected — these are papers and reports, not invoices. **The 37.4% is not, and it
is the honest limit of `verifier/textlayer.py`.** Real PDFs use CID fonts, custom encodings and
object streams that a bounded regex scanner does not handle.

This was already written down as an unproven claim. It is now a **measured** one: `pdfplumber`
or `pdftotext` belong behind `extract_text()` before any production use. Do not claim otherwise
in the video.

---

## What it cost, and what survived

Demoting the structure checks to soft has a price, and here it is:

```
mode                              flagged  insuff  cleared      was
--------------------------------------------------------------------
AUTHENTIC (false positives)         0.0%    9.5%    90.5%      same
inpaint pixels only               100.0%    0.0%     0.0%      same
PDF-editor edit (incremental)     100.0%    0.0%     0.0%      same
coherent edit (incremental)        90.5%    9.5%     0.0%   was 100% flagged
coherent edit, rebuilt clean       90.5%    9.5%     0.0%      same
coherent, rebuilt, QR removed      77.5%   22.5%     0.0%      same
print-and-rescan                   77.5%   22.5%     0.0%      same
```

One mode moved: `coherent edit (incremental)` lost 9.5% of its hard flags, and those documents
became `INSUFFICIENT` rather than `CLEARED`.

**The load-bearing property is unchanged: no tampered document was cleared, in any mode.**

That is the trade the real data forced — a 9.5-point drop in hard-flag rate on one mode, in
exchange for removing a 12.5% false-positive rate on genuine paperwork. It is obviously the
right trade, and it was only available because the checks were pointed at documents this
project did not create.

---

## Reproduce

```bash
find ~/Documents ~/Downloads -maxdepth 5 -iname '*.pdf' > /tmp/pdflist.txt
python3 eval/real_pdf_validation.py --from-list /tmp/pdflist.txt
```

Reports aggregate statistics only — never file names or document contents.

---

## What is still not validated on real data

Stated plainly, because the gap is real:

- **No real Indian GST invoice has been through this.** The L0 signed-QR path, the GSTIN check
  digit and the arithmetic layer have been exercised only on synthetic invoices. The 107 real
  PDFs validated the **structure and extraction layers**, which is where the bugs were, but they
  are not invoices.
- **No real forgery has been tested.** Every tampered document is one this project generated.
- **The 0.9% money-total extraction rate** means the field-parsing path has essentially no
  real-world validation.

The next real-data step is obvious and cheap: put ten genuine GST e-invoices through it — any
B2B invoice from a real vendor carries a signed QR — and check that L0 clears all ten. That
tests the layer the whole thesis rests on, against documents the government signed.

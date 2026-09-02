"""Validate L3 against REAL PDFs — the test that can invalidate the design.

Every number elsewhere in this repo comes from a corpus this project generated. That
is a real weakness: a generator that emits single-revision PDFs with one Producer
will make `pdf_single_revision` and `pdf_producer_stable` look flawless whether or
not they hold up on documents made by the actual world.

So point them at real PDFs, from real software, and measure what fraction of
LEGITIMATE documents each L3 check would flag. Every flag here is a false positive,
because none of these files is a forgery.

If the revision or producer checks fire on a large share of real documents, they are
not usable and the honest response is to weaken or drop them, not to explain them
away.

Reports aggregate statistics only — never file names or document contents.

    python eval/real_pdf_validation.py ~/Documents ~/Downloads
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from verifier.pdfstruct import analyze  # noqa: E402
from verifier.textlayer import extract_text, extract_total  # noqa: E402


SKIP = {"node_modules", ".git", ".venv", "venv", "Library", "__pycache__",
        "site-packages", ".cache", "build", "dist"}


def collect(roots: list[str], limit: int = 2000, max_depth: int = 5) -> list[Path]:
    """Walk for PDFs, skipping dependency and cache trees.

    An unbounded rglob over a developer machine spends all its time in
    node_modules and never reaches the documents.
    """
    out: list[Path] = []

    def walk(d: Path, depth: int):
        if depth > max_depth or len(out) >= limit:
            return
        try:
            entries = list(d.iterdir())
        except (OSError, PermissionError):
            return
        for e in entries:
            if len(out) >= limit:
                return
            if e.is_symlink():
                continue
            if e.is_dir():
                if e.name not in SKIP and not e.name.startswith("."):
                    walk(e, depth + 1)
            elif e.suffix.lower() == ".pdf":
                out.append(e)

    for root in roots:
        walk(Path(root).expanduser(), 0)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("roots", nargs="*")
    ap.add_argument("--limit", type=int, default=2000)
    ap.add_argument("--from-list", help="file containing one PDF path per line")
    args = ap.parse_args()

    if args.from_list:
        paths = [Path(line.strip()) for line in open(args.from_list) if line.strip()]
    else:
        paths = collect(args.roots, args.limit)
    if not paths:
        print("No PDFs found.")
        return 1

    n = 0
    parse_fail = read_fail = 0
    revisions = Counter()
    producers = Counter()
    has_prev = producer_drift = moddate_after = 0
    text_ok = total_found = flate = 0
    sizes = []

    for path in paths:
        try:
            data = path.read_bytes()
        except OSError:
            read_fail += 1
            continue

        n += 1
        sizes.append(len(data))
        s = analyze(data)

        if s.parse_error:
            parse_fail += 1
            continue

        revisions[s.revisions] += 1
        if s.prev_offsets:
            has_prev += 1
        if [k for k in s.changed_info_keys() if k in ("Producer", "Creator")]:
            producer_drift += 1
        for p in s.info.get("Producer", [])[:1]:
            producers[p[:42]] += 1

        created, modified = s.info.get("CreationDate"), s.info.get("ModDate")
        if created and modified and max(modified) > min(created):
            moddate_after += 1

        if b"/FlateDecode" in data:
            flate += 1
        text = extract_text(data)
        if len(text.strip()) > 40:
            text_ok += 1
            if extract_total(data) is not None:
                total_found += 1

    ok = n - parse_fail
    print(f"\nREAL-PDF VALIDATION   {n} files, {sum(sizes) / 1e6:.1f} MB\n")
    print(f"  parsed by the byte scanner        {ok:>5} / {n}  ({ok / n:>6.1%})")
    print(f"  unreadable from disk              {read_fail:>5}")
    print(f"  used FlateDecode compression      {flate:>5} / {n}  ({flate / n:>6.1%})")
    print(f"  yielded an extractable text layer {text_ok:>5} / {n}  ({text_ok / n:>6.1%})")
    print(f"  yielded a parseable money total   {total_found:>5} / {n}  ({total_found / n:>6.1%})")

    print(f"\n  revision counts on legitimate documents")
    for rev, count in sorted(revisions.items())[:8]:
        bar = "#" * min(40, count * 40 // max(revisions.values()))
        print(f"    {rev:>3} revision(s)  {count:>4} ({count / ok:>6.1%})  {bar}")

    multi = sum(c for r, c in revisions.items() if r > 1)
    print(f"\n  L3 CHECKS AGAINST LEGITIMATE DOCUMENTS — every flag is a FALSE POSITIVE")
    print(f"    pdf_single_revision would flag   {multi:>5} / {ok}  ({multi / ok:>6.1%})")
    print(f"    /Prev chain present              {has_prev:>5} / {ok}  ({has_prev / ok:>6.1%})")
    print(f"    pdf_producer_stable would flag   {producer_drift:>5} / {ok}  ({producer_drift / ok:>6.1%})")
    print(f"    pdf_moddate_consistent would flag{moddate_after:>5} / {ok}  ({moddate_after / ok:>6.1%})")

    print(f"\n  producer diversity: {len(producers)} distinct tools")
    for prod, count in producers.most_common(6):
        print(f"    {count:>4}  {prod}")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

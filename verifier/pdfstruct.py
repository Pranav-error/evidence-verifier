"""L3 — PDF structure forensics, on raw bytes.

PDF is append-only on edit. Saving a modified file writes a new revision on the end
without erasing the old one, leaving a revision history embedded in the file:

    %PDF-1.7
    ... original objects ...
    xref / startxref / %%EOF          <- revision 1
    ... changed objects ...
    trailer << /Prev 1234 >>
    xref / startxref / %%EOF          <- revision 2

So a document that claims to be an original but carries three %%EOF markers was
saved three times, and the /Prev chain says which objects changed.

Implemented against raw bytes rather than a parsing library on purpose:

  * no dependency, so the layer works anywhere
  * a forger who breaks the file for one parser rarely breaks it for a byte scan
  * a real parser silently repairs malformed structure, which is exactly the
    evidence we want to see

KNOWN LIMITATION, and it goes in the writeup rather than being hidden: shadow
attacks are well-formed incremental updates that fully comply with the standard.
They still leave a revision chain -- which this module reports -- but so do many
legitimate workflows (a digital signature, a form fill, a page rotation). Revision
count is therefore evidence, not proof, and is weighted as one feature among the
six encodings rather than treated as a verdict on its own.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

EOF_RE = re.compile(rb"%%EOF")
STARTXREF_RE = re.compile(rb"startxref")
XREF_KW_RE = re.compile(rb"\bxref\b")
PREV_RE = re.compile(rb"/Prev\s+(\d+)")
OBJSTM_RE = re.compile(rb"/Type\s*/ObjStm")
HEADER_RE = re.compile(rb"%PDF-(\d\.\d)")

# Document information dictionary keys worth diffing across revisions.
INFO_KEYS = ("Producer", "Creator", "CreationDate", "ModDate", "Title", "Author")

# The value is length-bounded on purpose. An unbounded `(.*?)` with DOTALL is
# quadratic on real files: where a key appears but its closing parenthesis is far
# away or absent, the engine rescans towards end-of-file from every start position,
# once per key. Measured on real multi-megabyte PDFs, that alone took the scan from
# milliseconds to minutes -- a defect the 1.5 KB synthetic corpus could never expose.
# No legitimate Producer or date string approaches this bound.
_MAX_INFO_VALUE = 512
_INFO_RES = {
    k: re.compile(rb"/" + k.encode() + rb"\s*\(((?:[^()\\]|\\.){0,%d}?)\)" % _MAX_INFO_VALUE)
    for k in INFO_KEYS
}
_INFO_HEX_RES = {
    k: re.compile(rb"/" + k.encode() + rb"\s*<([0-9A-Fa-f\s]{0,%d})>" % _MAX_INFO_VALUE)
    for k in INFO_KEYS
}


@dataclass
class PDFStructure:
    """What the byte scan found. All fields are observations, not verdicts."""

    version: str | None = None
    eof_count: int = 0
    startxref_count: int = 0
    xref_count: int = 0
    prev_offsets: list[int] = field(default_factory=list)
    uses_object_streams: bool = False
    info: dict[str, list[str]] = field(default_factory=dict)
    size_bytes: int = 0
    parse_error: str | None = None

    @property
    def revisions(self) -> int:
        """Number of times the file was saved. 1 means never re-saved."""
        return max(self.eof_count, self.startxref_count, 1)

    @property
    def was_incrementally_updated(self) -> bool:
        return self.revisions > 1 or bool(self.prev_offsets)

    def changed_info_keys(self) -> list[str]:
        """Info keys carrying more than one distinct value across revisions.

        A Producer that changes between revisions means a second, different tool
        touched the file -- the classic after-the-fact edit.
        """
        return sorted(k for k, vals in self.info.items() if len(set(vals)) > 1)


def _decode(raw: bytes) -> str:
    """Decode a PDF literal string, honouring the UTF-16 byte-order mark.

    PDF literal strings may be UTF-16BE with a leading FE FF. Decoding those as
    latin-1 yields the mojibake 'þÿ M i c r o s o f t ...' -- seen on real
    Microsoft Word output in official GSTN documents. That matters here because
    Producer values are compared ACROSS REVISIONS: a mis-decoded value still
    compares equal to itself, but it is unreadable in a verdict a human is meant
    to check by hand.
    """
    if raw[:2] in (b"\xfe\xff", b"\xff\xfe"):
        try:
            return raw.decode("utf-16", errors="replace").strip()
        except (UnicodeDecodeError, LookupError):
            pass
    return raw.decode("latin-1", errors="replace").strip()


def _decode_hex(raw: bytes) -> str:
    # bytes(list_of_bytes) raises TypeError -- bytes() wants ints. This threw on
    # 11 of 107 real PDFs (10.3%), every one of which then reported as an
    # unscannable file. It degraded safely, which is why no synthetic test caught it.
    compact = b"".join(raw.split())
    try:
        text = bytes.fromhex(compact.decode("ascii"))
    except (ValueError, UnicodeDecodeError):
        return ""
    if text[:2] in (b"\xfe\xff", b"\xff\xfe"):
        return text.decode("utf-16", errors="replace").strip()
    return text.decode("latin-1", errors="replace").strip()


def analyze(data: bytes) -> PDFStructure:
    """Scan PDF bytes. Never raises — a scan failure is recorded, not thrown."""
    result = PDFStructure(size_bytes=len(data))

    try:
        if not data.lstrip()[:5].startswith(b"%PDF-"):
            result.parse_error = "not a PDF (missing %PDF- header)"
            return result

        header = HEADER_RE.search(data)
        result.version = header.group(1).decode() if header else None

        result.eof_count = len(EOF_RE.findall(data))
        result.startxref_count = len(STARTXREF_RE.findall(data))
        result.xref_count = len(XREF_KW_RE.findall(data))
        result.prev_offsets = [int(m.group(1)) for m in PREV_RE.finditer(data)]
        result.uses_object_streams = bool(OBJSTM_RE.search(data))

        for key in INFO_KEYS:
            values = [_decode(m.group(1)) for m in _INFO_RES[key].finditer(data)]
            values += [v for v in (_decode_hex(m.group(1))
                                   for m in _INFO_HEX_RES[key].finditer(data)) if v]
            if values:
                result.info[key] = values

    except Exception as exc:  # noqa: BLE001 - a scan bug must not become a verdict
        result.parse_error = f"{type(exc).__name__}: {exc}"

    return result


def analyze_file(path: str) -> PDFStructure:
    try:
        with open(path, "rb") as fh:
            return analyze(fh.read())
    except OSError as exc:
        return PDFStructure(parse_error=f"could not read: {exc}")


def summarize(s: PDFStructure) -> str:
    if s.parse_error:
        return f"unreadable: {s.parse_error}"
    bits = [f"PDF {s.version or '?'}", f"{s.revisions} revision(s)"]
    if s.prev_offsets:
        bits.append(f"/Prev chain depth {len(s.prev_offsets)}")
    changed = s.changed_info_keys()
    if changed:
        bits.append("changed across revisions: " + ", ".join(changed))
    if s.uses_object_streams:
        bits.append("object streams")
    return "; ".join(bits)

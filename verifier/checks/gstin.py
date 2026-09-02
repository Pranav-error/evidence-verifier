"""GSTIN validation — L1, cryptographic-adjacent ground truth.

A GSTIN is 15 characters:

    27 AAPFU0939F 1 Z V
    |  |          | | └── check digit
    |  |          | └──── registration type — 'Z' by default, not guaranteed
    |  |          └────── entity number for that PAN in that state
    |  └───────────────── PAN (10 chars, itself format-constrained)
    └──────────────────── state code (2 digits, 01-38 + 97/99)

The check digit is computed over the first 14 characters with an alternating
1/2 weighting in base 36. A forger inventing a plausible-looking GSTIN will
almost never satisfy it: the odds of a random 15th character being correct are
1 in 36.

This is deterministic, offline, free, and needs no model.
"""

from __future__ import annotations

import re

from ..models import CheckResult, Invoice, Outcome

CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

# 01-38 are assigned states/UTs; 97 = Other Territory, 99 = Centre Jurisdiction.
VALID_STATE_CODES = {f"{n:02d}" for n in range(1, 39)} | {"97", "99"}

STATE_NAMES = {
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab",
    "04": "Chandigarh", "05": "Uttarakhand", "06": "Haryana", "07": "Delhi",
    "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim",
    "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur", "15": "Mizoram",
    "16": "Tripura", "17": "Meghalaya", "18": "Assam", "19": "West Bengal",
    "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh",
    "24": "Gujarat", "25": "Daman and Diu", "26": "Dadra and Nagar Haveli and Daman and Diu",
    "27": "Maharashtra", "28": "Andhra Pradesh (old)", "29": "Karnataka",
    "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu",
    "34": "Puducherry", "35": "Andaman and Nicobar Islands", "36": "Telangana",
    "37": "Andhra Pradesh", "38": "Ladakh", "97": "Other Territory",
    "99": "Centre Jurisdiction",
}

# state(2) + PAN(5 alpha, 4 digit, 1 alpha) + entity(1) + registration-type(1) + check(1)
#
# Position 13 is 'Z' by default and is 'Z' on essentially every GSTIN in the wild,
# but the specification calls it a default rather than a constant. Hard-requiring
# it would reject a legitimate but unusual registration on a structural assumption
# rather than on evidence.
#
# So the shape check stays loose there and THE CHECKSUM DOES THE WORK. Verified
# against NIC's own e-invoice sandbox sample, whose seller GSTIN carries 'M' in
# that position: relaxing the character does not let it through, because it fails
# the check digit anyway (expects 'X', carries 'T'). Detection is unchanged; one
# over-strict assumption is gone.
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z][0-9A-Z][0-9A-Z]$")


def compute_check_digit(first14: str) -> str:
    """Return the expected 15th character for the given 14-character prefix.

    Weights alternate 1, 2, 1, 2, ... over positions 0..13. Each product is
    folded in base 36 (quotient + remainder) before being summed — the same
    digit-folding idea as Luhn, in base 36 rather than base 10.
    """
    if len(first14) != 14:
        raise ValueError(f"expected 14 characters, got {len(first14)}")

    total = 0
    for i, char in enumerate(first14):
        try:
            code = CHARSET.index(char)
        except ValueError as exc:
            raise ValueError(f"character {char!r} at position {i} is not in the GSTIN charset") from exc
        product = code * (2 if i % 2 else 1)
        total += product // 36 + product % 36

    return CHARSET[(36 - total % 36) % 36]


def is_valid(gstin: str) -> bool:
    """True if the GSTIN is well-formed, has a real state code, and checksums."""
    if not gstin:
        return False
    gstin = gstin.strip().upper()
    if not GSTIN_RE.match(gstin):
        return False
    if gstin[:2] not in VALID_STATE_CODES:
        return False
    try:
        return compute_check_digit(gstin[:14]) == gstin[14]
    except ValueError:
        return False


def pan_of(gstin: str) -> str | None:
    """Extract the embedded PAN, which is independently verifiable."""
    gstin = (gstin or "").strip().upper()
    return gstin[2:12] if GSTIN_RE.match(gstin) else None


def transcription_repair(gstin: str) -> str | None:
    """If the GSTIN looks like OCR damage to the conventional 'Z', return the repair.

    A checksum failure has two possible causes: a forged identifier, or a
    transcription error. Conflating them accuses honest merchants whose invoice
    was scanned, which is exactly the population this tool is aimed at.

    A general edit-distance test is useless here, and that was MEASURED rather
    than assumed: an invalid GSTIN has on average **14.4 valid single-edit
    neighbours** out of 525 candidates, because the check digit only constrains
    one character in 36. "One edit makes it valid" is therefore no evidence at all.

    The narrow case IS evidence. Position 13 is 'Z' on essentially every real
    GSTIN, so it is not a free variable. If that position holds something else AND
    substituting 'Z' produces a valid check digit, that is a 1-in-36 coincidence,
    not a 1-in-14 one.

    Found on a real e-way bill: OCR read `27AABCI5538B1ZU` as `...B1UU`, in a
    document that also produced "Dolivery", "GHEMBUR", "4OOOTI" and "INFOVISIOH".
    """
    value = (gstin or "").strip().upper()
    if len(value) != 15 or value[13] == "Z":
        return None
    repaired = value[:13] + "Z" + value[14]
    if not GSTIN_RE.match(repaired) or repaired[:2] not in VALID_STATE_CODES:
        return None
    try:
        return repaired if compute_check_digit(repaired[:14]) == repaired[14] else None
    except ValueError:
        return None


def _check_one(gstin: str | None, label: str) -> CheckResult:
    name = f"gstin_valid.{label}"
    if not gstin:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no GSTIN on document", ("printed",))

    value = gstin.strip().upper()

    if not GSTIN_RE.match(value):
        return CheckResult(name, Outcome.FAIL, f"{value} is not a well-formed GSTIN", ("printed",))
    if value[:2] not in VALID_STATE_CODES:
        return CheckResult(name, Outcome.FAIL, f"state code {value[:2]} is not assigned", ("printed",))

    expected = compute_check_digit(value[:14])
    if expected != value[14]:
        repair = transcription_repair(value)
        if repair:
            # Damage, not forgery. Reported as a SOFT finding so it informs the
            # score without condemning a scanned but legitimate document.
            return CheckResult(
                name, Outcome.FAIL,
                f"{value} fails its check digit, but reads as {repair} with the "
                f"conventional 'Z' at position 13 — consistent with transcription "
                f"damage rather than a forged identifier",
                ("printed",), "soft",
            )
        return CheckResult(
            name, Outcome.FAIL,
            f"check digit is {value[14]!r}, expected {expected!r}",
            ("printed",),
        )

    state = STATE_NAMES.get(value[:2], "?")
    return CheckResult(name, Outcome.PASS, f"{value} valid ({state})", ("printed",))


def check_supplier_gstin(invoice: Invoice) -> CheckResult:
    return _check_one(invoice.supplier_gstin, "supplier")


def check_buyer_gstin(invoice: Invoice) -> CheckResult:
    return _check_one(invoice.buyer_gstin, "buyer")


def check_state_code_matches_address(invoice: Invoice) -> CheckResult:
    """The GSTIN's first two digits must match the printed supplier state.

    A second, independent encoding of the same fact — the forger who swaps a
    GSTIN rarely remembers to swap the address with it.
    """
    name = "gstin_state_matches_address"
    gstin, stated = invoice.supplier_gstin, invoice.supplier_state_code

    if not gstin or not stated:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "GSTIN or printed state code absent", ("printed",))

    code = gstin.strip().upper()[:2]
    if code == stated.strip():
        return CheckResult(name, Outcome.PASS, f"both say {STATE_NAMES.get(code, code)}", ("printed",))

    return CheckResult(
        name, Outcome.FAIL,
        f"GSTIN says {code} ({STATE_NAMES.get(code, '?')}), address says {stated} ({STATE_NAMES.get(stated, '?')})",
        ("printed",),
    )


CHECKS = (check_supplier_gstin, check_buyer_gstin, check_state_code_matches_address)

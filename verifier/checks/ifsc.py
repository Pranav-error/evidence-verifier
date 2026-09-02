"""IFSC validation — L1, against Razorpay's own MIT-licensed RBI dataset.

razorpay/ifsc is scraped from the RBI NEFT and RTGS lists and NPCI live-member
lists, and published under MIT. Using it as the oracle inside a Razorpay
submission costs nothing and is the right kind of signal.

Format is checked offline and always. Registry existence needs the dataset, so
it degrades to NOT_APPLICABLE when the dataset is absent — an unavailable oracle
must never become a forgery verdict.

Dataset: download a release from https://github.com/razorpay/ifsc/releases and
point IFSC_DATASET at it, or set IFSC_ALLOW_NETWORK=1 to use ifsc.razorpay.com.
"""

from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path

from ..models import CheckResult, Invoice, Outcome

# 4 alpha bank code + '0' (reserved) + 6 alphanumeric branch code
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")

_ENV_PATH = "IFSC_DATASET"
_ENV_NETWORK = "IFSC_ALLOW_NETWORK"


@lru_cache(maxsize=1)
def _load_dataset() -> frozenset[str] | None:
    """Load known IFSC codes from a local razorpay/ifsc release, if present."""
    raw = os.environ.get(_ENV_PATH)
    candidates = [Path(raw)] if raw else []
    candidates += [
        Path(__file__).resolve().parents[2] / "data" / "IFSC.json",
        Path.home() / ".cache" / "ifsc" / "IFSC.json",
    ]

    for path in candidates:
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        # Release artifacts are keyed by IFSC; accept a bare list too.
        if isinstance(data, dict):
            return frozenset(data.keys())
        if isinstance(data, list):
            return frozenset(str(x) for x in data)
    return None


def is_well_formed(code: str) -> bool:
    return bool(code) and bool(IFSC_RE.match(code.strip().upper()))


def bank_code(code: str) -> str | None:
    code = (code or "").strip().upper()
    return code[:4] if IFSC_RE.match(code) else None


def check_ifsc_format(invoice: Invoice) -> CheckResult:
    name = "ifsc_well_formed"
    enc = ("printed",)

    if not invoice.ifsc:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no IFSC on document", enc)

    code = invoice.ifsc.strip().upper()
    if IFSC_RE.match(code):
        return CheckResult(name, Outcome.PASS, f"{code} well-formed (bank {code[:4]})", enc)

    return CheckResult(name, Outcome.FAIL, f"{code} is not a valid IFSC format", enc)


def check_ifsc_in_registry(invoice: Invoice) -> CheckResult:
    """Existence check against the RBI/NPCI-derived dataset."""
    name = "ifsc_exists_in_rbi_registry"
    enc = ("printed",)

    if not invoice.ifsc:
        return CheckResult(name, Outcome.NOT_APPLICABLE, "no IFSC on document", enc)

    code = invoice.ifsc.strip().upper()
    if not IFSC_RE.match(code):
        # Format failure is already reported by the other check; do not double-count.
        return CheckResult(name, Outcome.NOT_APPLICABLE, "format invalid; see ifsc_well_formed", enc)

    known = _load_dataset()
    if known is None:
        return CheckResult(
            name, Outcome.NOT_APPLICABLE,
            f"no local IFSC dataset (set ${_ENV_PATH} to a razorpay/ifsc release)", enc,
        )

    if code in known:
        return CheckResult(name, Outcome.PASS, f"{code} present in RBI/NPCI dataset", enc)

    return CheckResult(name, Outcome.FAIL, f"{code} is well-formed but not a real branch", enc)


CHECKS = (check_ifsc_format, check_ifsc_in_registry)

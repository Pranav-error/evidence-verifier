"""The Evidence Verifier — L1/L2 deterministic checks (phase 1).

No model, no network, no training. Every verdict here is a fact a human can
re-derive by hand in ten seconds.
"""

from .engine import verify
from .models import CheckResult, Invoice, LineItem, Outcome, Verdict

__all__ = ["verify", "Invoice", "LineItem", "CheckResult", "Verdict", "Outcome"]

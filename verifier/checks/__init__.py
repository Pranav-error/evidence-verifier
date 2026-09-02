"""L0-L3 checks. Each module exposes a CHECKS tuple of callables."""

from . import arithmetic, gstin, ifsc, payment, qr, structure, words

ALL_CHECKS = (
    *qr.CHECKS,          # L0 — signed QR payload, the cryptographic anchor
    *gstin.CHECKS,       # L1 — checksums and registry facts
    *ifsc.CHECKS,
    *arithmetic.CHECKS,  # L2 — arithmetic and content consistency
    *words.CHECKS,
    *structure.CHECKS,   # L3 — text layer vs render
    *payment.CHECKS,     # cross-document — the anchor for QR-less documents
)

__all__ = ["arithmetic", "gstin", "ifsc", "payment", "qr", "structure", "words", "ALL_CHECKS"]

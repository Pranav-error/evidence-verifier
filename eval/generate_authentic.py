"""Generate AUTHENTIC Indian GST invoices, with realistic mess.

This generator is NOT offence-capable: it produces only valid, self-consistent
documents. The tampering generator (phase 2) is the offence-capable one and stays
quarantined in this eval harness, never shipped.

The point of the mess is the false-positive test. Real invoices round per line,
apply discounts, add a rounding-off line, omit the amount-in-words, phrase it a
dozen ways, and skip the buyer GSTIN on B2C sales. If the verifier fires on those,
the whole thesis fails -- and it is far cheaper to learn that now than after the
forgery corpus is built.
"""

from __future__ import annotations

import base64
import hashlib
import json
import random
import string
from decimal import Decimal, ROUND_HALF_UP

from verifier.checks.gstin import compute_check_digit
from verifier.models import Invoice, LineItem

STATE_CODES = ["27", "29", "07", "33", "19", "24", "36", "09", "06", "32"]
GST_SLABS = [Decimal("5"), Decimal("12"), Decimal("18"), Decimal("28")]
PRODUCTS = [
    "Consulting services", "Annual maintenance contract", "Steel fasteners 12mm",
    "Cotton fabric (per metre)", "Software licence renewal", "Freight and handling",
    "Packaging material", "Industrial lubricant 5L", "Printer cartridge",
    "Office chair (ergonomic)", "Server colocation", "Courier charges",
]

UNITS_W = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
           "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
           "Seventeen", "Eighteen", "Nineteen"]
TENS_W = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _under_hundred(n: int) -> str:
    if n < 20:
        return UNITS_W[n]
    return (TENS_W[n // 10] + (" " + UNITS_W[n % 10] if n % 10 else "")).strip()


def _under_thousand(n: int) -> str:
    if n < 100:
        return _under_hundred(n)
    head = UNITS_W[n // 100] + " Hundred"
    return (head + (" " + _under_hundred(n % 100) if n % 100 else "")).strip()


def to_indian_words(amount: Decimal) -> str:
    """Render a rupee amount on the Indian scale (crore / lakh / thousand)."""
    n = int(amount)
    if n == 0:
        return "Zero"
    parts: list[str] = []
    for divisor, label in ((10_000_000, "Crore"), (100_000, "Lakh"), (1_000, "Thousand")):
        if n >= divisor:
            parts.append(f"{_under_thousand(n // divisor)} {label}")
            n %= divisor
    if n:
        parts.append(_under_thousand(n))
    return " ".join(parts)


def make_gstin(rng: random.Random, state: str) -> str:
    """Build a checksum-valid GSTIN for a given state."""
    pan = (
        "".join(rng.choices(string.ascii_uppercase, k=5))
        + "".join(rng.choices(string.digits, k=4))
        + rng.choice(string.ascii_uppercase)
    )
    first14 = f"{state}{pan}{rng.choice('123456789')}Z"
    return first14 + compute_check_digit(first14)


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def make_signed_qr(rng: random.Random, inv_fields: dict) -> str:
    """Build a JWS-shaped signed QR payload for an authentic invoice.

    The signature bytes are random: this generator produces AUTHENTIC documents,
    and every check in the verifier that consumes this is a zero-key payload
    comparison. Nothing here forges a government signature, and nothing here
    could -- that needs the IRP private key, which is the entire point of the
    layer.
    """
    header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    payload = _b64url(json.dumps(inv_fields).encode())
    signature = _b64url(bytes(rng.getrandbits(8) for _ in range(32)))
    return f"{header}.{payload}.{signature}"


def make_irn(rng: random.Random, gstin: str, docno: str) -> str:
    """IRN is a SHA-256 digest: 64 hex characters."""
    seed = f"{gstin}{docno}{rng.random()}".encode()
    return hashlib.sha256(seed).hexdigest()


def _money(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def generate_invoice(rng: random.Random) -> Invoice:
    day = rng.randint(1, 28)
    month = rng.randint(1, 12)
    iso = f"2026-{month:02d}-{day:02d}"
    state = rng.choice(STATE_CODES)
    rate = rng.choice(GST_SLABS)
    intra_state = rng.random() < 0.7

    items: list[LineItem] = []
    for _ in range(rng.randint(1, 6)):
        qty = Decimal(rng.randint(1, 40))
        price = _money(Decimal(rng.randint(45, 9_500)) + Decimal(rng.choice(["0", "0.50", "0.99"])))
        items.append(
            LineItem(
                description=rng.choice(PRODUCTS),
                quantity=qty,
                unit_price=price,
                amount=_money(qty * price),
                hsn=f"{rng.randint(1000, 9999)}",
                tax_rate=rate,
            )
        )

    gross = sum((li.amount for li in items), Decimal("0"))

    # Corrected against six real GSTN e-invoice payloads: ValDtls.AssVal is the
    # plain sum of line taxable values, and ValDtls.Discount is an invoice-level
    # discount applied AFTER tax on the way to TotInvVal. The generator previously
    # subtracted it from the subtotal, which is not what the schema does -- and
    # because the generator and the checker shared the same wrong assumption, the
    # error was invisible until real invoices were loaded.
    subtotal = _money(gross)
    discount = (_money(gross * Decimal(rng.choice(["0.02", "0.05", "0.10"])))
                if rng.random() < 0.2 else None)

    # ~15% carry freight/insurance/packing between the taxable value and the total
    other_charges = _money(Decimal(rng.randint(50, 800))) if rng.random() < 0.15 else None

    tax = _money(subtotal * rate / Decimal("100"))
    if intra_state:
        half = _money(tax / 2)
        cgst, sgst, igst = half, tax - half, None   # deliberately absorbs the odd paisa
    else:
        cgst, sgst, igst = None, None, tax

    pre_round = (subtotal + tax + (other_charges or Decimal("0"))
                 - (discount or Decimal("0")))
    # ~40% print a rounding-off line to reach a whole rupee
    if rng.random() < 0.4:
        total = pre_round.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        rounding = _money(total - pre_round)
    else:
        total, rounding = _money(pre_round), None

    # Amount-in-words: present ~75% of the time, phrased several ways
    words = None
    if rng.random() < 0.75:
        base = to_indian_words(total)
        words = rng.choice([
            f"Rupees {base} Only",
            f"INR {base} Only",
            f"Rupees {base} and Zero Paise Only",
            f"{base} Rupees Only",
            f"Rs. {base} /-",
        ])

    supplier_gstin = make_gstin(rng, state)
    buyer_gstin = make_gstin(rng, rng.choice(STATE_CODES)) if rng.random() < 0.65 else None
    invoice_number = f"INV/2026/{rng.randint(1, 9999):04d}"

    # ~60% of invoices are B2B above the e-invoicing threshold and carry a signed QR.
    qr_payload = None
    if rng.random() < 0.6:
        qr_payload = make_signed_qr(rng, {
            "SellerGstin": supplier_gstin,
            "BuyerGstin": buyer_gstin or "URP",
            "DocNo": invoice_number,
            "DocTyp": "INV",
            "DocDt": f"{day:02d}/{month:02d}/2026",
            "TotInvVal": str(total),
            "ItemCnt": str(len(items)),
            "MainHsnCode": items[0].hsn,
            "Irn": make_irn(rng, supplier_gstin, invoice_number),
            "IrnDt": f"2026-{month:02d}-{day:02d} 10:30:00",
        })

    # ~80% are native digital PDFs with a text layer; the rest are scans.
    text_layer_total = total if rng.random() < 0.8 else None

    # ~85% of dispute evidence is attached to a payment record. Genuine part
    # payments mean the captured amount is sometimes below the invoice total.
    payment_amount = payment_id = None
    full_settlement = None
    if rng.random() < 0.85:
        payment_id = f"pay_{rng.randint(10**13, 10**14 - 1)}"
        if rng.random() < 0.9:
            payment_amount, full_settlement = total, True
        else:
            # A genuine part payment. Production derives this from order.amount
            # vs payment.amount; here it is simply known to be partial.
            payment_amount, full_settlement = _money(total * Decimal("0.5")), False

    return Invoice(
        supplier_gstin=supplier_gstin,
        buyer_gstin=buyer_gstin,   # ~35% are B2C with no buyer GSTIN at all
        invoice_number=invoice_number,
        invoice_date=iso,
        supplier_state_code=state,
        ifsc=f"{''.join(rng.choices(string.ascii_uppercase, k=4))}0{rng.randint(100000, 999999)}"
        if rng.random() < 0.5 else None,
        line_items=items,
        subtotal=subtotal,
        cgst=cgst, sgst=sgst, igst=igst,
        discount=discount,
        other_charges=other_charges,
        rounding=rounding,
        total=total,
        amount_in_words=words,
        qr_payload=qr_payload,
        text_layer_total=text_layer_total,
        payment_amount=payment_amount,
        payment_id=payment_id,
        payment_is_full_settlement=full_settlement,
        source_path=f"authentic_{rng.randint(100000, 999999)}",
    )


def generate(n: int, seed: int = 7) -> list[Invoice]:
    rng = random.Random(seed)
    return [generate_invoice(rng) for _ in range(n)]


if __name__ == "__main__":
    for inv in generate(3):
        print(f"{inv.invoice_number}  {inv.supplier_gstin}  total={inv.total}")
        print(f"  words: {inv.amount_in_words}")

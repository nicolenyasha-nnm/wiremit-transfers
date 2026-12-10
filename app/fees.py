from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Union

FEE_RATE = Decimal("0.03")
MIN_FEE = Decimal("2.00")
MIN_AMOUNT = Decimal("10.00")
MAX_AMOUNT = Decimal("1000.00")
TWO_PLACES = Decimal("0.01")

AmountInput = Union[Decimal, int, float, str]


def normalize_amount(amount: AmountInput) -> Decimal:
    """Convert and validate a transfer amount against Wiremit's USD limits."""
    if isinstance(amount, bool):
        raise ValueError("Amount must be a valid number.")

    try:
        dec = Decimal(str(amount)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("Amount must be a valid number.") from exc

    if not dec.is_finite():
        raise ValueError("Amount must be a finite number.")

    if dec < MIN_AMOUNT or dec > MAX_AMOUNT:
        raise ValueError("Amount must be between USD 10.00 and USD 1,000.00.")

    return dec


def calculate_fee(amount: AmountInput) -> Decimal:
    """Calculate the 3% transfer fee (minimum USD 2.00), rounded to 2 decimal places."""
    normalized = normalize_amount(amount)
    fee = (normalized * FEE_RATE).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    if fee < MIN_FEE:
        return MIN_FEE
    return fee


def calculate_fee_and_total(amount: AmountInput) -> tuple[Decimal, Decimal, Decimal]:
    """Return (normalized_amount, fee, total) for a valid transfer amount."""
    normalized = normalize_amount(amount)
    fee = calculate_fee(normalized)
    total = (normalized + fee).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    return normalized, fee, total

from decimal import Decimal
import pytest

from app.fees import calculate_fee, calculate_fee_and_total


@pytest.mark.parametrize(
    ("amount", "expected_fee"),
    [
        ("10.00", Decimal("2.00")),
        ("50.00", Decimal("2.00")),
        ("66.67", Decimal("2.00")),
        ("100.00", Decimal("3.00")),
        ("1000.00", Decimal("30.00")),
    ],
)
def test_calculate_fee_brief_cases(amount: str, expected_fee: Decimal) -> None:
    assert calculate_fee(amount) == expected_fee


def test_calculate_fee_above_minimum_threshold() -> None:
    # 67.00 * 0.03 = 2.01 (exceeds the 2.00 minimum)
    assert calculate_fee(Decimal("67.00")) == Decimal("2.01")


def test_calculate_fee_and_total() -> None:
    amount, fee, total = calculate_fee_and_total(100)
    assert amount == Decimal("100.00")
    assert fee == Decimal("3.00")
    assert total == Decimal("103.00")


@pytest.mark.parametrize("bad_amount", [9.99, 0, -5, 1000.01, "abc", True])
def test_calculate_fee_rejects_invalid_amounts(bad_amount) -> None:
    with pytest.raises(ValueError):
        calculate_fee(bad_amount)

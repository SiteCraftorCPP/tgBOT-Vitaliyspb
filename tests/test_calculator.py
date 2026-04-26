from decimal import Decimal

from app.services.calculator import (
    calculate_balance,
    calculate_participant_daily_payout,
    calculate_percent_of_contribution,
    calculate_pool_daily_profit,
)


def test_pool_daily_profit() -> None:
    assert calculate_pool_daily_profit(Decimal("1000"), Decimal("2")) == Decimal("20.00")


def test_participant_daily_payout() -> None:
    assert calculate_participant_daily_payout(Decimal("250"), Decimal("1000"), Decimal("2")) == Decimal("5.00")


def test_balance_and_percent() -> None:
    assert calculate_balance(Decimal("250"), Decimal("5")) == Decimal("255.00")
    assert calculate_percent_of_contribution(Decimal("250"), Decimal("5")) == Decimal("2.00")

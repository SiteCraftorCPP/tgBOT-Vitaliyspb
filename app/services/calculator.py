from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP


TWOPLACES = Decimal("0.01")


def quantize_money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def calculate_pool_daily_profit(total_contributions: Decimal, daily_yield_percent: Decimal) -> Decimal:
    total_contributions = Decimal(total_contributions)
    daily_yield_percent = Decimal(daily_yield_percent)
    profit = total_contributions * daily_yield_percent / Decimal("100")
    return quantize_money(profit)


def calculate_participant_daily_payout(
    contribution_amount: Decimal,
    total_contributions: Decimal,
    daily_yield_percent: Decimal,
) -> Decimal:
    contribution_amount = Decimal(contribution_amount)
    total_contributions = Decimal(total_contributions)
    if total_contributions <= 0 or contribution_amount <= 0:
        return Decimal("0.00")
    pool_daily_profit = calculate_pool_daily_profit(total_contributions, daily_yield_percent)
    payout = pool_daily_profit * contribution_amount / total_contributions
    return quantize_money(payout)


def calculate_balance(contribution_amount: Decimal, payout_per_day: Decimal) -> Decimal:
    return quantize_money(Decimal(contribution_amount) + Decimal(payout_per_day))


def calculate_percent_of_contribution(contribution_amount: Decimal, payout_per_day: Decimal) -> Decimal:
    contribution_amount = Decimal(contribution_amount)
    payout_per_day = Decimal(payout_per_day)
    if contribution_amount <= 0:
        return Decimal("0.00")
    return quantize_money(payout_per_day * Decimal("100") / contribution_amount)

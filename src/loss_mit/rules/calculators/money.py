"""Decimal helpers. All money maths goes through here. No floats."""
from __future__ import annotations

import decimal
from decimal import ROUND_HALF_UP, Decimal

decimal.getcontext().prec = 50

ZERO = Decimal(0)
ONE = Decimal(1)


def to_decimal(x) -> Decimal:
    if isinstance(x, Decimal):
        return x
    if isinstance(x, bool):
        raise TypeError("bool is not a number")
    return Decimal(str(x))


def quantize_money(x: Decimal, rounding: str = "ROUND_HALF_UP", places: int = 2) -> Decimal:
    return x.quantize(Decimal(1).scaleb(-places), rounding=getattr(decimal, rounding))


def quantize_rate(x: Decimal, places: int) -> Decimal:
    return x.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def amortised_payment(principal: Decimal, annual_rate: Decimal, months: int) -> Decimal:
    """Level payment that repays `principal` over `months` at `annual_rate`. Unrounded."""
    if months <= 0:
        raise ValueError("months must be positive")
    if annual_rate == 0:
        return principal / months
    r = annual_rate / 12
    return principal * r / (ONE - (ONE + r) ** (-months))


def principal_for_payment(payment: Decimal, annual_rate: Decimal, months: int) -> Decimal:
    """Inverse of amortised_payment."""
    if annual_rate == 0:
        return payment * months
    r = annual_rate / 12
    return payment * (ONE - (ONE + r) ** (-months)) / r

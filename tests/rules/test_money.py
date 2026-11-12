from decimal import Decimal as D

from loss_mit.rules.calculators.money import amortised_payment, principal_for_payment, quantize_money, quantize_rate


def test_known_payment():
    # 100000 at 6% over 360 months: standard figure 599.55
    assert quantize_money(amortised_payment(D(100000), D("0.06"), 360)) == D("599.55")


def test_zero_rate():
    assert quantize_money(amortised_payment(D(1200), D(0), 12)) == D("100.00")


def test_round_half_up_at_half_cent():
    assert quantize_money(D("2.345")) == D("2.35")
    assert quantize_money(D("2.344999")) == D("2.34")
    assert quantize_money(D("-2.345")) == D("-2.35")


def test_inverse():
    p = amortised_payment(D(250000), D("0.0625"), 480)
    assert abs(principal_for_payment(p, D("0.0625"), 480) - D(250000)) < D("0.0001")


def test_rate_places():
    assert quantize_rate(D("0.0312500001"), 6) == D("0.031250")

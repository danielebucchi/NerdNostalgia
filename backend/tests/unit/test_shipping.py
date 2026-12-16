"""Unit: spedizione base + quota dell'assicurazione dai 50 €."""
from decimal import Decimal

import pytest

from helpers.shipping import (
    FREE_SHIPPING_FROM,
    INSURANCE_FEE,
    INSURED_FROM,
    base_shipping,
    calc_shipping,
    insurance_fee,
    missing_for_free_shipping,
    resolve_insured,
)


@pytest.mark.parametrize("subtotal,expected", [
    ("0.01", "6.21"),
    ("10.00", "6.21"),
    ("25.00", "6.21"),      # il confine appartiene allo scaglione basso
    ("25.01", "7.21"),      # 4% = 1,0004 → sotto il minimo, resta 1,00
    ("35.00", "7.61"),      # 4% = 1,40
    ("50.00", "8.21"),      # 4% = 2,00
    ("100.00", "10.21"),    # 4% = 4,00
    ("119.99", "11.01"),    # 4% = 4,80
    ("120.00", "0.00"),     # gratis
    ("900.00", "0.00"),
])
def test_base_shipping_bands(subtotal, expected):
    assert base_shipping(Decimal(subtotal)) == Decimal(expected)


def test_percentage_is_capped(monkeypatch):
    """Il tetto sulla quota % esiste perche' l'etichetta costa uguale per un
    pacco da 30 € e per uno da 240 €. Con la soglia a 120 € non morde piu'
    (il 4% supera 6,21 € da ~155 €), ma resta se la soglia risale."""
    import helpers.shipping as sh
    monkeypatch.setattr(sh, "FREE_SHIPPING_FROM", Decimal("250.00"))
    assert sh.base_shipping(Decimal("200")) == sh.base_shipping(Decimal("249.99")) == Decimal("12.42")
    assert sh.base_shipping(Decimal("150")) < sh.base_shipping(Decimal("200"))


def test_insurance_is_a_flat_fee():
    """Premio fisso, non percentuale: fino a 1.500 € di valore i corrieri
    applicano un minimo fisso."""
    assert insurance_fee(Decimal("10"), True) == INSURANCE_FEE
    assert insurance_fee(Decimal("200"), True) == INSURANCE_FEE
    assert insurance_fee(Decimal("200"), False) == Decimal("0.00")


def test_insured_from_fifty_always():
    assert resolve_insured(Decimal("49.99")) is False
    assert resolve_insured(Decimal("50.00")) is True
    assert INSURED_FROM == Decimal("50.00")


def test_insured_from_fifty_unless_the_buyer_opts_out():
    """Sotto i 50 € non si assicura (anche se il client lo chiede); dai 50 €
    si', salvo spunta tolta dal compratore."""
    assert calc_shipping(Decimal("10"), insured=True) == Decimal("6.21")
    assert calc_shipping(Decimal("10"), insured=None) == Decimal("6.21")
    assert calc_shipping(Decimal("100"), insured=None) == Decimal("16.11")
    assert calc_shipping(Decimal("100"), insured=True) == Decimal("16.11")
    assert calc_shipping(Decimal("100"), insured=False) == Decimal("10.21")


def test_from_120_shipping_is_free_but_insurance_stays_optional():
    """Fra 120 e 249,99 € l'etichetta e' nostra, il premio no: si paga se
    il compratore tiene la spunta."""
    assert calc_shipping(Decimal("150"), insured=None) == Decimal("5.90")
    assert calc_shipping(Decimal("150"), insured=False) == Decimal("0.00")
    assert resolve_insured(Decimal("249.99"), False) is False


def test_above_free_threshold_insurance_is_included_and_not_removable():
    """Un pacco da 250 € non viaggia scoperto, e il premio non si paga."""
    assert resolve_insured(Decimal("300"), False) is True
    assert insurance_fee(Decimal("300"), True) == Decimal("0.00")
    assert calc_shipping(Decimal("300"), insured=False) == Decimal("0.00")


def test_carrello_vuoto_non_esplode():
    assert calc_shipping(0) == Decimal("6.21")
    assert calc_shipping(None) == Decimal("6.21")


def test_free_shipping_threshold_is_exposed():
    assert FREE_SHIPPING_FROM == Decimal("120.00")


@pytest.mark.parametrize("subtotal,missing", [
    ("0", "120.00"),
    ("50", "70.00"),
    ("119.99", "0.01"),
    ("120", "0.00"),
])
def test_missing_for_free_shipping(subtotal, missing):
    assert missing_for_free_shipping(Decimal(subtotal)) == Decimal(missing)

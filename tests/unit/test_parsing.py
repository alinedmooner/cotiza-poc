from decimal import Decimal

import pytest

from cotiza.models import Money, ParseError, Power, PowerUnit, Regime
from cotiza.parsing import (
    parse_decimal_csv,
    parse_duration_days,
    parse_money,
    parse_number_es,
    parse_power,
    parse_warranty_months,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1200", Decimal("1200")),
        ("1.200", Decimal("1200")),
        ("1.200.000", Decimal("1200000")),
        ("1,5", Decimal("1.5")),
        ("1.200,50", Decimal("1200.50")),
        ("0,5", Decimal("0.5")),
        ("185.000", Decimal("185000")),
    ],
)
def test_parse_number_es_valid(text: str, expected: Decimal) -> None:
    assert parse_number_es(text) == expected


@pytest.mark.parametrize(
    "text",
    ["1,200.50", "1.20", "1.2000", "", "abc", "1..200", "1,2,3", "1,", ".200", "12 00"],
)
def test_parse_number_es_invalid(text: str) -> None:
    with pytest.raises(ParseError):
        parse_number_es(text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("1.10", Decimal("1.10")), ("1200", Decimal("1200")), ("0.5", Decimal("0.5"))],
)
def test_parse_decimal_csv_valid(text: str, expected: Decimal) -> None:
    assert parse_decimal_csv(text) == expected


@pytest.mark.parametrize("text", ["1,10", "1.200,50", "", "abc", "1.200.000"])
def test_parse_decimal_csv_invalid(text: str) -> None:
    with pytest.raises(ParseError):
        parse_decimal_csv(text)


def test_parse_money() -> None:
    assert parse_money("USD 185.000") == Money(Decimal("185000"), "USD")
    assert parse_money("EUR 170.000") == Money(Decimal("170000"), "EUR")
    # GBP es una moneda válida aunque luego no tenga tasa FX.
    assert parse_money("GBP 100.000") == Money(Decimal("100000"), "GBP")


@pytest.mark.parametrize("text", ["US$ 100.000", "185.000 USD", "USD", "USD abc", "USDD 1"])
def test_parse_money_invalid(text: str) -> None:
    with pytest.raises(ParseError):
        parse_money(text)


def test_parse_power() -> None:
    assert parse_power("1.200 kW COP") == Power(Decimal("1200"), PowerUnit.KW, Regime.COP)
    assert parse_power("1.500 kVA PRP") == Power(Decimal("1500"), PowerUnit.KVA, Regime.PRP)
    assert parse_power("1.250 kW") == Power(Decimal("1250"), PowerUnit.KW, None)


@pytest.mark.parametrize(
    "text", ["1.200", "1.200 MW COP", "1.200 kW XYZ", "kW COP", "1.200 kW COP extra"]
)
def test_parse_power_invalid(text: str) -> None:
    with pytest.raises(ParseError):
        parse_power(text)


def test_parse_duration_and_warranty() -> None:
    assert parse_duration_days("21 días") == 21
    assert parse_duration_days("14 dias") == 14
    assert parse_warranty_months("12 meses") == 12


@pytest.mark.parametrize("text", ["3 semanas", "1 años", "21", "días 21"])
def test_parse_duration_invalid(text: str) -> None:
    with pytest.raises(ParseError):
        parse_duration_days(text)


@pytest.mark.parametrize("text", ["1 años", "12", "6 meses y medio"])
def test_parse_warranty_invalid(text: str) -> None:
    with pytest.raises(ParseError):
        parse_warranty_months(text)

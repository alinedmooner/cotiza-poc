"""Parsers estrictos: si el formato no es seguro, se levanta ParseError."""

import re
from decimal import Decimal

from cotiza.models import Money, ParseError, Power, PowerUnit, Regime

_THOUSANDS = re.compile(r"^\d{1,3}(\.\d{3})+$")
_PLAIN_INT = re.compile(r"^\d+$")
_FRACTION = re.compile(r"^\d+$")
_CSV_DECIMAL = re.compile(r"^\d+(\.\d+)?$")
_CURRENCY = re.compile(r"^([A-Z]{3})\s+(.+)$")


def _parse_int_part(part: str, original: str) -> str:
    if _PLAIN_INT.fullmatch(part):
        return part
    if _THOUSANDS.fullmatch(part):
        return part.replace(".", "")
    raise ParseError(f"número ambiguo o mal formado: {original!r}")


def parse_number_es(text: str) -> Decimal:
    """Número es-ES: '.' solo como miles en grupos de 3; ',' decimal única."""
    cleaned = text.strip()
    if not cleaned:
        raise ParseError("número vacío")
    if cleaned.count(",") > 1:
        raise ParseError(f"número ambiguo o mal formado: {text!r}")
    if "," in cleaned:
        int_part, _, frac_part = cleaned.partition(",")
        if not _FRACTION.fullmatch(frac_part):
            raise ParseError(f"número ambiguo o mal formado: {text!r}")
        return Decimal(f"{_parse_int_part(int_part, text)}.{frac_part}")
    if "." in cleaned:
        if not _THOUSANDS.fullmatch(cleaned):
            raise ParseError(f"número ambiguo o mal formado: {text!r}")
        return Decimal(cleaned.replace(".", ""))
    if not _PLAIN_INT.fullmatch(cleaned):
        raise ParseError(f"número ambiguo o mal formado: {text!r}")
    return Decimal(cleaned)


def parse_decimal_csv(text: str) -> Decimal:
    """Decimal de CSV: punto decimal, sin separador de miles."""
    cleaned = text.strip()
    if not _CSV_DECIMAL.fullmatch(cleaned):
        raise ParseError(f"decimal CSV mal formado: {text!r}")
    return Decimal(cleaned)


def parse_money(text: str) -> Money:
    """Dinero con moneda de 3 letras antepuesta: 'USD 185.000'."""
    match = _CURRENCY.fullmatch(text.strip())
    if match is None:
        raise ParseError(f"dinero mal formado, se espera '<CCC> <importe>': {text!r}")
    currency, amount_text = match.groups()
    return Money(amount=parse_number_es(amount_text), currency=currency)


def parse_power(text: str) -> Power:
    """Potencia: '<número> <kW|kVA> [COP|PRP|ESP|LTP]'."""
    tokens = text.strip().split()
    if len(tokens) not in (2, 3):
        raise ParseError(f"potencia mal formada: {text!r}")
    value = parse_number_es(tokens[0])
    try:
        unit = PowerUnit(tokens[1])
    except ValueError as exc:
        raise ParseError(f"unidad de potencia desconocida: {text!r}") from exc
    regime: Regime | None = None
    if len(tokens) == 3:
        try:
            regime = Regime(tokens[2])
        except ValueError as exc:
            raise ParseError(f"régimen de potencia desconocido: {text!r}") from exc
    return Power(value=value, unit=unit, regime=regime)


def _parse_int_with_unit(text: str, units: frozenset[str], label: str) -> int:
    tokens = text.strip().split()
    if len(tokens) != 2 or tokens[1].casefold() not in units:
        raise ParseError(f"{label} mal formado, unidad no admitida: {text!r}")
    value = parse_number_es(tokens[0])
    if value != value.to_integral_value():
        raise ParseError(f"{label} debe ser un número entero: {text!r}")
    return int(value)


def parse_duration_days(text: str) -> int:
    """Entrega: solo días, sin conversión desde otras unidades."""
    return _parse_int_with_unit(text, frozenset({"días", "dias"}), "entrega")


def parse_warranty_months(text: str) -> int:
    """Garantía: solo meses, sin conversión desde otras unidades."""
    return _parse_int_with_unit(text, frozenset({"meses"}), "garantía")

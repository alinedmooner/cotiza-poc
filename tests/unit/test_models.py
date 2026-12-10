from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from cotiza.models import (
    EvaluationStatus,
    EvidenceRef,
    FieldStatus,
    FindingCode,
    Money,
    NormalizedField,
    Severity,
)


def test_enums_values() -> None:
    assert FieldStatus.PARSED.value == "PARSED"
    assert EvaluationStatus.UNVERIFIABLE.value == "UNVERIFIABLE"
    assert FindingCode.FX_RATE_MISSING.value == "FX_RATE_MISSING"
    assert Severity.WARNING.value == "WARNING"


def test_models_are_frozen() -> None:
    money = Money(Decimal("1"), "USD")
    with pytest.raises(FrozenInstanceError):
        money.currency = "EUR"  # type: ignore[misc]


def test_evidence_ref_truncates_raw_text_to_512() -> None:
    ref = EvidenceRef(file="offer_A.txt", line_no=1, raw_text="x" * 600)
    assert ref.raw_text is not None
    assert len(ref.raw_text) == 512


def test_normalized_field() -> None:
    field = NormalizedField(
        field="price",
        raw="USD 185.000",
        value=Money(Decimal("185000"), "USD"),
        status=FieldStatus.PARSED,
        evidence=EvidenceRef(file="offer_A.txt", line_no=3, field="price"),
    )
    assert field.status is FieldStatus.PARSED

from decimal import Decimal
from pathlib import Path

from cotiza.loader import load_dataset
from cotiza.models import (
    EvaluationStatus,
    EvidenceRef,
    FieldStatus,
    FindingCode,
    FxRate,
    Money,
    NormalizedDocument,
    NormalizedField,
    Power,
    PowerUnit,
    Regime,
    Requirement,
)
from cotiza.rules import (
    RuleContext,
    price_in_usd,
    rule_comparison,
    rule_duplicates,
    rule_fx,
    rule_missing,
    rule_power,
)

ROOT = Path(__file__).parents[2]
REQUIREMENT = Requirement("R1", "power", ">=", Decimal("1200"), PowerUnit.KW, Regime.COP)
FX = (FxRate("FX1", "EUR", "USD", Decimal("1.10"), "enunciado", "tasa ficticia"),)


def field(name: str, value: object, raw: str = "x") -> NormalizedField:
    status = FieldStatus.PARSED if value is not None else FieldStatus.MISSING
    return NormalizedField(name, raw, value, status, EvidenceRef(file="f.txt", field=name))  # type: ignore[arg-type]


def doc(
    doc_id: str,
    supplier: str = "S1",
    canonical: str | None = "texto",
    readable: bool = True,
    power: Power | None = None,
    price: Money | None = None,
    delivery: int | None = 10,
    warranty: int | None = 12,
) -> NormalizedDocument:
    fields = (
        field("power", power),
        field("price", price),
        field("delivery", delivery),
        field("warranty", warranty),
    )
    return NormalizedDocument(doc_id, supplier, f"{doc_id}.txt", fields, readable, canonical)


def ctx(*docs: NormalizedDocument) -> RuleContext:
    return RuleContext(tuple(docs), (REQUIREMENT,), FX)


def test_real_dataset_duplicates_and_missing() -> None:
    loaded = load_dataset(ROOT / "data")
    context = RuleContext(loaded.documents, loaded.requirements, loaded.fx_rates)
    duplicates = rule_duplicates(context)
    assert [(f.doc_id, f.code) for f in duplicates.findings] == [
        ("A2", FindingCode.DUPLICATE_DOCUMENT)
    ]
    assert "A" in duplicates.findings[0].message
    missing = rule_missing(context)
    found = {(f.doc_id, f.field, f.code) for f in missing.findings}
    assert ("B", "warranty", FindingCode.REQUIRED_FIELD_MISSING) in found
    assert ("C", "warranty", FindingCode.REQUIRED_FIELD_MISSING) in found
    # A2, excluido como duplicado, no genera faltantes.
    assert not any(f.doc_id == "A2" for f in missing.findings)


def test_real_dataset_power_fx_and_comparison() -> None:
    loaded = load_dataset(ROOT / "data")
    context = RuleContext(loaded.documents, loaded.requirements, loaded.fx_rates)
    power = rule_power(context)
    statuses = {e.doc_id: e.status for e in power.evaluations}
    assert statuses == {
        "A": EvaluationStatus.PASS,
        "B": EvaluationStatus.UNVERIFIABLE,
        "C": EvaluationStatus.PASS,
    }
    assert any(f.code is FindingCode.POWER_UNVERIFIABLE for f in power.findings)
    docs = {d.doc_id: d for d in loaded.documents}
    assert price_in_usd(docs["A"], loaded.fx_rates) == (Decimal("185000"), None)
    assert price_in_usd(docs["C"], loaded.fx_rates) == (Decimal("187000.00"), "FX1")
    comparison = rule_comparison(context)
    by_criterion = {c.criterion: c for c in comparison.comparisons}
    price_entries = by_criterion["price"].entries
    assert [(e.doc_id, e.rank) for e in price_entries] == [("A", 1), ("C", 2)]
    delivery_entries = by_criterion["delivery"].entries
    assert [(e.doc_id, e.rank) for e in delivery_entries] == [("A", 1), ("C", 2)]
    # Solo A informa garantía: no hay ranking y queda anotado.
    assert by_criterion["warranty"].entries == ()
    assert by_criterion["warranty"].note is not None
    # B no es elegible y no aparece en ninguna comparación.
    assert all(entry.doc_id != "B" for comp in comparison.comparisons for entry in comp.entries)


def test_power_below_threshold_fails() -> None:
    context = ctx(
        doc(
            "X",
            power=Power(Decimal("1199.99"), PowerUnit.KW, Regime.COP),
            price=Money(Decimal("1"), "USD"),
        )
    )
    result = rule_power(context)
    assert result.evaluations[0].status is EvaluationStatus.FAIL


def test_power_different_regime_or_missing_regime_unverifiable() -> None:
    for power in (
        Power(Decimal("1200"), PowerUnit.KW, Regime.PRP),
        Power(Decimal("1200"), PowerUnit.KW, None),
        Power(Decimal("1200"), PowerUnit.KVA, Regime.COP),
    ):
        context = ctx(doc("X", power=power, price=Money(Decimal("1"), "USD")))
        result = rule_power(context)
        assert result.evaluations[0].status is EvaluationStatus.UNVERIFIABLE
        assert result.findings[0].code is FindingCode.POWER_UNVERIFIABLE


def test_duplicate_only_within_same_supplier() -> None:
    context = ctx(
        doc("A", supplier="S1", canonical="mismo"),
        doc("B", supplier="S2", canonical="mismo"),
        doc("C", supplier="S1", canonical="mismo"),
        doc("D", supplier="S1", canonical="distinto"),
    )
    result = rule_duplicates(context)
    assert [f.doc_id for f in result.findings] == ["C"]


def test_unreadable_excluded_from_missing_and_power() -> None:
    broken = NormalizedDocument("BAD", "S1", "bad.txt", (), readable=False, canonical_text=None)
    context = ctx(broken)
    assert rule_missing(context).findings == ()
    assert rule_power(context).evaluations == ()


def test_fx_missing_rate_for_gbp() -> None:
    context = ctx(
        doc(
            "X",
            power=Power(Decimal("1200"), PowerUnit.KW, Regime.COP),
            price=Money(Decimal("100000"), "GBP"),
        )
    )
    result = rule_fx(context)
    assert [f.code for f in result.findings] == [FindingCode.FX_RATE_MISSING]
    assert price_in_usd(context.documents[0], context.fx_rates) == (None, None)


def test_fx_decision_cites_rate_id() -> None:
    loaded = load_dataset(ROOT / "data")
    context = RuleContext(loaded.documents, loaded.requirements, loaded.fx_rates)
    result = rule_fx(context)
    decision_c = next(d for d in result.decisions if d.subject == "C")
    assert "FX1" in decision_c.reason

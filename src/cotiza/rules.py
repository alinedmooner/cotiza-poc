"""Reglas de negocio como funciones puras `rule(ctx) -> RuleResult`."""

import hashlib
from dataclasses import dataclass
from decimal import Decimal

from cotiza.loader import REQUIRED_FIELDS
from cotiza.models import (
    Comparison,
    ComparisonEntry,
    Decision,
    Evaluation,
    EvaluationStatus,
    EvidenceRef,
    FieldStatus,
    Finding,
    FindingCode,
    FxRate,
    Money,
    NormalizedDocument,
    Power,
    Requirement,
    RuleResult,
    Severity,
)


@dataclass(frozen=True, slots=True)
class RuleContext:
    documents: tuple[NormalizedDocument, ...]
    requirements: tuple[Requirement, ...]
    fx_rates: tuple[FxRate, ...]


def duplicate_map(ctx: RuleContext) -> dict[str, str]:
    return _duplicate_of(ctx)


def _duplicate_of(ctx: RuleContext) -> dict[str, str]:
    """doc_id duplicado -> doc_id original (el menor), dentro del mismo proveedor."""
    groups: dict[tuple[str, str], list[str]] = {}
    for document in ctx.documents:
        if not document.readable or document.canonical_text is None:
            continue
        digest = hashlib.sha256(document.canonical_text.encode("utf-8")).hexdigest()
        groups.setdefault((document.supplier_id, digest), []).append(document.doc_id)
    duplicates: dict[str, str] = {}
    for doc_ids in groups.values():
        if len(doc_ids) > 1:
            ordered = sorted(doc_ids)
            for duplicate in ordered[1:]:
                duplicates[duplicate] = ordered[0]
    return duplicates


def _active_documents(ctx: RuleContext) -> tuple[NormalizedDocument, ...]:
    duplicates = _duplicate_of(ctx)
    return tuple(doc for doc in ctx.documents if doc.readable and doc.doc_id not in duplicates)


def _by_id(ctx: RuleContext) -> dict[str, NormalizedDocument]:
    return {doc.doc_id: doc for doc in ctx.documents}


def rule_duplicates(ctx: RuleContext) -> RuleResult:
    duplicates = _duplicate_of(ctx)
    docs = _by_id(ctx)
    findings = []
    decisions = []
    for duplicate_id in sorted(duplicates):
        original_id = duplicates[duplicate_id]
        evidence = EvidenceRef(file=docs[duplicate_id].filename)
        message = f"documento duplicado de {original_id}; se excluye por completo"
        findings.append(
            Finding(
                FindingCode.DUPLICATE_DOCUMENT,
                Severity.INFO,
                duplicate_id,
                None,
                message,
                evidence,
            )
        )
        decisions.append(
            Decision("duplicates", duplicate_id, "DUPLICATE_DOCUMENT", message, evidence)
        )
    return RuleResult(findings=tuple(findings), decisions=tuple(decisions))


def rule_missing(ctx: RuleContext) -> RuleResult:
    findings = []
    decisions = []
    for document in _active_documents(ctx):
        for name in REQUIRED_FIELDS:
            field = document.field(name)
            if field is None:
                continue
            if field.status is FieldStatus.MISSING:
                code, severity = FindingCode.REQUIRED_FIELD_MISSING, Severity.WARNING
                message = f"campo obligatorio ausente o vacío: {name}"
            elif field.status is FieldStatus.PARSE_ERROR:
                code, severity = FindingCode.FIELD_PARSE_ERROR, Severity.ERROR
                message = f"campo con formato no válido: {name} ({field.raw!r})"
            else:
                continue
            findings.append(Finding(code, severity, document.doc_id, name, message, field.evidence))
            decisions.append(
                Decision("required_fields", document.doc_id, code.value, message, field.evidence)
            )
    return RuleResult(findings=tuple(findings), decisions=tuple(decisions))


def _evaluate_power(document: NormalizedDocument, requirement: Requirement) -> Evaluation:
    field = document.field(requirement.field)
    if field is None or field.status is FieldStatus.MISSING:
        return Evaluation(
            document.doc_id,
            requirement.requirement_id,
            requirement.field,
            EvaluationStatus.MISSING,
            "campo de potencia ausente o vacío",
            field.evidence if field else None,
        )
    if field.status is FieldStatus.PARSE_ERROR or not isinstance(field.value, Power):
        return Evaluation(
            document.doc_id,
            requirement.requirement_id,
            requirement.field,
            EvaluationStatus.PARSE_ERROR,
            "campo de potencia con formato no válido",
            field.evidence,
        )
    power = field.value
    mismatches = []
    if power.unit != requirement.unit:
        mismatches.append(f"unidad {power.unit}≠{requirement.unit}")
    if power.regime != requirement.regime:
        actual = power.regime.value if power.regime else "sin régimen"
        expected = requirement.regime.value if requirement.regime else "sin régimen"
        mismatches.append(f"régimen {actual}≠{expected}")
    if mismatches:
        return Evaluation(
            document.doc_id,
            requirement.requirement_id,
            requirement.field,
            EvaluationStatus.UNVERIFIABLE,
            "no comparable sin asumir equivalencias: " + ", ".join(mismatches),
            field.evidence,
        )
    if requirement.operator != ">=":
        return Evaluation(
            document.doc_id,
            requirement.requirement_id,
            requirement.field,
            EvaluationStatus.UNVERIFIABLE,
            f"operador no admitido: {requirement.operator}",
            field.evidence,
        )
    passed = power.value >= requirement.value
    return Evaluation(
        document.doc_id,
        requirement.requirement_id,
        requirement.field,
        EvaluationStatus.PASS if passed else EvaluationStatus.FAIL,
        f"potencia {power.value} {power.unit} frente a >= {requirement.value} {requirement.unit}",
        field.evidence,
    )


def _all_evaluations(ctx: RuleContext) -> tuple[Evaluation, ...]:
    return tuple(
        _evaluate_power(document, requirement)
        for requirement in ctx.requirements
        for document in _active_documents(ctx)
    )


def rule_power(ctx: RuleContext) -> RuleResult:
    evaluations = _all_evaluations(ctx)
    findings = []
    decisions = []
    for evaluation in evaluations:
        decisions.append(
            Decision(
                "power_requirement",
                evaluation.doc_id,
                evaluation.status.value,
                f"{evaluation.requirement_id}: {evaluation.reason}",
                evaluation.evidence,
            )
        )
        if evaluation.status is EvaluationStatus.UNVERIFIABLE:
            findings.append(
                Finding(
                    FindingCode.POWER_UNVERIFIABLE,
                    Severity.WARNING,
                    evaluation.doc_id,
                    evaluation.field,
                    evaluation.reason,
                    evaluation.evidence,
                )
            )
    return RuleResult(findings=tuple(findings), evaluations=evaluations, decisions=tuple(decisions))


def price_in_usd(
    document: NormalizedDocument, fx_rates: tuple[FxRate, ...]
) -> tuple[Decimal | None, str | None]:
    """Precio en USD con tasa directa; (None, None) si no hay tasa o no hay precio."""
    field = document.field("price")
    if field is None or not isinstance(field.value, Money):
        return None, None
    money = field.value
    if money.currency == "USD":
        return money.amount, None
    for rate in fx_rates:
        if rate.from_ccy == money.currency and rate.to_ccy == "USD":
            return money.amount * rate.rate, rate.rate_id
    return None, None


def rule_fx(ctx: RuleContext) -> RuleResult:
    findings = []
    decisions = []
    for document in _active_documents(ctx):
        field = document.field("price")
        if field is None or not isinstance(field.value, Money):
            continue
        money = field.value
        value, rate_id = price_in_usd(document, ctx.fx_rates)
        if money.currency == "USD":
            decisions.append(
                Decision(
                    "fx",
                    document.doc_id,
                    "FX_SAME_CURRENCY",
                    "precio ya en USD, tasa 1",
                    field.evidence,
                )
            )
        elif value is None:
            message = f"sin tasa directa {money.currency}->USD; precio no convertible"
            findings.append(
                Finding(
                    FindingCode.FX_RATE_MISSING,
                    Severity.WARNING,
                    document.doc_id,
                    "price",
                    message,
                    field.evidence,
                )
            )
            decisions.append(
                Decision("fx", document.doc_id, "FX_RATE_MISSING", message, field.evidence)
            )
        else:
            rate = next(item for item in ctx.fx_rates if item.rate_id == rate_id)
            decisions.append(
                Decision(
                    "fx",
                    document.doc_id,
                    "FX_CONVERTED",
                    f"{money.currency}->USD con {rate_id} (tasa {rate.rate})",
                    field.evidence,
                )
            )
    return RuleResult(findings=tuple(findings), decisions=tuple(decisions))


def _ranked(
    values: dict[str, Decimal | int], *, lower_is_better: bool
) -> tuple[ComparisonEntry, ...]:
    ordered = sorted(values.items(), key=lambda item: item[1], reverse=not lower_is_better)
    entries = []
    previous: Decimal | int | None = None
    rank = 0
    for position, (doc_id, value) in enumerate(ordered, start=1):
        if value != previous:
            rank = position
            previous = value
        entries.append(ComparisonEntry(doc_id, value, rank))
    return tuple(entries)


def rule_comparison(ctx: RuleContext) -> RuleResult:
    evaluations = _all_evaluations(ctx)
    active = _active_documents(ctx)
    eligible = tuple(
        doc
        for doc in active
        if all(
            evaluation.status is EvaluationStatus.PASS
            for evaluation in evaluations
            if evaluation.doc_id == doc.doc_id
        )
    )
    prices = {}
    for document in eligible:
        value, _rate_id = price_in_usd(document, ctx.fx_rates)
        if value is not None:
            prices[document.doc_id] = value

    def informed(name: str) -> dict[str, Decimal | int]:
        values: dict[str, Decimal | int] = {}
        for document in eligible:
            field = document.field(name)
            if field is not None and field.status is FieldStatus.PARSED and field.value is not None:
                values[document.doc_id] = field.value  # type: ignore[assignment]
        return values

    criteria: tuple[tuple[str, dict[str, Decimal | int], bool], ...] = (
        ("price", prices, True),
        ("delivery", informed("delivery"), True),
        ("warranty", informed("warranty"), False),
    )
    comparisons = []
    decisions = []
    for criterion, values, lower_is_better in criteria:
        if len(values) < 2:
            note = (
                f"solo {len(values)} documento(s) elegible(s) con {criterion} "
                "informado; no hay ranking"
            )
            comparisons.append(Comparison(criterion, (), note))
            decisions.append(Decision("comparison", criterion, "NOT_ENOUGH_DATA", note))
        else:
            entries = _ranked(values, lower_is_better=lower_is_better)
            comparisons.append(Comparison(criterion, entries))
            detail = ", ".join(f"{entry.doc_id}#{entry.rank}={entry.value}" for entry in entries)
            decisions.append(Decision("comparison", criterion, "RANKED", detail))
    return RuleResult(comparisons=tuple(comparisons), decisions=tuple(decisions))


RULES = (rule_duplicates, rule_missing, rule_power, rule_fx, rule_comparison)

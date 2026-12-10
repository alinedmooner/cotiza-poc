"""Modelos del dominio: enums y dataclasses inmutables."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


class CotizaError(Exception):
    """Error base de la aplicación."""


class ParseError(CotizaError):
    """Un texto no cumple el formato esperado y no se adivina."""


class DataError(CotizaError):
    """Error fatal de datos o de configuración."""


class FieldStatus(StrEnum):
    PARSED = "PARSED"
    MISSING = "MISSING"
    PARSE_ERROR = "PARSE_ERROR"


class EvaluationStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNVERIFIABLE = "UNVERIFIABLE"
    MISSING = "MISSING"
    PARSE_ERROR = "PARSE_ERROR"


class FindingCode(StrEnum):
    DUPLICATE_DOCUMENT = "DUPLICATE_DOCUMENT"
    REQUIRED_FIELD_MISSING = "REQUIRED_FIELD_MISSING"
    FIELD_PARSE_ERROR = "FIELD_PARSE_ERROR"
    UNREADABLE_DOCUMENT = "UNREADABLE_DOCUMENT"
    POWER_UNVERIFIABLE = "POWER_UNVERIFIABLE"
    FX_RATE_MISSING = "FX_RATE_MISSING"


class Severity(StrEnum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class PowerUnit(StrEnum):
    KW = "kW"
    KVA = "kVA"


class Regime(StrEnum):
    COP = "COP"
    PRP = "PRP"
    ESP = "ESP"
    LTP = "LTP"


@dataclass(frozen=True, slots=True)
class EvidenceRef:
    """Fuente exacta de un dato: línea de documento o fila CSV."""

    file: str
    table: str | None = None
    row_id: str | None = None
    line_no: int | None = None
    field: str | None = None
    raw_text: str | None = None

    def __post_init__(self) -> None:
        if self.raw_text is not None and len(self.raw_text) > 512:
            object.__setattr__(self, "raw_text", self.raw_text[:512])


@dataclass(frozen=True, slots=True)
class Money:
    amount: Decimal
    currency: str


@dataclass(frozen=True, slots=True)
class Power:
    value: Decimal
    unit: PowerUnit
    regime: Regime | None = None


FieldValue = Money | Power | Decimal | int | str | None


@dataclass(frozen=True, slots=True)
class NormalizedField:
    field: str
    raw: str | None
    value: FieldValue
    status: FieldStatus
    evidence: EvidenceRef


@dataclass(frozen=True, slots=True)
class Supplier:
    supplier_id: str
    name: str


@dataclass(frozen=True, slots=True)
class Requirement:
    requirement_id: str
    field: str
    operator: str
    value: Decimal
    unit: PowerUnit
    regime: Regime | None = None


@dataclass(frozen=True, slots=True)
class FxRate:
    rate_id: str
    from_ccy: str
    to_ccy: str
    rate: Decimal
    source: str
    note: str


@dataclass(frozen=True, slots=True)
class NormalizedDocument:
    doc_id: str
    supplier_id: str
    filename: str
    fields: tuple[NormalizedField, ...]
    readable: bool = True
    canonical_text: str | None = None

    def field(self, name: str) -> NormalizedField | None:
        return next((item for item in self.fields if item.field == name), None)


@dataclass(frozen=True, slots=True)
class Finding:
    code: FindingCode
    severity: Severity
    doc_id: str | None
    field: str | None
    message: str
    evidence: EvidenceRef | None = None


@dataclass(frozen=True, slots=True)
class Evaluation:
    doc_id: str
    requirement_id: str
    field: str
    status: EvaluationStatus
    reason: str
    evidence: EvidenceRef | None = None


@dataclass(frozen=True, slots=True)
class ComparisonEntry:
    doc_id: str
    value: Decimal | int
    rank: int


@dataclass(frozen=True, slots=True)
class Comparison:
    criterion: str
    entries: tuple[ComparisonEntry, ...]
    note: str | None = None


@dataclass(frozen=True, slots=True)
class Decision:
    rule_id: str
    subject: str
    outcome: str
    reason: str
    evidence: EvidenceRef | None = None


@dataclass(frozen=True, slots=True)
class RuleResult:
    findings: tuple[Finding, ...] = ()
    evaluations: tuple[Evaluation, ...] = ()
    comparisons: tuple[Comparison, ...] = ()
    decisions: tuple[Decision, ...] = ()

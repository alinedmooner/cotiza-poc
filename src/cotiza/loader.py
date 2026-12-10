"""Lectura de tablas CSV y documentos, sin detener el resto ante un fallo."""

import csv
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from cotiza.models import (
    DataError,
    EvidenceRef,
    FieldStatus,
    Finding,
    FindingCode,
    FxRate,
    NormalizedDocument,
    NormalizedField,
    ParseError,
    PowerUnit,
    Regime,
    Requirement,
    Severity,
    Supplier,
)
from cotiza.parsing import (
    parse_decimal_csv,
    parse_duration_days,
    parse_money,
    parse_power,
    parse_warranty_months,
)

REQUIRED_FIELDS = ("power", "price", "delivery", "warranty")
LABEL_TO_FIELD = {
    "proveedor": "supplier",
    "potencia": "power",
    "precio": "price",
    "entrega": "delivery",
    "garantía": "warranty",
    "garantia": "warranty",
}
_FIELD_PARSERS = {
    "power": parse_power,
    "price": parse_money,
    "delivery": parse_duration_days,
    "warranty": parse_warranty_months,
}


@dataclass(frozen=True, slots=True)
class LoadResult:
    suppliers: tuple[Supplier, ...]
    documents: tuple[NormalizedDocument, ...]
    requirements: tuple[Requirement, ...]
    fx_rates: tuple[FxRate, ...]
    findings: tuple[Finding, ...]


def canonicalize_text(text: str) -> str:
    """Forma canónica para la firma de duplicados: sin blancos sobrantes ni mayúsculas."""
    lines = []
    for line in text.splitlines():
        collapsed = re.sub(r"\s+", " ", line).strip().casefold()
        if collapsed:
            lines.append(collapsed)
    return "\n".join(lines)


def _read_csv(path: Path, columns: tuple[str, ...]) -> list[dict[str, str]]:
    if not path.is_file():
        raise DataError(f"tabla no encontrada: {path.name}")
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None or any(c not in reader.fieldnames for c in columns):
                raise DataError(f"columnas ausentes en {path.name}: {', '.join(columns)}")
            return [{key: (value or "").strip() for key, value in row.items()} for row in reader]
    except UnicodeDecodeError as exc:
        raise DataError(f"tabla no UTF-8: {path.name}") from exc


def _parse_decimal(text: str, context: str) -> Decimal:
    try:
        return parse_decimal_csv(text)
    except ParseError as exc:
        raise DataError(f"decimal inválido en {context}: {text!r}") from exc


def _load_tables(data_dir: Path) -> tuple[tuple[Supplier, ...], list[dict[str, str]], tuple, tuple]:
    suppliers = tuple(
        Supplier(row["supplier_id"], row["name"])
        for row in _read_csv(data_dir / "suppliers.csv", ("supplier_id", "name"))
    )
    if len({item.supplier_id for item in suppliers}) != len(suppliers):
        raise DataError("supplier_id duplicado en suppliers.csv")
    doc_rows = _read_csv(data_dir / "documents.csv", ("doc_id", "supplier_id", "filename"))
    requirements = []
    for row in _read_csv(
        data_dir / "requirements.csv",
        ("requirement_id", "field", "operator", "value", "unit", "regime"),
    ):
        try:
            unit = PowerUnit(row["unit"])
            regime = Regime(row["regime"]) if row["regime"] else None
        except ValueError as exc:
            raise DataError(f"requisito inválido: {row['requirement_id']}") from exc
        requirements.append(
            Requirement(
                row["requirement_id"],
                row["field"],
                row["operator"],
                _parse_decimal(row["value"], f"requirements.csv:{row['requirement_id']}"),
                unit,
                regime,
            )
        )
    fx_rates = tuple(
        FxRate(
            row["rate_id"],
            row["from_ccy"],
            row["to_ccy"],
            _parse_decimal(row["rate"], f"fx_rates.csv:{row['rate_id']}"),
            row["source"],
            row["note"],
        )
        for row in _read_csv(
            data_dir / "fx_rates.csv", ("rate_id", "from_ccy", "to_ccy", "rate", "source", "note")
        )
    )
    return suppliers, doc_rows, tuple(requirements), fx_rates


def _confined_document_path(data_dir: Path, filename: str) -> Path:
    docs_dir = (data_dir / "documents").resolve()
    candidate = Path(filename)
    if candidate.is_absolute():
        raise DataError(f"ruta de documento no confinada: {filename!r}")
    resolved = (docs_dir / candidate).resolve()
    if not resolved.is_relative_to(docs_dir):
        raise DataError(f"ruta de documento no confinada: {filename!r}")
    return resolved


def _parse_document(doc_id: str, supplier_id: str, filename: str, text: str) -> NormalizedDocument:
    seen: dict[str, NormalizedField] = {}
    order: list[str] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        label, separator, raw_value = line.partition(":")
        if not separator:
            continue
        field = LABEL_TO_FIELD.get(label.strip().casefold())
        if field is None:
            continue
        value_text = raw_value.strip()
        evidence = EvidenceRef(file=filename, line_no=line_no, field=field, raw_text=line)
        if field in seen:
            previous = seen[field]
            if previous.raw != value_text:
                seen[field] = NormalizedField(
                    field, value_text, None, FieldStatus.PARSE_ERROR, evidence
                )
            continue
        order.append(field)
        if not value_text:
            seen[field] = NormalizedField(field, value_text, None, FieldStatus.MISSING, evidence)
            continue
        parser = _FIELD_PARSERS.get(field)
        try:
            value = parser(value_text) if parser is not None else value_text
        except ParseError:
            seen[field] = NormalizedField(
                field, value_text, None, FieldStatus.PARSE_ERROR, evidence
            )
            continue
        seen[field] = NormalizedField(field, value_text, value, FieldStatus.PARSED, evidence)
    for required in REQUIRED_FIELDS:
        if required not in seen:
            order.append(required)
            seen[required] = NormalizedField(
                required,
                None,
                None,
                FieldStatus.MISSING,
                EvidenceRef(file=filename, field=required),
            )
    return NormalizedDocument(
        doc_id=doc_id,
        supplier_id=supplier_id,
        filename=filename,
        fields=tuple(seen[name] for name in order),
        readable=True,
        canonical_text=canonicalize_text(text),
    )


def load_dataset(data_dir: Path) -> LoadResult:
    """Carga el dataset completo; un documento roto no detiene a los demás."""
    suppliers, doc_rows, requirements, fx_rates = _load_tables(data_dir)
    supplier_ids = {item.supplier_id for item in suppliers}
    documents: list[NormalizedDocument] = []
    findings: list[Finding] = []
    seen_doc_ids: set[str] = set()
    for row in doc_rows:
        doc_id, supplier_id, filename = row["doc_id"], row["supplier_id"], row["filename"]
        if doc_id in seen_doc_ids:
            raise DataError(f"doc_id duplicado en documents.csv: {doc_id}")
        seen_doc_ids.add(doc_id)
        if supplier_id not in supplier_ids:
            raise DataError(f"documents.csv:{doc_id}: supplier_id desconocido {supplier_id!r}")
        path = _confined_document_path(data_dir, filename)
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            documents.append(NormalizedDocument(doc_id, supplier_id, filename, (), readable=False))
            findings.append(
                Finding(
                    FindingCode.UNREADABLE_DOCUMENT,
                    Severity.ERROR,
                    doc_id,
                    None,
                    f"documento no legible como UTF-8: {exc.__class__.__name__}",
                    EvidenceRef(file=filename),
                )
            )
            continue
        documents.append(_parse_document(doc_id, supplier_id, filename, text))
    return LoadResult(suppliers, tuple(documents), requirements, fx_rates, tuple(findings))

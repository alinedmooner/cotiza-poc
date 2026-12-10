"""Reporte Markdown y borradores de consulta (nunca se envían)."""

from decimal import ROUND_HALF_UP, Decimal

from cotiza.models import (
    EvidenceRef,
    Finding,
    FindingCode,
    Money,
    NormalizedDocument,
    Power,
)

_CENT = Decimal("0.01")
_FIELD_LABELS = {
    "supplier": "Proveedor",
    "power": "Potencia",
    "price": "Precio",
    "delivery": "Entrega",
    "warranty": "Garantía",
}
_CRITERION_LABELS = {
    "price": "Precio (USD)",
    "delivery": "Entrega (días)",
    "warranty": "Garantía (meses)",
}


def format_number_es(value: Decimal | int) -> str:
    """Número es-ES: miles con '.' y decimales con ',', sin ceros sobrantes."""
    decimal = value if isinstance(value, Decimal) else Decimal(value)
    text = format(decimal.normalize(), "f")
    int_part, _, frac_part = text.partition(".")
    groups = []
    while len(int_part) > 3:
        groups.append(int_part[-3:])
        int_part = int_part[:-3]
    groups.append(int_part)
    grouped = ".".join(reversed(groups))
    return f"{grouped},{frac_part}" if frac_part else grouped


def _format_fixed_es(value: Decimal) -> str:
    text = format(value.quantize(_CENT, rounding=ROUND_HALF_UP), "f")
    int_part, _, frac_part = text.partition(".")
    groups = []
    while len(int_part) > 3:
        groups.append(int_part[-3:])
        int_part = int_part[:-3]
    groups.append(int_part)
    return f"{'.'.join(reversed(groups))},{frac_part}"


def format_money_es(money: Money) -> str:
    return f"{_format_fixed_es(money.amount)} {money.currency}"


def format_usd(value: Decimal) -> str:
    return f"{_format_fixed_es(value)} USD"


def _source(evidence: EvidenceRef | None) -> str:
    if evidence is None:
        return "-"
    if evidence.line_no is not None:
        return f"{evidence.file}:{evidence.line_no}"
    if evidence.table is not None:
        return f"{evidence.table}:{evidence.row_id}"
    return evidence.file


def _value_text(document: NormalizedDocument, name: str) -> str:
    field = document.field(name)
    if field is None or field.value is None:
        return "-"
    if isinstance(field.value, Money):
        return format_money_es(field.value)
    if isinstance(field.value, Power):
        regime = f" {field.value.regime.value}" if field.value.regime else ""
        return f"{format_number_es(field.value.value)} {field.value.unit.value}{regime}"
    if isinstance(field.value, int):
        return format_number_es(field.value)
    return str(field.value)


def seq_for_finding(finding: Finding, records: tuple[dict, ...]) -> int | None:
    """seq de la decisión cuyo subject y evidencia coinciden con el hallazgo."""
    for record in records:
        if record["subject"] != finding.doc_id:
            continue
        evidence = record["evidence"]
        if finding.evidence is None and evidence is None:
            return int(record["seq"])
        if evidence is None or finding.evidence is None:
            continue
        if (
            evidence["file"] == finding.evidence.file
            and evidence["line_no"] == finding.evidence.line_no
            and evidence["field"] == finding.evidence.field
        ):
            return int(record["seq"])
    return None


def build_report(result) -> str:  # noqa: ANN001 - PipelineResult, evita import circular
    lines: list[str] = []
    active_ids = {doc.doc_id for doc in result.active_documents}
    lines.append(f"# Reporte de cotizaciones — {result.run_id}")
    lines.append("")
    lines.append("## Resumen")
    lines.append("")
    lines.append(f"- Documentos cargados: {len(result.documents)}")
    lines.append(f"- Documentos activos: {len(result.active_documents)}")
    lines.append(f"- Duplicados excluidos: {len(result.duplicates)}")
    lines.append(f"- Hallazgos: {len(result.findings)}")
    lines.append("")
    lines.append("## Datos extraídos")
    lines.append("")
    lines.append("| Doc | Campo | Valor | Estado | Fuente |")
    lines.append("|---|---|---|---|---|")
    for document in result.active_documents:
        for field in document.fields:
            lines.append(
                f"| {document.doc_id} | {_FIELD_LABELS.get(field.field, field.field)} "
                f"| {_value_text(document, field.field)} | {field.status.value} "
                f"| {_source(field.evidence)} |"
            )
    lines.append("")
    lines.append("## Duplicados")
    lines.append("")
    if result.duplicates:
        for duplicate, original in sorted(result.duplicates.items()):
            lines.append(f"- {duplicate}: duplicado de {original}; excluido por completo.")
    else:
        lines.append("- Sin duplicados.")
    lines.append("")
    lines.append("## Faltantes y errores")
    lines.append("")
    listed = [f for f in result.findings if f.code is not FindingCode.DUPLICATE_DOCUMENT]
    if listed:
        for finding in listed:
            seq = seq_for_finding(finding, result.records)
            seq_text = f"seq {seq}" if seq is not None else "sin decisión"
            field_text = finding.field or "-"
            lines.append(
                f"- [{seq_text}] {finding.doc_id} · {field_text} · {finding.code.value} "
                f"({finding.severity.value}): {finding.message} "
                f"Fuente: {_source(finding.evidence)}"
            )
    else:
        lines.append("- Sin faltantes ni errores.")
    lines.append("")
    lines.append("## Evaluación")
    lines.append("")
    lines.append("| Doc | Requisito | Estado | Motivo |")
    lines.append("|---|---|---|---|")
    for evaluation in result.evaluations:
        lines.append(
            f"| {evaluation.doc_id} | {evaluation.requirement_id} | {evaluation.status.value} "
            f"| {evaluation.reason} |"
        )
    lines.append("")
    lines.append("## Comparación")
    lines.append("")
    for comparison in result.comparisons:
        lines.append(f"### {_CRITERION_LABELS.get(comparison.criterion, comparison.criterion)}")
        lines.append("")
        if comparison.entries:
            lines.append("| Posición | Doc | Valor |")
            lines.append("|---|---|---|")
            for entry in comparison.entries:
                if comparison.criterion == "price":
                    value = format_usd(Decimal(entry.value))
                else:
                    value = format_number_es(Decimal(entry.value))
                lines.append(f"| {entry.rank} | {entry.doc_id} | {value} |")
        if comparison.note:
            lines.append(f"- {comparison.note}")
        lines.append("")
    lines.append("## Qué no se puede concluir")
    lines.append("")
    blockers = _blockers(result)
    price_ranked = {
        entry.doc_id
        for comp in result.comparisons
        if comp.criterion == "price"
        for entry in comp.entries
    }
    if blockers:
        for doc_id in sorted(blockers):
            price = result.prices_usd.get(doc_id)
            price_text = ""
            if price is not None and doc_id not in price_ranked:
                price_text = f" Precio listado sin posición: {format_usd(price)}."
            lines.append(f"- **{doc_id}**: {'; '.join(blockers[doc_id])}.{price_text}")
    else:
        lines.append("- Nada: todos los documentos activos son comparables en todo.")
    lines.append("")
    lines.append("## Borradores generados")
    lines.append("")
    if result.draft_doc_ids:
        for doc_id in result.draft_doc_ids:
            lines.append(f"- `drafts/consulta_{doc_id}.md` (documento {doc_id})")
    else:
        lines.append("- Ninguno.")
    lines.append("")
    lines.append(f"Documentos activos considerados: {', '.join(sorted(active_ids))}.")
    lines.append("")
    return "\n".join(lines)


def _blockers(result) -> dict[str, list[str]]:  # noqa: ANN001
    blockers: dict[str, list[str]] = {}
    compared = {entry.doc_id for comp in result.comparisons for entry in comp.entries}
    price_docs = {
        entry.doc_id
        for comp in result.comparisons
        if comp.criterion == "price"
        for entry in comp.entries
    }
    for document in result.active_documents:
        reasons: list[str] = []
        for evaluation in result.evaluations:
            if evaluation.doc_id == document.doc_id and evaluation.status.value != "PASS":
                reasons.append(
                    f"{evaluation.requirement_id} en {evaluation.status.value}: {evaluation.reason}"
                )
        for finding in result.findings:
            if (
                finding.doc_id == document.doc_id
                and finding.code is not FindingCode.DUPLICATE_DOCUMENT
                # La potencia no verificable ya la explica su evaluación.
                and not any(finding.message in reason for reason in reasons)
            ):
                reasons.append(finding.message)
        if document.doc_id in compared and document.doc_id not in price_docs:
            reasons.append("sin precio comparable en USD")
        if reasons:
            blockers[document.doc_id] = list(dict.fromkeys(reasons))
    return blockers


def _question(finding: Finding, power_requirement: str) -> str:
    if finding.code is FindingCode.POWER_UNVERIFIABLE:
        return f"¿Puede confirmar la potencia en {power_requirement}?"
    if finding.code is FindingCode.UNREADABLE_DOCUMENT:
        return "¿Puede reenviar el documento en formato de texto UTF-8?"
    if finding.code is FindingCode.FX_RATE_MISSING:
        return "¿Puede indicar el precio también en USD?"
    if finding.field == "warranty":
        return "¿Cuál es la garantía, en meses?"
    if finding.field == "price":
        return "¿Cuál es el precio, con su moneda en código de 3 letras (por ejemplo USD)?"
    if finding.field == "delivery":
        return "¿Cuál es el plazo de entrega, en días?"
    if finding.field == "power":
        return f"¿Puede confirmar la potencia en {power_requirement}?"
    return f"¿Puede aportar o corregir el dato de {finding.field}?"


def build_draft(result, document: NormalizedDocument) -> str | None:  # noqa: ANN001
    """Borrador derivado de los hallazgos accionables; None si no hay ninguno."""
    findings = [
        finding
        for finding in result.findings
        if finding.doc_id == document.doc_id and finding.code is not FindingCode.DUPLICATE_DOCUMENT
    ]
    if not findings:
        return None
    requirement = next(iter(result.requirements), None)
    if requirement is not None:
        regime = f" {requirement.regime.value}" if requirement.regime else ""
        power_requirement = f"{requirement.unit.value}{regime}"
    else:
        power_requirement = "kW"
    supplier_name = result.supplier_names.get(document.supplier_id, document.supplier_id)
    lines = [
        f"# Consulta — documento {document.doc_id}",
        "",
        "BORRADOR – NO ENVIADO",
        "",
        f"Proveedor: {supplier_name}",
        f"Documento: {document.filename}",
        "",
        "Para poder completar la comparación necesitamos aclarar estos puntos:",
        "",
    ]
    seen: set[str] = set()
    number = 0
    for finding in findings:
        question = _question(finding, power_requirement)
        if question in seen:
            continue
        seen.add(question)
        number += 1
        lines.append(f"{number}. {question}")
    lines.append("")
    return "\n".join(lines)

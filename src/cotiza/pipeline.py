"""Compone lectura, reglas, registro y reporte en una sola ejecución."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from cotiza.audit import Clock, write_decisions
from cotiza.loader import load_dataset
from cotiza.models import Comparison, Decision, Evaluation, Finding, NormalizedDocument
from cotiza.report import build_draft, build_report
from cotiza.rules import RULES, RuleContext, duplicate_map, price_in_usd


@dataclass(frozen=True, slots=True)
class PipelineResult:
    run_id: str
    documents: tuple[NormalizedDocument, ...]
    active_documents: tuple[NormalizedDocument, ...]
    duplicates: dict[str, str]
    findings: tuple[Finding, ...]
    evaluations: tuple[Evaluation, ...]
    comparisons: tuple[Comparison, ...]
    decisions: tuple[Decision, ...]
    records: tuple[dict, ...]
    prices_usd: dict[str, Decimal]
    supplier_names: dict[str, str]
    requirements: tuple
    draft_doc_ids: tuple[str, ...]


def run(
    data_dir: Path,
    out_dir: Path,
    *,
    run_id: str | None = None,
    clock: Clock | None = None,
) -> PipelineResult:
    """Ejecuta la PoC completa y escribe decisions.jsonl, report.md y drafts/."""
    effective_clock: Clock = clock or (lambda: datetime.now(UTC))
    effective_run_id = run_id or f"run-{effective_clock():%Y%m%dT%H%M%SZ}"
    loaded = load_dataset(data_dir)
    ctx = RuleContext(loaded.documents, loaded.requirements, loaded.fx_rates)

    decisions: list[Decision] = [
        Decision(
            "loader", finding.doc_id or "", finding.code.value, finding.message, finding.evidence
        )
        for finding in loaded.findings
    ]
    findings: list[Finding] = list(loaded.findings)
    evaluations: list[Evaluation] = []
    comparisons: list[Comparison] = []
    for rule in RULES:
        result = rule(ctx)
        findings.extend(result.findings)
        evaluations.extend(result.evaluations)
        comparisons.extend(result.comparisons)
        decisions.extend(result.decisions)

    duplicates = duplicate_map(ctx)
    active = tuple(doc for doc in loaded.documents if doc.readable and doc.doc_id not in duplicates)
    prices: dict[str, Decimal] = {}
    for document in active:
        value, _rate_id = price_in_usd(document, loaded.fx_rates)
        if value is not None:
            prices[document.doc_id] = value

    out_dir.mkdir(parents=True, exist_ok=True)
    records = write_decisions(
        out_dir / "decisions.jsonl",
        tuple(decisions),
        run_id=effective_run_id,
        clock=effective_clock,
    )
    shared = {
        "run_id": effective_run_id,
        "documents": loaded.documents,
        "active_documents": active,
        "duplicates": duplicates,
        "findings": tuple(findings),
        "evaluations": tuple(evaluations),
        "comparisons": tuple(comparisons),
        "decisions": tuple(decisions),
        "records": records,
        "prices_usd": prices,
        "supplier_names": {item.supplier_id: item.name for item in loaded.suppliers},
        "requirements": loaded.requirements,
    }
    provisional = PipelineResult(**shared, draft_doc_ids=())
    drafts: dict[str, str] = {}
    for document in active:
        draft = build_draft(provisional, document)
        if draft is not None:
            drafts[document.doc_id] = draft
    result = PipelineResult(**shared, draft_doc_ids=tuple(sorted(drafts)))

    drafts_dir = out_dir / "drafts"
    drafts_dir.mkdir(parents=True, exist_ok=True)
    for stale in drafts_dir.glob("consulta_*.md"):
        stale.unlink()
    for doc_id, text in drafts.items():
        (drafts_dir / f"consulta_{doc_id}.md").write_text(text, encoding="utf-8", newline="\n")
    (out_dir / "report.md").write_text(build_report(result), encoding="utf-8", newline="\n")
    return result

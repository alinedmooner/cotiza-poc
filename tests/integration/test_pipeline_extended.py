from datetime import UTC, datetime
from pathlib import Path

from cotiza.models import EvaluationStatus, FindingCode
from cotiza.pipeline import run

ROOT = Path(__file__).parents[2]
DATA = ROOT / "data-extended"
FIXED = datetime(2026, 1, 1, tzinfo=UTC)


def run_extended(tmp_path: Path):
    return run(DATA, tmp_path / "out", run_id="extended", clock=lambda: FIXED)


def test_extended_dataset_shape() -> None:
    assert len((DATA / "suppliers.csv").read_text(encoding="utf-8").splitlines()) == 9
    assert len((DATA / "documents.csv").read_text(encoding="utf-8").splitlines()) == 15


def test_extended_evaluations(tmp_path: Path) -> None:
    result = run_extended(tmp_path)
    statuses = {e.doc_id: e.status for e in result.evaluations}
    assert statuses == {
        "D01": EvaluationStatus.PASS,
        "D02": EvaluationStatus.PASS,  # umbral exacto: 1.200 kW COP
        "D03": EvaluationStatus.FAIL,  # 1.199,99 kW COP
        "D04": EvaluationStatus.UNVERIFIABLE,  # kVA con régimen correcto
        "D05": EvaluationStatus.UNVERIFIABLE,  # kW con régimen PRP
        "D06": EvaluationStatus.UNVERIFIABLE,  # kW sin régimen
        "D07": EvaluationStatus.PASS,
        "D08": EvaluationStatus.PASS,
        "D10": EvaluationStatus.PASS,
        "D11": EvaluationStatus.PASS,
        "D12": EvaluationStatus.PARSE_ERROR,  # potencia sin unidad
        "D13": EvaluationStatus.PASS,
        "D14": EvaluationStatus.UNVERIFIABLE,  # régimen ESP
    }


def test_extended_duplicates(tmp_path: Path) -> None:
    result = run_extended(tmp_path)
    # D09 repite a D01 dentro del mismo proveedor pese a mayúsculas,
    # espacios finales y líneas en blanco; D13 copia a D01 pero es de
    # otro proveedor, así que NO es duplicado.
    assert result.duplicates == {"D09": "D01"}
    active_ids = {doc.doc_id for doc in result.active_documents}
    assert "D13" in active_ids and "D10" in active_ids


def test_extended_findings(tmp_path: Path) -> None:
    result = run_extended(tmp_path)
    by_code: dict[FindingCode, set[str]] = {}
    for finding in result.findings:
        by_code.setdefault(finding.code, set()).add(finding.doc_id or "")
    assert by_code[FindingCode.DUPLICATE_DOCUMENT] == {"D09"}
    assert by_code[FindingCode.POWER_UNVERIFIABLE] == {"D04", "D05", "D06", "D14"}
    assert by_code[FindingCode.FX_RATE_MISSING] == {"D07"}  # GBP sin tasa directa
    assert by_code[FindingCode.REQUIRED_FIELD_MISSING] == {"D08", "D12"}
    parse_docs = {
        (finding.doc_id, finding.field)
        for finding in result.findings
        if finding.code is FindingCode.FIELD_PARSE_ERROR
    }
    assert parse_docs == {
        ("D11", "price"),  # USD 1,200.50: formato mixto ambiguo
        ("D12", "power"),  # potencia sin unidad
        ("D14", "price"),  # US$ mal formado
        ("D14", "delivery"),  # semanas no se convierten
        ("D14", "warranty"),  # años no se convierten
    }


def test_extended_prices_and_comparisons(tmp_path: Path) -> None:
    result = run_extended(tmp_path)
    # Conversión solo con tasa directa; D07 (GBP) queda fuera del precio.
    assert str(result.prices_usd["D06"]) == "143000.00"  # EUR 130.000 x 1,10
    assert "D07" not in result.prices_usd
    by_criterion = {c.criterion: c for c in result.comparisons}
    price = [(e.doc_id, e.rank) for e in by_criterion["price"].entries]
    # Triple empate a 200.000 entre D01, D02 y D13 (copia de otro proveedor).
    assert price == [("D01", 1), ("D02", 1), ("D13", 1), ("D10", 4), ("D08", 5)]
    delivery = [(e.doc_id, e.rank) for e in by_criterion["delivery"].entries]
    assert delivery == [
        ("D11", 1),
        ("D07", 2),
        ("D01", 3),
        ("D02", 3),
        ("D10", 3),
        ("D13", 3),
        ("D08", 7),
    ]
    warranty = [(e.doc_id, e.rank) for e in by_criterion["warranty"].entries]
    assert warranty == [("D02", 1), ("D01", 2), ("D07", 2), ("D10", 2), ("D13", 2), ("D11", 6)]
    # Los no elegibles nunca aparecen en la comparación.
    compared = {e.doc_id for c in result.comparisons for e in c.entries}
    assert compared.isdisjoint({"D03", "D04", "D05", "D06", "D12", "D14"})


def test_extended_drafts(tmp_path: Path) -> None:
    result = run_extended(tmp_path)
    assert set(result.draft_doc_ids) == {"D04", "D05", "D06", "D07", "D08", "D11", "D12", "D14"}

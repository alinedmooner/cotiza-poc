from datetime import UTC, datetime
from pathlib import Path

from cotiza.audit import verify_chain
from cotiza.models import EvaluationStatus
from cotiza.pipeline import run

ROOT = Path(__file__).parents[2]
FIXED = datetime(2026, 1, 1, tzinfo=UTC)


def run_demo(tmp_path: Path, out_name: str = "out"):
    return run(ROOT / "data", tmp_path / out_name, run_id="test-run", clock=lambda: FIXED)


def test_pipeline_matches_expected_table(tmp_path: Path) -> None:
    result = run_demo(tmp_path)
    statuses = {e.doc_id: e.status for e in result.evaluations}
    assert statuses["A"] is EvaluationStatus.PASS
    assert statuses["B"] is EvaluationStatus.UNVERIFIABLE
    assert statuses["C"] is EvaluationStatus.PASS
    assert result.prices_usd["A"].__str__() == "185000"
    assert result.prices_usd["C"].__str__() == "187000.00"
    assert result.duplicates == {"A2": "A"}
    compared = {entry.doc_id for comp in result.comparisons for entry in comp.entries}
    assert compared == {"A", "C"}


def test_outputs_and_report(tmp_path: Path) -> None:
    result = run_demo(tmp_path)
    out = tmp_path / "out"
    assert (out / "decisions.jsonl").is_file()
    assert (out / "drafts" / "consulta_B.md").is_file()
    assert (out / "drafts" / "consulta_C.md").is_file()
    assert not (out / "drafts" / "consulta_A.md").exists()
    assert not (out / "drafts" / "consulta_A2.md").exists()
    assert verify_chain(out / "decisions.jsonl")
    report = (out / "report.md").read_text(encoding="utf-8")
    for section in (
        "## Resumen",
        "## Datos extraídos",
        "## Duplicados",
        "## Faltantes y errores",
        "## Evaluación",
        "## Comparación",
        "## Qué no se puede concluir",
        "## Borradores generados",
    ):
        assert section in report
    assert "offer_A.txt:2" in report
    assert "187.000,00 USD" in report
    assert "185.000,00 USD" in report
    assert "seq" in report
    no_conclusion = report.split("## Qué no se puede concluir", 1)[1]
    line_b = next(line for line in no_conclusion.splitlines() if "**B**" in line)
    line_c = next(line for line in no_conclusion.splitlines() if "**C**" in line)
    assert "sin posición: 160.000,00 USD" in line_b
    # C sí tiene posición en precio; solo le falta la garantía.
    assert "sin posición" not in line_c
    draft_b = (out / "drafts" / "consulta_B.md").read_text(encoding="utf-8")
    assert "BORRADOR – NO ENVIADO" in draft_b
    assert "kW" in draft_b and "COP" in draft_b and "garantía" in draft_b.casefold()
    draft_c = (out / "drafts" / "consulta_C.md").read_text(encoding="utf-8")
    assert "garantía" in draft_c.casefold()
    assert result.run_id == "test-run"


def test_fixed_clock_is_byte_deterministic(tmp_path: Path) -> None:
    run_demo(tmp_path, "out1")
    run_demo(tmp_path, "out2")
    for name in ("decisions.jsonl", "report.md"):
        assert (tmp_path / "out1" / name).read_bytes() == (tmp_path / "out2" / name).read_bytes()

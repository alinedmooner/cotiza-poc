import json
from datetime import UTC, datetime
from pathlib import Path

from cotiza.audit import verify_chain, write_decisions
from cotiza.models import Decision, EvidenceRef

FIXED = datetime(2026, 1, 1, tzinfo=UTC)


def test_write_and_verify_chain(tmp_path: Path) -> None:
    path = tmp_path / "decisions.jsonl"
    decisions = (
        Decision(
            "duplicates", "A2", "DUPLICATE_DOCUMENT", "duplicado de A", EvidenceRef(file="o.txt")
        ),
        Decision("fx", "C", "FX_CONVERTED", "EUR->USD con FX1 (tasa 1.10)"),
    )
    records = write_decisions(path, decisions, run_id="run-1", clock=lambda: FIXED)
    assert [record["seq"] for record in records] == [1, 2]
    assert records[0]["prev_hash"] == "0" * 64
    assert records[1]["prev_hash"] == records[0]["hash"]
    assert records[0]["ts_utc"] == "2026-01-01T00:00:00Z"
    assert records[0]["run_id"] == "run-1"
    lines = path.read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[0])["rule_id"] == "duplicates"
    assert verify_chain(path)


def test_verify_chain_detects_tampering(tmp_path: Path) -> None:
    path = tmp_path / "decisions.jsonl"
    write_decisions(
        path,
        (Decision("fx", "C", "FX_CONVERTED", "original"),),
        run_id="run-1",
        clock=lambda: FIXED,
    )
    assert verify_chain(path)
    path.write_text(
        path.read_text(encoding="utf-8").replace("original", "alterado"), encoding="utf-8"
    )
    assert not verify_chain(path)

import json
import subprocess
import sys
from pathlib import Path

from cotiza.cli import main

ROOT = Path(__file__).parents[2]


def test_cli_run_ok_despite_business_findings(tmp_path: Path) -> None:
    out = tmp_path / "out"
    code = main(
        [
            "run",
            "--data",
            str(ROOT / "data"),
            "--out",
            str(out),
            "--run-id",
            "demo",
            "--now",
            "2026-01-01T00:00:00Z",
        ]
    )
    assert code == 0
    assert (out / "report.md").is_file()
    first = json.loads((out / "decisions.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert first["run_id"] == "demo"
    assert first["ts_utc"] == "2026-01-01T00:00:00Z"


def test_cli_run_fatal_data_error_returns_2(tmp_path: Path) -> None:
    code = main(["run", "--data", str(tmp_path / "no-existe"), "--out", str(tmp_path / "o")])
    assert code == 2


def test_cli_module_entrypoint(tmp_path: Path) -> None:
    out = tmp_path / "out"
    completed = subprocess.run(
        [sys.executable, "-m", "cotiza", "run", "--data", str(ROOT / "data"), "--out", str(out)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0
    assert (out / "report.md").is_file()

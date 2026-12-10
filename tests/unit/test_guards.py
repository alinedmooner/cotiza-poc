import ast
from pathlib import Path

SRC = Path(__file__).parents[2] / "src" / "cotiza"
BANNED_MODULES = {"socket", "urllib", "requests", "smtplib", "subprocess"}


def _python_files() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def test_src_has_no_network_or_subprocess_imports() -> None:
    assert _python_files()
    for path in _python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [(node.module or "").split(".")[0]]
            else:
                continue
            assert not (set(names) & BANNED_MODULES), f"{path}: {names}"


def test_src_has_no_power_factor_constant() -> None:
    for path in _python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant):
                assert node.value != 0.8, f"{path}: constante 0.8 prohibida"
                if isinstance(node.value, str):
                    assert "0.8" not in node.value and "0,8" not in node.value, path

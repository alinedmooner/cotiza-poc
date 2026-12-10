"""Punto de entrada de línea de comandos."""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from cotiza import __version__
from cotiza.models import DataError
from cotiza.pipeline import run


def _parse_now(text: str) -> datetime:
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"fecha ISO no válida: {text!r}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cotiza", description=__doc__)
    parser.add_argument("--version", action="version", version=f"cotiza {__version__}")
    subparsers = parser.add_subparsers(dest="command")
    run_parser = subparsers.add_parser("run", help="procesa un dataset y escribe las salidas")
    run_parser.add_argument("--data", type=Path, required=True, help="carpeta del dataset")
    run_parser.add_argument("--out", type=Path, required=True, help="carpeta de salida")
    run_parser.add_argument("--run-id", default=None, help="identificador de la ejecución")
    run_parser.add_argument("--now", type=_parse_now, default=None, help="instante ISO fijo")
    args = parser.parse_args(argv)
    if args.command != "run":
        parser.print_help()
        return 2
    now: datetime | None = args.now
    try:
        result = run(
            args.data,
            args.out,
            run_id=args.run_id,
            clock=(lambda: now) if now is not None else None,
        )
    except DataError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(
        f"run {result.run_id}: {len(result.active_documents)} documentos activos, "
        f"{len(result.findings)} hallazgos, salidas en {args.out}"
    )
    return 0

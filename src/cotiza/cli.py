"""Punto de entrada de línea de comandos."""

import argparse

from cotiza import __version__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cotiza", description=__doc__)
    parser.add_argument("--version", action="version", version=f"cotiza {__version__}")
    parser.parse_args(argv)
    return 0

"""Permite ejecutar el paquete con `python -m cotiza`."""

import sys

from cotiza.cli import main

if __name__ == "__main__":
    sys.exit(main())

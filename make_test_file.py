"""
make_test_file.py — gera arquivo binário grande para teste.

Exemplo:
    python make_test_file.py --output arquivo_grande.bin --mb 30
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera arquivo binário aleatório para teste.")
    parser.add_argument("--output", default=Path("arquivo_grande.bin"), type=Path)
    parser.add_argument("--mb", default=30, type=int, help="Tamanho em megabytes.")
    args = parser.parse_args()

    total_bytes = args.mb * 1024 * 1024
    args.output.write_bytes(os.urandom(total_bytes))
    print(f"Arquivo gerado: {args.output} ({total_bytes} bytes)")


if __name__ == "__main__":
    main()

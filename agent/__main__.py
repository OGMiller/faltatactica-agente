"""Punto de entrada.

python -m agent              corrida normal (en GitHub Actions)
python -m agent --dry-run    todo local: no manda Telegram, no publica y no guarda state/
python -m agent --forzar     corre aunque el turno ya haya corrido o esté fuera de horario
"""

from __future__ import annotations

import argparse
import sys

from agent import config
from agent.pipeline import ejecutar
from agent.util import configurar_logging


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="agent", description="Agente de noticias @Faltatactica.cl"
    )
    parser.add_argument("--dry-run", action="store_true", help="no manda Telegram ni guarda estado")
    parser.add_argument("--forzar", action="store_true", help="ignora el horario y el turno")
    args = parser.parse_args()
    configurar_logging()
    cfg = config.cargar(dry_run=args.dry_run)
    return ejecutar(cfg, forzar=args.forzar)


if __name__ == "__main__":
    sys.exit(main())

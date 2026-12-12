"""Horario de corridas.

El cron de GitHub Actions va en UTC y Chile cambia entre UTC-3 (verano) y UTC-4 (invierno).
Conversión elegida: el cron corre cada hora entre las 11:00 y las 03:00 UTC (cubre ambos
horarios) y aquí se decide con la hora real de America/Santiago.

El día se divide en turnos de 2 horas entre las 08:00 y las 23:59 de Chile (8 turnos:
08-10, 10-12, ..., 22-24). Trabaja la primera corrida de cada turno; las demás terminan en
segundos. Así, si GitHub atrasa un cron (pasa seguido), el turno no se pierde.
"""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

ZONA_CHILE = ZoneInfo("America/Santiago")
HORA_INICIO = 8


def hora_chile(ahora: datetime | None = None) -> datetime:
    ahora = ahora or datetime.now(UTC)
    return ahora.astimezone(ZONA_CHILE)


def turno_actual(ahora: datetime | None = None) -> str | None:
    """Identificador del turno de 2 horas (p. ej. '2026-12-12T10'), o None fuera de horario."""
    local = hora_chile(ahora)
    if local.hour < HORA_INICIO:
        return None
    inicio = local.hour - (local.hour % 2)
    return f"{local:%Y-%m-%d}T{inicio:02d}"

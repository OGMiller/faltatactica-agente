"""Chequeo diario: salud de feeds (aviso si uno falla 3 días seguidos) y resumen de la Fase 1.

python -m agent.health            chequeo real (manda Telegram y guarda state/)
python -m agent.health --dry-run  solo muestra el resultado
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime, timedelta

from agent import config
from agent.sources import rss
from agent.state import Estado, desde_iso
from agent.telegram import Telegram
from agent.util import configurar_logging, log, ocultar_secretos

DIAS_PARA_AVISAR = 3


def actualizar_salud(estado: Estado, resultados: dict[str, str], hoy: str) -> list[str]:
    """Actualiza salud_feeds y devuelve los feeds que acaban de cumplir 3 días fallando."""
    avisar = []
    for feed_id, error in resultados.items():
        s = estado.salud_feeds.setdefault(
            feed_id, {"dias_fallando": 0, "ultimo_ok": "", "ultimo_dia": ""}
        )
        if s.get("ultimo_dia") == hoy:
            continue  # ya se contó hoy
        s["ultimo_dia"] = hoy
        if error:
            s["dias_fallando"] += 1
            s["ultimo_error"] = error
            if s["dias_fallando"] == DIAS_PARA_AVISAR:
                avisar.append(f"{feed_id} ({error})")
        else:
            s["dias_fallando"] = 0
            s["ultimo_ok"] = hoy
            s.pop("ultimo_error", None)
    return avisar


def resumen_fase1(estado: Estado, horas: int = 24) -> str:
    limite = datetime.now(UTC) - timedelta(hours=horas)
    recientes = [b for b in estado.borradores.values() if desde_iso(b["enviado"]) >= limite]
    cuenta = {
        e: sum(1 for b in recientes if b["estado"] == e)
        for e in ("aprobado", "rechazado", "expirado", "enviado")
    }
    total = len(estado.borradores)
    ok_total = sum(1 for b in estado.borradores.values() if b["estado"] == "aprobado")
    no_total = sum(1 for b in estado.borradores.values() if b["estado"] == "rechazado")
    motivos = [
        f"• {b['titular'][:50]}: {b['motivo']}"
        for b in recientes
        if b["estado"] == "rechazado" and b.get("motivo")
    ]
    detalle = ("Motivos de los NO:\n" + "\n".join(motivos) + "\n") if motivos else ""
    return (
        f"📊 Resumen últimas {horas} h: {len(recientes)} borradores\n"
        f"OK {cuenta['aprobado']} · NO {cuenta['rechazado']} · sin respuesta {cuenta['expirado']} · pendientes {cuenta['enviado']}\n"
        f"Acumulado: {total} borradores, OK {ok_total}, NO {no_total}\n"
        f"{detalle}"
        f"Checkpoint Fase 1: 3 días con menos de 1 error cada 10."
    )


def main() -> int:
    parser = argparse.ArgumentParser(prog="agent.health")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    configurar_logging()
    cfg = config.cargar(dry_run=args.dry_run)
    estado = Estado.cargar(cfg.dir_estado)
    feeds = rss.cargar_feeds(cfg.raiz / "config" / "feeds.yaml")
    _, resultados = rss.buscar(feeds)
    hoy = datetime.now(UTC).date().isoformat()
    avisar = actualizar_salud(estado, resultados, hoy)
    sanos = sum(1 for e in resultados.values() if not e)
    log.info("Feeds sanos: %d/%d", sanos, len(resultados))
    mensaje = resumen_fase1(estado) + f"\nFeeds sanos: {sanos}/{len(resultados)}"
    if avisar:
        mensaje += f"\n⚠️ Feeds con {DIAS_PARA_AVISAR} días fallando: " + ", ".join(avisar)
    log.info("%s", mensaje)
    if cfg.telegram_activo:
        try:
            Telegram(cfg.telegram_token, cfg.telegram_chat_id).enviar_mensaje(mensaje)
        except Exception as ex:
            log.error("No se pudo enviar el resumen: %s", ocultar_secretos(str(ex)))
    if not cfg.dry_run:
        estado.guardar()
    return 0


if __name__ == "__main__":
    sys.exit(main())

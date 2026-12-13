"""Reenvía borradores ya redactados con el diseño actual, sin volver a llamar al LLM.

python -m agent.reenviar AB12 CD34   reenvía esos borradores
python -m agent.reenviar todos       reenvía los de las últimas 24 h sin OK ni NO
python -m agent.reenviar todos --dry-run   solo genera las tarjetas en salida/

Cada reenvío sale con un ID nuevo; el borrador original queda como "reemplazado".
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import UTC, datetime, timedelta

from agent import config
from agent.horario import hora_chile
from agent.render.card import generar_tarjeta
from agent.render.palettes import PALETAS, paleta_para
from agent.state import Estado, ahora_iso, desde_iso
from agent.telegram import Telegram, id_corto
from agent.util import configurar_logging, log, ocultar_secretos

REENVIABLES = ("enviado", "expirado")


def elegir(estado: Estado, pedidos: list[str], horas: int = 24) -> list[str]:
    """IDs a reenviar. 'todos' = los de las últimas horas que no tuvieron OK ni NO."""
    if any(p.lower() == "todos" for p in pedidos):
        limite = datetime.now(UTC) - timedelta(hours=horas)
        return [
            i
            for i, b in estado.borradores.items()
            if b["estado"] in REENVIABLES and desde_iso(b["enviado"]) >= limite
        ]
    ids = []
    for p in pedidos:
        p = p.strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{4,6}", p):
            log.warning("ID inválido: %s", p[:10])
        elif p not in estado.borradores:
            log.warning("No existe el borrador %s", p)
        else:
            ids.append(p)
    return ids


def pie_de_foto(b: dict) -> str:
    partes = [b["texto"].strip(), f"📰 Fuente: {', '.join(b['medios'][:3])}"]
    if b.get("hashtags"):
        partes.append(" ".join(b["hashtags"]))
    return "\n\n".join(partes)


def encabezado(nuevo: str, original: str, b: dict, clave: str, minutos: int) -> str:
    lineas = [
        f"📝 BORRADOR {nuevo} · estilo {PALETAS[clave].nombre}",
        f"(reenvío de {original} con el diseño nuevo)",
        "",
        b["titular"],
    ]
    if b.get("avisos"):
        lineas += ["", "⚠️ " + "\n⚠️ ".join(b["avisos"])]
    lineas += ["", f"Responde OK {nuevo} o NO {nuevo} (plazo {minutos // 60} h)"]
    return "\n".join(lineas)


def reenviar(cfg, estado: Estado, tg: Telegram | None, ids: list[str]) -> list[str]:
    nuevos = []
    for original in ids:
        b = estado.borradores[original]
        nuevo = id_corto(set(estado.borradores))
        clave = paleta_para(len(estado.borradores))
        ruta = generar_tarjeta(
            b["titular"],
            b["bajada"],
            b["categoria"],
            hora_chile(),
            clave,
            cfg.dir_salida / f"{nuevo}.jpg",
            destacar=b.get("destacar") or [],
            es_rumor="rumor" in b.get("avisos", []),
        )
        enlaces = "\n".join(f"• {u}" for u in b.get("urls", [])[:4])
        if tg:
            tg.enviar_borrador(
                ruta,
                encabezado(nuevo, original, b, clave, cfg.minutos_aprobacion),
                f"{pie_de_foto(b)}\n\n———\nFuentes:\n{enlaces}",
            )
        else:
            log.info("[dry-run] %s -> %s (%s) %s", original, nuevo, clave, ruta)
        estado.borradores[nuevo] = {
            **b,
            "enviado": ahora_iso(),
            "estado": "enviado",
            "paleta": clave,
            "reemplaza": original,
        }
        estado.borradores[original]["estado"] = "reemplazado"
        nuevos.append(nuevo)
    return nuevos


def main() -> int:
    parser = argparse.ArgumentParser(prog="agent.reenviar")
    parser.add_argument("ids", nargs="+", help="IDs de borradores o 'todos'")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    configurar_logging()
    cfg = config.cargar(dry_run=args.dry_run)
    estado = Estado.cargar(cfg.dir_estado)
    ids = elegir(estado, args.ids)
    if not ids:
        log.info("No hay borradores para reenviar")
        return 0
    tg = Telegram(cfg.telegram_token, cfg.telegram_chat_id) if cfg.telegram_activo else None
    try:
        nuevos = reenviar(cfg, estado, tg, ids)
    except Exception as ex:
        log.error("Falló el reenvío: %s", ocultar_secretos(str(ex)))
        return 1
    finally:
        if not cfg.dry_run:
            estado.guardar()
    log.info("Reenviados: %s", ", ".join(f"{o}->{n}" for o, n in zip(ids, nuevos, strict=True)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

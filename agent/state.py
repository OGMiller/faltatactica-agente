"""Historial del agente en archivos JSON dentro de state/ (se commitea en cada corrida).

- vistas.json: cada noticia vista, con su estado y el motivo si se descartó.
- borradores.json: borradores enviados a Telegram y la respuesta de Matías (OK/NO/expirado).
- control.json: offset de Telegram, fallos seguidos, uso diario del LLM, hashtags recientes.
- salud_feeds.json: chequeo diario de cada feed.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

DIAS_VISTAS = 7
DIAS_BORRADORES = 30


def ahora_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def desde_iso(texto: str) -> datetime:
    return datetime.fromisoformat(texto)


class Estado:
    ARCHIVOS = ("vistas", "borradores", "control", "salud_feeds")

    def __init__(self, directorio: Path):
        self.dir = directorio
        self.vistas: dict[str, dict] = {}
        self.borradores: dict[str, dict] = {}
        self.control: dict = {}
        self.salud_feeds: dict[str, dict] = {}

    @classmethod
    def cargar(cls, directorio: Path) -> Estado:
        est = cls(directorio)
        for nombre in cls.ARCHIVOS:
            ruta = directorio / f"{nombre}.json"
            if ruta.exists():
                setattr(est, nombre, json.loads(ruta.read_text(encoding="utf-8")))
        est.control.setdefault("telegram_offset", 0)
        est.control.setdefault("fallos_seguidos", 0)
        est.control.setdefault("llamadas_llm", {})
        est.control.setdefault("hashtags_recientes", [])
        est.control.setdefault("ultimo_turno", "")
        return est

    def guardar(self) -> None:
        self.podar()
        self.dir.mkdir(parents=True, exist_ok=True)
        for nombre in self.ARCHIVOS:
            ruta = self.dir / f"{nombre}.json"
            datos = json.dumps(getattr(self, nombre), ensure_ascii=False, indent=1, sort_keys=True)
            ruta.write_text(datos + "\n", encoding="utf-8")

    def podar(self) -> None:
        limite_v = datetime.now(UTC) - timedelta(days=DIAS_VISTAS)
        self.vistas = {k: v for k, v in self.vistas.items() if desde_iso(v["ts"]) >= limite_v}
        limite_b = datetime.now(UTC) - timedelta(days=DIAS_BORRADORES)
        self.borradores = {
            k: v for k, v in self.borradores.items() if desde_iso(v["enviado"]) >= limite_b
        }
        hoy = datetime.now(UTC).date()
        self.control["llamadas_llm"] = {
            d: n
            for d, n in self.control["llamadas_llm"].items()
            if (hoy - datetime.fromisoformat(d).date()).days <= 7
        }

    # --- noticias vistas ---
    def marcar_vista(self, id_: str, titulo: str, estado: str, motivo: str = "") -> None:
        previo = self.vistas.get(id_)
        if previo and previo["estado"] == "procesada" and estado != "procesada":
            return
        self.vistas[id_] = {
            "t": titulo[:140],
            "ts": previo["ts"] if previo else ahora_iso(),
            "estado": estado,
            "motivo": motivo,
        }

    def ya_procesada(self, id_: str) -> bool:
        v = self.vistas.get(id_)
        return bool(v and v["estado"] == "procesada")

    def titulos_procesados(self, horas: int = 72) -> list[str]:
        limite = datetime.now(UTC) - timedelta(hours=horas)
        return [
            v["t"]
            for v in self.vistas.values()
            if v["estado"] == "procesada" and desde_iso(v["ts"]) >= limite
        ]

    # --- presupuesto LLM ---
    def llamadas_hoy(self) -> int:
        return self.control["llamadas_llm"].get(datetime.now(UTC).date().isoformat(), 0)

    def sumar_llamadas(self, n: int) -> None:
        hoy = datetime.now(UTC).date().isoformat()
        self.control["llamadas_llm"][hoy] = self.llamadas_hoy() + n

    # --- hashtags ---
    def registrar_hashtags(self, hashtags: list[str], maximo: int = 50) -> None:
        recientes = self.control["hashtags_recientes"] + [h.lower() for h in hashtags]
        self.control["hashtags_recientes"] = recientes[-maximo:]

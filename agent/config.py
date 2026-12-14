"""Configuración: variables de entorno (.env en local, secrets/vars en GitHub Actions)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from agent.util import log, registrar_secretos

RAIZ = Path(__file__).resolve().parent.parent
MODOS = ("draft", "approve", "auto")


@dataclass(frozen=True)
class Config:
    raiz: Path
    publish_mode: str
    pause: bool
    dry_run: bool
    gemini_key: str
    groq_key: str
    football_data_token: str
    telegram_token: str
    telegram_chat_id: str
    gemini_model: str
    groq_model: str
    local_llm_url: str
    local_llm_model: str
    max_borradores_por_corrida: int = 3
    presupuesto_llm_diario: int = 40
    minutos_aprobacion: int = 120
    fotos: bool = True  # fotos de Wikimedia Commons (regla 6); FOTOS=false las apaga
    reels: bool = True  # versión Reel de cada borrador (prototipo Fase 4); REELS=false la apaga

    @property
    def dir_estado(self) -> Path:
        # En GitHub Actions el historial viene de la rama "estado" (DIR_ESTADO=.estado/state)
        otro = os.environ.get("DIR_ESTADO", "").strip()
        return (self.raiz / otro) if otro else self.raiz / "state"

    @property
    def dir_salida(self) -> Path:
        return self.raiz / "salida"

    @property
    def telegram_activo(self) -> bool:
        return bool(self.telegram_token and self.telegram_chat_id) and not self.dry_run


def _env(nombre: str, defecto: str = "") -> str:
    return (os.environ.get(nombre) or defecto).strip()


def cargar(dry_run: bool = False, raiz: Path | None = None) -> Config:
    raiz = raiz or RAIZ
    load_dotenv(raiz / ".env", override=False)

    modo = _env("PUBLISH_MODE", "draft").lower()
    if modo not in MODOS:
        log.warning("PUBLISH_MODE desconocido; se usa 'draft'")
        modo = "draft"
    if modo != "draft":
        # Fase 1: la publicación en Instagram aún no está implementada.
        log.warning("PUBLISH_MODE=%s, pero en la Fase 1 solo se generan borradores", modo)

    cfg = Config(
        raiz=raiz,
        publish_mode=modo,
        pause=_env("PAUSE", "false").lower() in ("true", "1", "si", "sí", "yes"),
        dry_run=dry_run,
        gemini_key=_env("GEMINI_API_KEY"),
        groq_key=_env("GROQ_API_KEY"),
        football_data_token=_env("FOOTBALL_DATA_TOKEN"),
        telegram_token=_env("TELEGRAM_BOT_TOKEN"),
        telegram_chat_id=_env("TELEGRAM_CHAT_ID"),
        gemini_model=_env("GEMINI_MODEL", "gemini-flash-latest"),
        groq_model=_env("GROQ_MODEL", "llama-3.3-70b-versatile"),
        local_llm_url=_env("LOCAL_LLM_URL"),
        local_llm_model=_env("LOCAL_LLM_MODEL", "qwen3:4b-instruct-2507-q4_K_M"),
        fotos=_env("FOTOS", "true").lower() not in ("false", "0", "no"),
        reels=_env("REELS", "true").lower() not in ("false", "0", "no"),
    )
    registrar_secretos(
        [
            cfg.gemini_key,
            cfg.groq_key,
            cfg.football_data_token,
            cfg.telegram_token,
            _env("IG_ACCESS_TOKEN"),
        ]
    )
    return cfg

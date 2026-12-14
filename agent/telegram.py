"""Paso 6: borradores y alertas por Telegram. Sin servidor ni webhook: respuestas con getUpdates.

El token va en la URL de la API de Telegram, así que los errores se reescriben sin URL
para que nunca aparezca en logs.
"""

from __future__ import annotations

import re
import secrets
from pathlib import Path

import requests

API = "https://api.telegram.org"
ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sin O/0/I/1 para no confundir
PATRON_RESPUESTA = re.compile(
    r"^\s*(OK|NO)\s+#?([A-Za-z0-9]{4,6})\b\s*[:\-–—]?\s*(.*)$", re.IGNORECASE
)
LIMITE_CAPTION = 1024
LIMITE_MENSAJE = 4096


class TelegramError(Exception):
    pass


def id_corto(existentes: set[str], largo: int = 4) -> str:
    while True:
        nuevo = "".join(secrets.choice(ALFABETO) for _ in range(largo))
        if nuevo not in existentes:
            return nuevo


def parsear_respuestas(updates: list[dict], chat_id: str) -> list[tuple[str, str, str]]:
    """Extrae (OK|NO, ID, motivo) de los mensajes del chat de Matías. Ignora otros chats.

    El motivo es opcional ("NO AB12 dato malo") y sirve para medir el checkpoint de la Fase 1.
    """
    respuestas = []
    for u in updates:
        msg = u.get("message") or u.get("edited_message") or {}
        if str((msg.get("chat") or {}).get("id")) != str(chat_id):
            continue
        for linea in (msg.get("text") or "").splitlines():
            m = PATRON_RESPUESTA.match(linea)
            if m:
                respuestas.append(
                    (m.group(1).upper(), m.group(2).upper(), m.group(3).strip()[:200])
                )
    return respuestas


class Telegram:
    def __init__(self, token: str, chat_id: str, sesion: requests.Session | None = None):
        self._token = token
        self.chat_id = chat_id
        self.sesion = sesion or requests.Session()

    def _llamar(
        self, metodo: str, data: dict | None = None, files: dict | None = None, timeout: int = 60
    ) -> dict:
        try:
            r = self.sesion.post(
                f"{API}/bot{self._token}/{metodo}", data=data, files=files, timeout=timeout
            )
            datos = r.json()
        except (requests.RequestException, ValueError) as ex:
            raise TelegramError(f"{metodo}: {type(ex).__name__}") from None
        if not datos.get("ok"):
            raise TelegramError(
                f"{metodo}: {datos.get('error_code')} {datos.get('description', '')}"
            )
        return datos.get("result")

    def enviar_mensaje(self, texto: str) -> int:
        res = self._llamar(
            "sendMessage",
            {
                "chat_id": self.chat_id,
                "text": texto[:LIMITE_MENSAJE],
                "disable_web_page_preview": "true",
            },
        )
        return res["message_id"]

    def enviar_foto(self, foto: Path, caption: str) -> int:
        with foto.open("rb") as f:
            res = self._llamar(
                "sendPhoto",
                {"chat_id": self.chat_id, "caption": caption[:LIMITE_CAPTION]},
                {"photo": (foto.name, f, "image/jpeg")},
            )
        return res["message_id"]

    def enviar_video(self, video: Path, caption: str) -> int:
        """Reel vertical (máx. 50 MB por la API de bots)."""
        with video.open("rb") as f:
            res = self._llamar(
                "sendVideo",
                {
                    "chat_id": self.chat_id,
                    "caption": caption[:LIMITE_CAPTION],
                    "width": 1080,
                    "height": 1920,
                    "supports_streaming": "true",
                },
                {"video": (video.name, f, "video/mp4")},
                timeout=180,
            )
        return res["message_id"]

    def enviar_borrador(
        self, foto: Path, encabezado: str, pie_de_foto: str, video: Path | None = None
    ) -> int:
        """Tarjeta con encabezado corto, el Reel (si hay) y el pie de foto completo aparte.

        Si el video falla, el borrador sigue: la tarjeta es lo que se revisa."""
        mid = self.enviar_foto(foto, encabezado)
        if video:
            try:
                self.enviar_video(video, "🎬 Versión Reel (misma noticia)")
            except TelegramError as ex:
                self.enviar_mensaje(f"🎬 No se pudo enviar el Reel ({ex})")
        self.enviar_mensaje(pie_de_foto)
        return mid

    def alerta(self, texto: str) -> None:
        self.enviar_mensaje(f"⚠️ Agente Faltatactica\n{texto}")

    def leer_respuestas(self, offset: int) -> tuple[list[tuple[str, str, str]], int]:
        updates = (
            self._llamar(
                "getUpdates",
                {"offset": offset, "timeout": 0, "allowed_updates": '["message","edited_message"]'},
            )
            or []
        )
        nuevo_offset = max([u["update_id"] + 1 for u in updates], default=offset)
        return parsear_respuestas(updates, self.chat_id), nuevo_offset

"""Utilidades comunes: logging sin secretos, normalización de texto, hashes y JSON."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from html import unescape

log = logging.getLogger("agente")

_SECRETOS: list[str] = []


def registrar_secretos(valores: list[str]) -> None:
    """Guarda los valores secretos para borrarlos de cualquier mensaje de log."""
    for v in valores:
        if v and len(v) >= 6 and v not in _SECRETOS:
            _SECRETOS.append(v)


def ocultar_secretos(texto: str) -> str:
    for s in _SECRETOS:
        texto = texto.replace(s, "[OCULTO]")
    # Defensa extra: tokens de bot de Telegram dentro de URLs
    return re.sub(r"bot\d+:[\w-]+", "bot[OCULTO]", texto)


class _FiltroSecretos(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = ocultar_secretos(record.getMessage())
        record.args = ()
        return True


def configurar_logging(nivel: int = logging.INFO) -> None:
    raiz = logging.getLogger()
    if any(isinstance(f, _FiltroSecretos) for h in raiz.handlers for f in h.filters):
        return
    manejador = logging.StreamHandler()
    manejador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))
    manejador.addFilter(_FiltroSecretos())
    raiz.addHandler(manejador)
    raiz.setLevel(nivel)
    # También en el logger del agente: así cualquier handler recibe el mensaje ya limpio
    log.addFilter(_FiltroSecretos())
    # urllib3 registra URLs completas (con el token de Telegram): silenciarlo
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes y sin signos: para comparar textos."""
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9ñ ]+", " ", texto).strip()


def clave_medio(nombre: str) -> str:
    """Identidad de un medio para la regla 1: 'AlAireLibre.cl' y 'Al Aire Libre' son el mismo."""
    partes = [
        p for p in normalizar(nombre).split() if p not in ("https", "http", "www", "cl", "com")
    ]
    clave = "".join(partes)
    if clave.endswith("chile") and len(clave) > 7:
        clave = clave[: -len("chile")]
    return clave or normalizar(nombre)


def limpiar_html(texto: str) -> str:
    texto = re.sub(r"<[^>]+>", " ", texto or "")
    return re.sub(r"\s+", " ", unescape(texto)).strip()


def hash_corto(texto: str, largo: int = 16) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:largo]


def extraer_json(texto: str) -> dict:
    """Extrae el primer objeto JSON de una respuesta de LLM (tolera ```json y texto extra)."""
    texto = texto.strip()
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto)
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        pass
    inicio = texto.find("{")
    if inicio == -1:
        raise ValueError("La respuesta no contiene JSON")
    profundidad = 0
    en_cadena = False
    escape = False
    for i in range(inicio, len(texto)):
        c = texto[i]
        if en_cadena:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == '"':
                en_cadena = False
        elif c == '"':
            en_cadena = True
        elif c == "{":
            profundidad += 1
        elif c == "}":
            profundidad -= 1
            if profundidad == 0:
                return json.loads(texto[inicio : i + 1])
    raise ValueError("JSON incompleto en la respuesta")


# Emojis y símbolos pictográficos (con selector de variación o unión opcional)
EMOJI = re.compile(
    "[\U0001f000-\U0001faff\u2190-\u21ff\u2300-\u23ff\u2600-\u27bf\u2b00-\u2bff][\ufe0f\u200d]*"
)


def contar_emojis(texto: str) -> int:
    return len(EMOJI.findall(texto))


def sin_emojis(texto: str) -> str:
    return re.sub(r"\s{2,}", " ", EMOJI.sub("", texto)).strip()


def limitar_emojis(texto: str, maximo: int) -> str:
    """Deja los primeros `maximo` emojis y borra el resto."""
    vistos = 0

    def cortar(m):
        nonlocal vistos
        vistos += 1
        return m.group() if vistos <= maximo else ""

    return re.sub(r"[ \t]{2,}", " ", EMOJI.sub(cortar, texto)).strip()

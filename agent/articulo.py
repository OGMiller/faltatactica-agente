"""Lee el cuerpo de los artículos elegidos para que la redacción tenga detalles y citas.

Solo los medios de la lista curada (las URL de Google News son redirecciones). Si algo falla,
la noticia queda con su resumen del feed: nunca bloquea la corrida.
Extractor propio y simple: los párrafos <p> del <article> (o de la página), sin menús ni pies.
"""

from __future__ import annotations

import re
from html import unescape
from html.parser import HTMLParser

import requests

from agent.modelos import Grupo
from agent.util import log

AGENTE_HTTP = "noticias-futbol-bot/1.0 (python-requests)"
MAX_CUERPO = 3500  # caracteres por artículo que se pasan a la IA
MAX_POR_GRUPO = 3
MIN_PARRAFO = 60  # párrafos más cortos suelen ser menús, firmas o pies de foto
IGNORAR = {"script", "style", "nav", "footer", "header", "aside", "form", "figcaption", "noscript"}
RUIDO = re.compile(
    r"suscr[ií]b|newsletter|cookies|publicidad|te puede interesar|lee tambi[eé]n|"
    r"s[ií]guenos|whatsapp|derechos reservados|todos los derechos",
    re.I,
)


class _Parrafos(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parrafos: list[tuple[bool, str]] = []  # (dentro de <article>, texto)
        self._ignorar = 0
        self._article = 0
        self._en_p = False
        self._buffer: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in IGNORAR:
            self._ignorar += 1
        elif tag == "article":
            self._article += 1
        elif tag == "p" and not self._ignorar:
            self._en_p, self._buffer = True, []
        elif tag == "br" and self._en_p:
            self._buffer.append(" ")

    def handle_endtag(self, tag):
        if tag in IGNORAR and self._ignorar:
            self._ignorar -= 1
        elif tag == "article" and self._article:
            self._article -= 1
        elif tag == "p" and self._en_p:
            texto = " ".join("".join(self._buffer).split())
            self.parrafos.append((self._article > 0, texto))
            self._en_p = False

    def handle_data(self, data):
        if self._en_p and not self._ignorar:
            self._buffer.append(data)


def extraer_cuerpo(html: str) -> str:
    """Texto del artículo: párrafos largos, preferentemente dentro de <article>."""
    p = _Parrafos()
    try:
        p.feed(html)
    except Exception:
        return ""
    utiles = [(a, unescape(t)) for a, t in p.parrafos if len(t) >= MIN_PARRAFO]
    utiles = [(a, t) for a, t in utiles if not RUIDO.search(t)]
    en_article = [t for a, t in utiles if a]
    elegidos = en_article if len(en_article) >= 2 else [t for _, t in utiles]
    vistos: set[str] = set()
    salida = []
    for t in elegidos:
        if t not in vistos:
            vistos.add(t)
            salida.append(t)
    return "\n".join(salida)[:MAX_CUERPO]


def completar_cuerpos(grupos: list[Grupo], sesion: requests.Session | None = None) -> int:
    """Llena Noticia.cuerpo en los grupos elegidos. Devuelve cuántos artículos se leyeron."""
    sesion = sesion or requests.Session()
    sesion.headers["User-Agent"] = AGENTE_HTTP
    leidos = 0
    for g in grupos:
        candidatas = [n for n in g.noticias if n.curada and "news.google." not in n.url]
        for n in candidatas[:MAX_POR_GRUPO]:
            try:
                r = sesion.get(n.url, timeout=15)
                if r.status_code != 200 or "html" not in r.headers.get("Content-Type", ""):
                    continue
                n.cuerpo = extraer_cuerpo(r.text)
                leidos += bool(n.cuerpo)
            except Exception as ex:
                log.info("No se pudo leer %s: %s", n.medio, type(ex).__name__)
    return leidos

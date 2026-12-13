"""Lectura de feeds RSS curados (config/feeds.yaml)."""

from __future__ import annotations

import calendar
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import feedparser
import requests
import yaml

from agent.modelos import Noticia
from agent.util import clave_medio, hash_corto, limpiar_html, log

AGENTE_HTTP = "Mozilla/5.0 (compatible; FaltatacticaBot/1.0; +https://github.com/OGMiller/faltatactica-agente)"
HORAS_MAXIMAS = 36


@dataclass
class Feed:
    id: str
    nombre: str
    url: str
    region: str
    filtro: str = "ninguno"
    oficial: bool = False
    tipo: str = "rss"


def cargar_feeds(ruta: Path) -> list[Feed]:
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    return [Feed(**f) for f in datos["feeds"]]


def _fecha(entrada) -> datetime | None:
    for campo in ("published_parsed", "updated_parsed"):
        t = entrada.get(campo)
        if t:
            return datetime.fromtimestamp(calendar.timegm(t), tz=UTC)
    return None


def _medio_y_titulo(feed: Feed, entrada) -> tuple[str, str]:
    titulo = limpiar_html(entrada.get("title", ""))
    if feed.tipo != "google_news":
        return feed.nombre, titulo
    fuente = entrada.get("source") or {}
    medio = (fuente.get("title") or "").strip()
    # Google News agrega " - Medio" al final del título
    if " - " in titulo:
        base, sufijo = titulo.rsplit(" - ", 1)
        medio = medio or sufijo.strip()
        titulo = base.strip()
    if medio.startswith("http"):
        # a veces Google News entrega la URL del medio en vez del nombre
        medio = re.sub(r"^https?://(www\.)?", "", medio).strip("/")
    return medio or "Google News", titulo


def parsear(feed: Feed, contenido: bytes, ahora: datetime | None = None) -> list[Noticia]:
    ahora = ahora or datetime.now(UTC)
    limite = ahora - timedelta(hours=HORAS_MAXIMAS)
    datos = feedparser.parse(contenido)
    noticias = []
    for e in datos.entries:
        url = (e.get("link") or "").strip()
        if not url:
            continue
        publicada = _fecha(e)
        if publicada and publicada < limite:
            continue
        medio, titulo = _medio_y_titulo(feed, e)
        if not titulo:
            continue
        resumen = "" if feed.tipo == "google_news" else limpiar_html(e.get("summary", ""))
        noticias.append(
            Noticia(
                id=hash_corto(url),
                titulo=titulo,
                url=url,
                resumen=resumen[:1200],
                medio=medio,
                feed=feed.id,
                region=feed.region,
                publicada=publicada,
                oficial=feed.oficial,
                curada=feed.tipo != "google_news",
            )
        )
    return noticias


def descargar(feed: Feed, sesion: requests.Session) -> bytes:
    r = sesion.get(feed.url, timeout=20, headers={"User-Agent": AGENTE_HTTP})
    r.raise_for_status()
    return r.content


def revisar_feed(feed: Feed, sesion: requests.Session) -> tuple[list[Noticia], str]:
    """Devuelve (noticias, error). error vacío = feed sano."""
    try:
        contenido = descargar(feed, sesion)
        datos = feedparser.parse(contenido)
        if not datos.entries:
            return [], "sin ítems o no es un feed"
        return parsear(feed, contenido), ""
    except requests.RequestException as ex:
        codigo = getattr(getattr(ex, "response", None), "status_code", None)
        return [], f"{type(ex).__name__}{f' {codigo}' if codigo else ''}"
    except Exception as ex:  # feed corrupto: no debe tumbar la corrida
        return [], type(ex).__name__


def buscar(feeds: list[Feed]) -> tuple[list[Noticia], dict[str, str]]:
    """Descarga todos los feeds en paralelo. Devuelve noticias y {feed_id: error}."""
    sesion = requests.Session()
    noticias: list[Noticia] = []
    salud: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        for feed, (items, error) in zip(
            feeds, ex.map(lambda f: revisar_feed(f, sesion), feeds), strict=True
        ):
            salud[feed.id] = error
            if error:
                log.warning("Feed %s falló: %s", feed.id, error)
            noticias.extend(items)
    # un medio de la lista que llega vía Google News sigue contando como curado
    curados = {clave_medio(f.nombre) for f in feeds if f.tipo != "google_news"}
    for n in noticias:
        if not n.curada and clave_medio(n.medio) in curados:
            n.curada = True
    # misma URL en dos feeds (p. ej. AS portada e internacional): quedarse con una
    unicas = {n.id: n for n in reversed(noticias)}
    log.info("Feeds: %d noticias recientes de %d feeds", len(unicas), len(feeds))
    return list(unicas.values()), salud

"""Paso 2: filtro sin IA, agrupación por hecho y selección de los mejores grupos."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

import yaml
from rapidfuzz import fuzz

from agent.modelos import Grupo, Noticia
from agent.util import normalizar

PALABRAS_VACIAS = set(
    [
        "el",
        "la",
        "los",
        "las",
        "un",
        "una",
        "unos",
        "unas",
        "de",
        "del",
        "al",
        "a",
        "en",
        "y",
        "o",
        "u",
        "que",
        "con",
        "por",
        "para",
        "su",
        "sus",
        "se",
        "lo",
        "le",
        "les",
        "es",
        "son",
        "fue",
        "ser",
        "como",
        "mas",
        "pero",
        "sin",
        "sobre",
        "tras",
        "ante",
        "entre",
        "hasta",
        "desde",
        "este",
        "esta",
        "estos",
        "estas",
        "ese",
        "esa",
        "ya",
        "muy",
        "hay",
        "tiene",
        "tienen",
        "sera",
        "han",
        "ha",
        "no",
        "si",
        "the",
        "of",
        "to",
        "and",
        "in",
        "for",
        "on",
        "with",
        "at",
        "by",
        "from",
        "is",
        "are",
    ]
)


@dataclass
class Palabras:
    futbol: list[str]
    otros_deportes: list[str]
    titulos_excluidos: list[str]
    fuera_de_nicho: list[str]
    vetados: list[str]
    rumor: list[str]


def cargar_palabras(ruta: Path) -> Palabras:
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    return Palabras(
        **{
            k: [normalizar(p) + ("*" if p.endswith("*") else "") for p in v]
            for k, v in datos.items()
        }
    )


@lru_cache(maxsize=512)
def _patron(palabra: str) -> re.Pattern:
    if palabra.endswith("*"):
        return re.compile(rf"\b{re.escape(palabra[:-1])}")
    return re.compile(rf"\b{re.escape(palabra)}\b")


def coincidencias(texto: str, palabras: list[str]) -> list[str]:
    """Palabras de la lista presentes en el texto (como palabra completa, sin tildes)."""
    norm = normalizar(texto)
    return [p for p in palabras if _patron(p).search(norm)]


def motivo_descarte(noticia: Noticia, filtro_feed: str, kw: Palabras) -> str:
    """Devuelve el motivo para descartar la noticia, o '' si pasa el filtro."""
    texto = f"{noticia.titulo} {noticia.resumen}"
    if coincidencias(noticia.titulo, kw.titulos_excluidos):
        return "título de en vivo/horario/transmisión"
    nicho = coincidencias(f"{noticia.titulo} {noticia.url}", kw.fuera_de_nicho)
    if nicho:
        return f"fuera del nicho ({nicho[0]})"
    otros = coincidencias(noticia.titulo, kw.otros_deportes)
    if otros and not coincidencias(noticia.titulo, kw.futbol):
        return f"otro deporte ({otros[0]})"
    if filtro_feed == "futbol" and not coincidencias(texto, kw.futbol):
        return "no es de fútbol"
    return ""


def tokens(texto: str) -> set[str]:
    return {t for t in normalizar(texto).split() if len(t) > 2 and t not in PALABRAS_VACIAS}


def mismo_hecho(a: str, b: str) -> bool:
    """Heurística para saber si dos titulares hablan del mismo hecho."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False
    comunes = len(ta & tb)
    jaccard = comunes / len(ta | tb)
    if comunes >= 4 or (comunes >= 2 and jaccard >= 0.4):
        return True
    return fuzz.token_sort_ratio(" ".join(sorted(ta)), " ".join(sorted(tb))) >= 75


def agrupar(noticias: list[Noticia]) -> list[Grupo]:
    grupos: list[Grupo] = []
    for n in sorted(
        noticias, key=lambda x: x.publicada or datetime.min.replace(tzinfo=UTC), reverse=True
    ):
        for g in grupos:
            if any(mismo_hecho(n.titulo, otra.titulo) for otra in g.noticias):
                g.noticias.append(n)
                break
        else:
            grupos.append(Grupo([n]))
    return grupos


def puntaje(grupo: Grupo, ahora: datetime | None = None) -> float:
    ahora = ahora or datetime.now(UTC)
    fechas = [n.publicada for n in grupo.noticias if n.publicada]
    horas = (ahora - max(fechas)).total_seconds() / 3600 if fechas else 12
    p = 2.0 * min(len(grupo.medios), 4)
    p += 3.0 if grupo.oficial else 0.0
    p += 1.0 if grupo.region == "chile" else 0.0
    p += max(0.0, 3.0 - horas / 4)  # frescura: hasta 3 puntos en las primeras horas
    return p


def seleccionar(grupos: list[Grupo], cantidad: int, ahora: datetime | None = None) -> list[Grupo]:
    """Elige los mejores grupos, intentando mezclar Chile y Europa."""
    ordenados = sorted(grupos, key=lambda g: puntaje(g, ahora), reverse=True)
    elegidos: list[Grupo] = []
    for region in ("chile", "europa"):
        mejor = next((g for g in ordenados if g.region == region and g not in elegidos), None)
        if mejor and len(elegidos) < cantidad:
            elegidos.append(mejor)
    for g in ordenados:
        if len(elegidos) >= cantidad:
            break
        if g not in elegidos:
            elegidos.append(g)
    return sorted(elegidos, key=lambda g: puntaje(g, ahora), reverse=True)


def ya_cubierto(grupo: Grupo, titulos_procesados: list[str]) -> bool:
    return any(mismo_hecho(n.titulo, t) for n in grupo.noticias for t in titulos_procesados)

"""Análisis de datos ("📊 El dato"): cifras reales de football-data.org para cada noticia.

El código arma los hechos con números de la API (tabla y goleadores); el LLM solo elige y redacta.
Luego se valida que cada número y cada nombre propio del dato esté en esos hechos: si no, se
usa el hecho más relevante tal cual. Nunca se publica una cifra que no venga de la API.
"""

from __future__ import annotations

import re

from rapidfuzz import fuzz

from agent.modelos import Borrador
from agent.sources import espn
from agent.sources.equipos import canonico
from agent.sources.football_data import FootballData
from agent.util import log, normalizar

NOMBRE_COMPETICION = {
    "PL": "la Premier League",
    "PD": "LaLiga",
    "SA": "la Serie A",
    "BL1": "la Bundesliga",
    "FL1": "la Ligue 1",
    "CL": "la Champions",
    "PPL": "la liga portuguesa",
    "DED": "la Eredivisie",
    "ELC": "la Championship",
    "BSA": "el Brasileirão",
    # vía ESPN (football-data gratis no las cubre)
    "CHI": "el Campeonato Nacional",
    "LIB": "la Libertadores",
    "SUD": "la Sudamericana",
}
MAX_EMOJIS = 1  # el título "📊 El dato" ya pone uno
LARGO_MAXIMO = 260


class Datos:
    """Consulta y cachea (por corrida) la tabla y los goleadores de cada competición.

    Europa y Brasil vienen de football-data; Chile, Libertadores y Sudamericana de ESPN.
    """

    def __init__(self, fd: FootballData | None, espn_: espn.ESPN | None = None):
        self.fd = fd
        self.espn = espn_
        self._tablas: dict[str, list[dict]] = {}
        self._goleadores: dict[str, list[dict]] = {}

    def tabla(self, codigo: str) -> list[dict]:
        if codigo in espn.LIGAS:
            if codigo not in self._tablas:
                self._tablas[codigo] = self.espn.tabla(codigo) if self.espn else []
            return self._tablas[codigo]
        if self.fd is None:
            return []
        if codigo not in self._tablas:
            datos = self.fd.get(f"/competitions/{codigo}/standings")
            totales = [s for s in datos.get("standings", []) if s.get("type") == "TOTAL"]
            # Con grupos (varias tablas) las distancias en puntos no tienen sentido: se omite
            self._tablas[codigo] = totales[0].get("table", []) if len(totales) == 1 else []
        return self._tablas[codigo]

    def goleadores(self, codigo: str) -> list[dict]:
        if codigo in espn.LIGAS or self.fd is None:
            return []  # ESPN no entrega goleadores de estas ligas
        if codigo not in self._goleadores:
            datos = self.fd.get(f"/competitions/{codigo}/scorers", {"limit": 20})
            self._goleadores[codigo] = datos.get("scorers", [])
        return self._goleadores[codigo]


# --- búsqueda de equipos y jugadores -----------------------------------------------------
def _puntaje_equipo(nombre: str, equipo: dict) -> int:
    """101 = coincidencia exacta; hasta 100 = parecido."""
    objetivo = canonico(nombre)
    if not objetivo:
        return 0
    sigla = normalizar(equipo.get("tla") or "")
    if len(objetivo) == 3 and objetivo == sigla:
        return 101
    mejor = 0
    for campo in ("name", "shortName"):
        candidato = normalizar(equipo.get(campo) or "")
        if not candidato:
            continue
        if objetivo == candidato:
            return 101
        if len(objetivo) >= 4:
            mejor = max(
                mejor, fuzz.partial_ratio(objetivo, candidato), fuzz.ratio(objetivo, candidato)
            )
    return int(mejor)


def buscar_equipo(nombre: str, tabla: list[dict]) -> dict | None:
    """La fila de la tabla que mejor calza con el nombre (o None si ninguna es clara)."""
    puntajes = sorted(
        ((_puntaje_equipo(nombre, fila.get("team", {})), i) for i, fila in enumerate(tabla)),
        reverse=True,
    )
    if not puntajes or puntajes[0][0] < 85:
        return None
    if len(puntajes) > 1 and puntajes[1][0] == puntajes[0][0]:
        return None  # ambiguo (por ejemplo "Real" entre Real Madrid y Real Sociedad)
    return tabla[puntajes[0][1]]


def buscar_jugador(nombre: str, goleadores: list[dict]) -> tuple[int, dict] | None:
    objetivo = normalizar(nombre).split()
    if not objetivo:
        return None
    for i, g in enumerate(goleadores):
        completo = normalizar((g.get("player") or {}).get("name") or "").split()
        if not completo:
            continue
        if len(objetivo) == 1:
            # un solo nombre: debe ser el apellido exacto
            if objetivo[0] == completo[-1]:
                return i, g
        elif all(t in completo for t in objetivo):
            return i, g
    return None


def _n(cantidad, palabra: str, plural: str | None = None) -> str:
    return f"{cantidad} {palabra}" if cantidad == 1 else f"{cantidad} {plural or palabra + 's'}"


def _de(competicion: str) -> str:
    """'de LaLiga', 'de la Serie A', 'del Campeonato Nacional'."""
    return "del " + competicion[3:] if competicion.startswith("el ") else "de " + competicion


def _nombre(equipo: dict) -> str:
    return equipo.get("shortName") or equipo.get("name") or "?"


# --- hechos ------------------------------------------------------------------------------
def hechos_equipo(fila: dict, tabla: list[dict], competicion: str) -> list[str]:
    nombre = _nombre(fila.get("team", {}))
    pos, pts, pj = fila.get("position"), fila.get("points"), fila.get("playedGames")
    hechos = [
        f"{nombre} es {pos}° {_de(competicion)} con {pts} puntos en {pj} partidos "
        f"({_n(fila.get('won'), 'triunfo')}, {_n(fila.get('draw'), 'empate')} y "
        f"{_n(fila.get('lost'), 'derrota')})."
    ]
    if len(tabla) > 1:
        lider, segundo = tabla[0], tabla[1]
        if pos == 1:
            dif = pts - segundo.get("points", 0)
            escolta = _nombre(segundo.get("team", {}))
            if dif == 0:
                hechos.append(f"{nombre} comparte la punta en puntos con {escolta}.")
            else:
                hechos.append(f"{nombre} le saca {_n(dif, 'punto')} a {escolta}, su escolta.")
        else:
            dif = lider.get("points", 0) - pts
            lider_n = _nombre(lider.get("team", {}))
            if dif == 0:
                hechos.append(f"{nombre} está igualado en puntos con el líder, {lider_n}.")
            else:
                hechos.append(f"{nombre} está a {_n(dif, 'punto')} del líder, {lider_n}.")
    gf, gc = fila.get("goalsFor"), fila.get("goalsAgainst")
    if gf is not None and gf == max(f.get("goalsFor", 0) for f in tabla):
        hechos.append(f"{nombre} tiene el mejor ataque {_de(competicion)}, con {gf} goles.")
    if gc is not None and gc == min(f.get("goalsAgainst", 0) for f in tabla):
        hechos.append(f"{nombre} tiene la mejor defensa {_de(competicion)}: {gc} goles en contra.")
    forma = [x for x in (fila.get("form") or "").split(",") if x]
    if len(forma) >= 3:
        triunfos = forma.count("W")
        hechos.append(f"{nombre} ganó {triunfos} de sus últimos {len(forma)} partidos.")
    return hechos


def hecho_jugador(indice: int, g: dict, goleadores: list[dict], competicion: str) -> str:
    nombre = (g.get("player") or {}).get("name", "?")
    goles = g.get("goals") or 0
    lugar = 1 + sum(1 for x in goleadores if (x.get("goals") or 0) > goles)
    texto = f"{nombre} suma {_n(goles, 'gol', 'goles')} en {competicion}"
    if g.get("playedMatches"):
        texto += f" en {g['playedMatches']} partidos"
    texto += f" y es {lugar}° en la tabla de goleadores"
    if g.get("assists"):
        texto += f", además de {_n(g['assists'], 'asistencia')}"
    return texto + "."


def recolectar(datos: Datos | None, b: Borrador) -> list[str]:
    """Hechos con cifras reales para el borrador (lista vacía si no hay cobertura)."""
    if datos is None:
        return []
    ctx = b.contexto or {}
    codigo = str(ctx.get("competicion") or (b.partido or {}).get("codigo_competicion") or "")
    codigo = codigo.upper()
    if codigo not in NOMBRE_COMPETICION:
        return []
    competicion = NOMBRE_COMPETICION[codigo]
    equipos = list(ctx.get("equipos") or [])
    if b.partido:
        equipos += [b.partido.get("local", ""), b.partido.get("visita", "")]
    hechos: list[str] = []
    try:
        tabla = datos.tabla(codigo)
        vistos = set()
        for nombre in equipos:
            fila = buscar_equipo(str(nombre), tabla) if nombre else None
            if fila and fila["team"].get("id") not in vistos:
                vistos.add(fila["team"].get("id"))
                hechos += hechos_equipo(fila, tabla, competicion)
        jugadores = [str(j) for j in ctx.get("jugadores") or [] if j][:2]
        if jugadores:
            goleadores = datos.goleadores(codigo)
            for j in jugadores:
                encontrado = buscar_jugador(j, goleadores)
                if encontrado:
                    hechos.append(hecho_jugador(*encontrado, goleadores, competicion))
    except Exception as ex:
        log.warning("Datos de %s no disponibles: %s", codigo, type(ex).__name__)
        return []
    return hechos


# --- validación del dato redactado -------------------------------------------------------
_EMOJI = re.compile("[\U0001f300-\U0001faff☀-➿⭐⬆↔-↪]")
_PALABRA = re.compile(r"[A-Za-zÁÉÍÓÚÑÜáéíóúñü][\wÁÉÍÓÚÑÜáéíóúñü'-]*")


def _numeros(texto: str) -> set[str]:
    return set(re.findall(r"\d+", texto))


def validar_dato(dato: str, hechos: list[str], b: Borrador) -> list[str]:
    """Problemas del dato redactado (vacío si se puede publicar)."""
    problemas = []
    base = " ".join(hechos)
    if not dato.strip():
        return ["vacío"]
    if len(dato) > LARGO_MAXIMO:
        problemas.append("demasiado largo")
    sobran = _numeros(dato) - _numeros(base)
    if sobran:
        problemas.append(f"cifras sin respaldo: {', '.join(sorted(sobran))}")
    if len(_EMOJI.findall(dato)) > MAX_EMOJIS:
        problemas.append("demasiados íconos")
    permitidas = set(normalizar(f"{base} {b.titular} {b.bajada} {b.texto}").split())
    for m in _PALABRA.finditer(dato):
        palabra = m.group()
        previo = dato[: m.start()].rstrip()
        inicio_frase = not previo or previo[-1] in ".!?:¡¿" or previo[-1] in "\n"
        nueva = any(t not in permitidas for t in normalizar(palabra).split())
        if palabra[0].isupper() and not inicio_frase and nueva:
            problemas.append(f"nombre sin respaldo: {palabra}")
    return problemas


def dato_de_respaldo(hechos: list[str]) -> str:
    """Si el LLM falla, se usa el hecho principal tal cual (cifras exactas de la API)."""
    return hechos[0] if hechos else ""

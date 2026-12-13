"""Cliente de football-data.org v4 (plan gratis) y contraste de marcadores (regla 3).

Respeta el límite leyendo los headers de respuesta, como pide el autor de la API:
- X-Requests-Available-Minute (con token) o X-Requests-Available (sin token)
- X-RequestCounter-Reset: segundos hasta que se reinicia el contador
"""

from __future__ import annotations

import time
from datetime import date, timedelta

import requests
from rapidfuzz import fuzz

from agent.sources import espn as espn_mod
from agent.sources.equipos import canonico
from agent.util import log, normalizar

BASE = "https://api.football-data.org/v4"
# Competiciones del plan gratis verificadas el 12-dic-2026 con GET /v4/competitions
COMPETICIONES_GRATIS = {
    "PL",
    "PD",
    "SA",
    "BL1",
    "FL1",
    "CL",
    "PPL",
    "DED",
    "ELC",
    "BSA",
    "WC",
    "EC",
}
ESPERA_MAXIMA = 65


class FootballData:
    def __init__(self, token: str, sesion: requests.Session | None = None, dormir=time.sleep):
        self.token = token
        self.sesion = sesion or requests.Session()
        self.dormir = dormir
        self.disponibles: int | None = None
        self.reinicio = 0

    def _leer_headers(self, headers) -> None:
        valor = headers.get("X-Requests-Available-Minute") or headers.get("X-Requests-Available")
        if valor is not None and str(valor).isdigit():
            self.disponibles = int(valor)
        reinicio = headers.get("X-RequestCounter-Reset")
        if reinicio is not None and str(reinicio).isdigit():
            self.reinicio = int(reinicio)

    def get(self, ruta: str, params: dict | None = None) -> dict:
        for intento in range(2):
            if self.disponibles is not None and self.disponibles <= 0:
                espera = min(self.reinicio + 1, ESPERA_MAXIMA)
                log.info("football-data: límite alcanzado, espero %ds", espera)
                self.dormir(espera)
                self.disponibles = None
            headers = {"X-Auth-Token": self.token} if self.token else {}
            r = self.sesion.get(f"{BASE}{ruta}", params=params, headers=headers, timeout=20)
            self._leer_headers(r.headers)
            if r.status_code == 429 and intento == 0:
                self.disponibles = 0
                continue
            r.raise_for_status()
            return r.json()
        raise RuntimeError("football-data: límite de consultas")

    def partidos(self, competicion: str, desde: date, hasta: date) -> list[dict]:
        datos = self.get(
            "/matches",
            {
                "competitions": competicion,
                "dateFrom": desde.isoformat(),
                "dateTo": hasta.isoformat(),
            },
        )
        return datos.get("matches", [])


def _coincide_equipo(nombre: str, equipo: dict) -> bool:
    objetivo = canonico(nombre)
    if not objetivo:
        return False
    for campo in ("name", "shortName", "tla"):
        candidato = normalizar(equipo.get(campo) or "")
        if not candidato:
            continue
        if objetivo == candidato or fuzz.partial_ratio(objetivo, candidato) >= 85:
            return True
    return False


def contrastar(
    partido: dict | None,
    fd: FootballData | None,
    hoy: date | None = None,
    espn: espn_mod.ESPN | None = None,
) -> tuple[str, str]:
    """Compara el marcador redactado con football-data.

    Devuelve (resultado, detalle) con resultado:
      "sin_cifras"       la noticia no menciona un marcador
      "ok"               el marcador coincide
      "no_cuadra"        el marcador no coincide -> no se publica
      "no_contrastable"  competición fuera del plan gratis, sin token o partido no encontrado
                         -> va siempre a Telegram con aviso
    """
    if not partido or partido.get("goles_local") is None or partido.get("goles_visita") is None:
        return "sin_cifras", ""
    codigo = (partido.get("codigo_competicion") or "").upper()
    if codigo in espn_mod.LIGAS:
        if espn is None:
            return "no_contrastable", "ESPN no disponible"
        fuente = "ESPN"
        buscar = espn.partidos
    elif codigo in COMPETICIONES_GRATIS:
        if fd is None or not fd.token:
            return "no_contrastable", "sin token de football-data"
        fuente = "football-data"
        buscar = fd.partidos
    else:
        return "no_contrastable", "competición sin cobertura de datos (gratis)"

    hoy = hoy or date.today()
    try:
        referencia = date.fromisoformat(partido["fecha"]) if partido.get("fecha") else hoy
    except ValueError:
        referencia = hoy
    try:
        partidos = buscar(
            codigo,
            referencia - timedelta(days=4),
            min(referencia + timedelta(days=1), hoy + timedelta(days=1)),
        )
    except Exception as ex:
        log.warning("%s falló: %s", fuente, type(ex).__name__)
        return "no_contrastable", f"{fuente} no respondió"

    local, visita = partido.get("local", ""), partido.get("visita", "")
    gl, gv = int(partido["goles_local"]), int(partido["goles_visita"])
    for m in partidos:
        casa, fuera = m.get("homeTeam", {}), m.get("awayTeam", {})
        directo = _coincide_equipo(local, casa) and _coincide_equipo(visita, fuera)
        invertido = _coincide_equipo(local, fuera) and _coincide_equipo(visita, casa)
        if not (directo or invertido):
            continue
        if m.get("status") != "FINISHED":
            return "no_contrastable", f"partido en estado {m.get('status')}"
        ft = (m.get("score") or {}).get("fullTime") or {}
        real = (ft.get("home"), ft.get("away"))
        esperado = (gl, gv) if directo else (gv, gl)
        nombre = f"{casa.get('shortName') or casa.get('name')} {real[0]}-{real[1]} {fuera.get('shortName') or fuera.get('name')}"
        if real == esperado:
            return "ok", nombre
        return "no_cuadra", f"{fuente} dice {nombre}"
    return "no_contrastable", f"partido no encontrado en {fuente}"

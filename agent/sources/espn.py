"""Datos públicos de ESPN para lo que football-data.org gratis no cubre.

Cubre la liga chilena, la Libertadores y la Sudamericana con la temporada en curso (verificado el
13-dic-2026). No pide clave. No es una API oficial ni documentada: puede cambiar sin aviso, así que
todo error se trata como "sin datos" y el borrador sigue su curso.

Devuelve tablas y partidos con la misma forma que football-data (position, team, points...,
homeTeam, awayTeam, score.fullTime), para reutilizar la lógica de datos y de contraste.
"""

from __future__ import annotations

from datetime import date, timedelta

import requests

BASE = "https://site.api.espn.com/apis"
LIGAS = {"CHI": "chi.1", "LIB": "conmebol.libertadores", "SUD": "conmebol.sudamericana"}
TERMINADO = {"STATUS_FULL_TIME", "STATUS_FINAL", "STATUS_FINAL_AET", "STATUS_FINAL_PEN"}
MAX_DIAS = 7  # el marcador se busca día por día (ESPN no acepta rangos en estas ligas)


def _equipo(t: dict) -> dict:
    return {
        "id": t.get("id"),
        "name": t.get("displayName") or t.get("name") or "",
        "shortName": t.get("shortDisplayName") or "",
        "tla": t.get("abbreviation") or "",
    }


def _entero(valor) -> int | None:
    try:
        return int(float(str(valor).lstrip("+")))
    except (TypeError, ValueError):
        return None


class ESPN:
    def __init__(self, sesion: requests.Session | None = None):
        self.sesion = sesion or requests.Session()
        self._dias: dict[tuple[str, date], list[dict]] = {}

    def _get(self, ruta: str, params: dict | None = None) -> dict:
        r = self.sesion.get(
            f"{BASE}{ruta}",
            params=params,
            timeout=20,
            headers={"User-Agent": "faltatactica-agente"},
        )
        r.raise_for_status()
        return r.json()

    def tabla(self, codigo: str) -> list[dict]:
        """Tabla general en formato football-data. Vacía si hay grupos (Libertadores, etc.)."""
        datos = self._get(f"/v2/sports/soccer/{LIGAS[codigo]}/standings")
        hijos = datos.get("children") or []
        if len(hijos) != 1:
            return []
        filas = []
        for e in hijos[0].get("standings", {}).get("entries", []):
            s = {x.get("name"): x.get("value", x.get("displayValue")) for x in e.get("stats", [])}
            filas.append(
                {
                    "position": _entero(s.get("rank")),
                    "team": _equipo(e.get("team", {})),
                    "playedGames": _entero(s.get("gamesPlayed")),
                    "won": _entero(s.get("wins")),
                    "draw": _entero(s.get("ties")),
                    "lost": _entero(s.get("losses")),
                    "points": _entero(s.get("points")),
                    "goalsFor": _entero(s.get("pointsFor")),
                    "goalsAgainst": _entero(s.get("pointsAgainst")),
                    "form": None,
                }
            )
        if any(f["position"] is None or f["points"] is None for f in filas):
            return []  # formato inesperado: mejor sin datos que con datos dudosos
        return sorted(filas, key=lambda f: f["position"])

    def _dia(self, codigo: str, dia: date) -> list[dict]:
        clave = (codigo, dia)
        if clave not in self._dias:
            datos = self._get(
                f"/site/v2/sports/soccer/{LIGAS[codigo]}/scoreboard",
                {"dates": dia.strftime("%Y%m%d")},
            )
            partidos = []
            for ev in datos.get("events", []):
                comp = (ev.get("competitions") or [{}])[0]
                lados = {c.get("homeAway"): c for c in comp.get("competitors", [])}
                if "home" not in lados or "away" not in lados:
                    continue
                estado = (ev.get("status") or {}).get("type") or {}
                partidos.append(
                    {
                        "utcDate": ev.get("date"),
                        "status": "FINISHED"
                        if estado.get("name") in TERMINADO
                        else estado.get("name"),
                        "homeTeam": _equipo(lados["home"].get("team", {})),
                        "awayTeam": _equipo(lados["away"].get("team", {})),
                        "score": {
                            "fullTime": {
                                "home": _entero(lados["home"].get("score")),
                                "away": _entero(lados["away"].get("score")),
                            }
                        },
                    }
                )
            self._dias[clave] = partidos
        return self._dias[clave]

    def partidos(self, codigo: str, desde: date, hasta: date) -> list[dict]:
        dias = [desde + timedelta(days=i) for i in range((hasta - desde).days + 1)][:MAX_DIAS]
        return [p for d in reversed(dias) for p in self._dia(codigo, d)]

"""Análisis de datos: hechos desde football-data y validación del dato redactado."""

from agent.datos import (
    Datos,
    buscar_equipo,
    buscar_jugador,
    dato_de_respaldo,
    recolectar,
    validar_dato,
)
from agent.modelos import Borrador


def _fila(pos, id_, nombre, corto, pts, pj, g, e, p, gf, gc, forma=None):
    return {
        "position": pos,
        "team": {"id": id_, "name": nombre, "shortName": corto, "tla": corto[:3].upper()},
        "playedGames": pj,
        "form": forma,
        "won": g,
        "draw": e,
        "lost": p,
        "points": pts,
        "goalsFor": gf,
        "goalsAgainst": gc,
        "goalDifference": gf - gc,
    }


TABLA = [
    _fila(1, 81, "FC Barcelona", "Barça", 40, 16, 13, 1, 2, 45, 15, "W,W,D,W,W"),
    _fila(2, 86, "Real Madrid CF", "Real Madrid", 29, 16, 9, 2, 5, 30, 12),
    _fila(3, 92, "Real Sociedad de Fútbol", "Real Sociedad", 27, 16, 8, 3, 5, 25, 20),
    _fila(20, 99, "Málaga CF", "Málaga", 9, 16, 2, 3, 11, 10, 33),
]
GOLEADORES = [
    {
        "player": {"name": "Robert Lewandowski"},
        "team": {"id": 81},
        "goals": 14,
        "assists": 3,
        "playedMatches": 15,
    },
    {
        "player": {"name": "Fermín López"},
        "team": {"id": 81},
        "goals": 8,
        "assists": None,
        "playedMatches": 14,
    },
]


class FalsoFD:
    def __init__(self):
        self.consultas = []

    def get(self, ruta, params=None):
        self.consultas.append(ruta)
        if ruta.endswith("/standings"):
            return {
                "standings": [
                    {"type": "TOTAL", "table": TABLA},
                    {"type": "HOME", "table": TABLA},
                ]
            }
        return {"scorers": GOLEADORES}


def _borrador(**kw):
    base = dict(
        id_grupo="g1",
        titular="Barcelona golea al Málaga y saca ventaja en la punta",
        bajada="Seis a cero en La Rosaleda.",
        texto="El Barcelona goleó 6-0 al Málaga con doblete de Fermín López.",
        hashtags=[],
        categoria="EUROPA",
        es_rumor=False,
        tema_sensible=False,
    )
    base.update(kw)
    return Borrador(**base)


def test_buscar_equipo_y_ambiguedad():
    assert buscar_equipo("Barcelona", TABLA)["position"] == 1
    assert buscar_equipo("Málaga", TABLA)["position"] == 20
    assert buscar_equipo("Real", TABLA) is None  # Real Madrid o Real Sociedad: ambiguo
    assert buscar_equipo("Colo-Colo", TABLA) is None


def test_buscar_jugador():
    assert buscar_jugador("Fermín López", GOLEADORES)[0] == 1
    assert buscar_jugador("Lewandowski", GOLEADORES)[0] == 0
    assert buscar_jugador("López", GOLEADORES)[0] == 1
    assert buscar_jugador("Gabriel Jesus", GOLEADORES) is None


def test_recolectar_hechos_y_cache():
    fd = FalsoFD()
    datos = Datos(fd)
    b = _borrador(
        contexto={"competicion": "PD", "equipos": ["Barcelona"], "jugadores": ["Fermín López"]},
        partido={"local": "Málaga", "visita": "Barcelona", "codigo_competicion": "PD"},
    )
    hechos = recolectar(datos, b)
    texto = " ".join(hechos)
    assert "Barça es 1° de LaLiga con 40 puntos en 16 partidos" in texto
    assert "le saca 11 puntos a Real Madrid" in texto
    assert "mejor ataque de LaLiga, con 45 goles" in texto
    assert "ganó 4 de sus últimos 5 partidos" in texto
    assert "Málaga es 20° de LaLiga" in texto
    assert "está a 31 puntos del líder" in texto
    assert "Fermín López suma 8 goles en LaLiga en 14 partidos y es 2°" in texto
    recolectar(datos, b)
    assert fd.consultas.count("/competitions/PD/standings") == 1  # caché por corrida


def test_recolectar_sin_cobertura():
    datos = Datos(FalsoFD())
    assert recolectar(datos, _borrador(contexto={"competicion": "OTRA"})) == []
    assert recolectar(None, _borrador(contexto={"competicion": "PD"})) == []


def test_recolectar_falla_api_no_rompe():
    class Roto:
        def get(self, *a, **k):
            raise RuntimeError("403")

    b = _borrador(contexto={"competicion": "PD", "equipos": ["Barcelona"]})
    assert recolectar(Datos(Roto()), b) == []


def test_validar_dato():
    b = _borrador()
    hechos = [
        "Barça es 1° de LaLiga con 40 puntos en 16 partidos (13 triunfos, 1 empate y 2 derrotas).",
        "Barça le saca 11 puntos a Real Madrid, su escolta.",
    ]
    assert validar_dato("🔥 El Barça manda: 11 puntos sobre el Real Madrid.", hechos, b) == []
    assert "cifras sin respaldo: 12" in validar_dato("Le saca 12 puntos al Madrid.", hechos, b)
    assert any(
        "nombre sin respaldo" in p for p in validar_dato("Igual que el Atlético.", hechos, b)
    )
    assert "demasiados íconos" in validar_dato("🔥🎯 Son 11 puntos.", hechos, b)
    assert validar_dato("", hechos, b) == ["vacío"]
    assert dato_de_respaldo(hechos) == hechos[0]


# --- ESPN (liga chilena, Libertadores, Sudamericana) ---
class _Resp:
    def __init__(self, datos):
        self.datos = datos

    def raise_for_status(self):
        pass

    def json(self):
        return self.datos


def _stat(nombre, valor):
    return {"name": nombre, "value": float(valor), "displayValue": str(valor)}


def _entrada(rank, id_, nombre, corto, sigla, pj, g, e, p, pts, gf, gc):
    return {
        "team": {
            "id": id_,
            "displayName": nombre,
            "shortDisplayName": corto,
            "abbreviation": sigla,
        },
        "stats": [
            _stat("rank", rank),
            _stat("gamesPlayed", pj),
            _stat("wins", g),
            _stat("ties", e),
            _stat("losses", p),
            _stat("points", pts),
            _stat("pointsFor", gf),
            _stat("pointsAgainst", gc),
        ],
    }


class FalsaSesionESPN:
    def __init__(self):
        self.urls = []

    def get(self, url, params=None, **_):
        self.urls.append((url, (params or {}).get("dates")))
        if url.endswith("/standings"):
            entradas = [
                _entrada(
                    2, "2", "Universidad de Chile", "U de Chile", "UCH", 30, 18, 6, 6, 60, 50, 30
                ),
                _entrada(1, "1", "Colo Colo", "Colo Colo", "COL", 30, 20, 5, 5, 65, 64, 33),
                _entrada(
                    3, "3", "Universidad Católica", "U Católica", "CDUC", 30, 17, 5, 8, 56, 48, 35
                ),
            ]
            return _Resp({"children": [{"standings": {"entries": entradas}}]})
        if (params or {}).get("dates") == "20261206":
            ev = {
                "date": "2026-12-06T21:00Z",
                "status": {"type": {"name": "STATUS_FULL_TIME"}},
                "competitions": [
                    {
                        "competitors": [
                            {
                                "homeAway": "home",
                                "score": "1",
                                "team": {
                                    "id": "9",
                                    "displayName": "Cobresal",
                                    "abbreviation": "COB",
                                },
                            },
                            {
                                "homeAway": "away",
                                "score": "0",
                                "team": {
                                    "id": "1",
                                    "displayName": "Colo Colo",
                                    "abbreviation": "COL",
                                },
                            },
                        ]
                    }
                ],
            }
            return _Resp({"events": [ev]})
        return _Resp({"events": []})


def test_espn_tabla_ordenada_y_apodos():
    from agent.sources.espn import ESPN

    datos = Datos(None, ESPN(FalsaSesionESPN()))
    b = _borrador(contexto={"competicion": "CHI", "equipos": ["la U"], "jugadores": ["X Y"]})
    hechos = recolectar(datos, b)
    assert hechos[0].startswith("U de Chile es 2° del Campeonato Nacional con 60 puntos")
    assert "está a 5 puntos del líder, Colo Colo" in hechos[1]


def test_espn_contraste_marcador_chileno():
    from datetime import date

    from agent.sources.espn import ESPN
    from agent.sources.football_data import contrastar

    espn = ESPN(FalsaSesionESPN())
    p = {
        "local": "Cobresal",
        "visita": "Colo-Colo",
        "goles_local": 1,
        "goles_visita": 0,
        "codigo_competicion": "CHI",
        "fecha": "2026-12-06",
    }
    hoy = date(2026, 12, 13)
    assert contrastar(p, None, hoy, espn=espn)[0] == "ok"
    assert contrastar({**p, "goles_visita": 2}, None, hoy, espn=espn)[0] == "no_cuadra"
    assert contrastar(p, None, hoy)[0] == "no_contrastable"  # sin ESPN
    assert contrastar({**p, "codigo_competicion": "OTRA"}, None, hoy, espn=espn)[0] == (
        "no_contrastable"
    )


def test_espn_con_grupos_no_entrega_tabla():
    from agent.sources.espn import ESPN

    class ConGrupos(FalsaSesionESPN):
        def get(self, url, params=None, **_):
            return _Resp({"children": [{"standings": {"entries": []}}] * 2})

    assert ESPN(ConGrupos()).tabla("LIB") == []

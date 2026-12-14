"""Paso 3 (redactar) y segunda pasada del paso 4 (revisar contra la fuente).

Ambas tareas agrupan todos los grupos de la corrida en una sola llamada al LLM.
"""

from __future__ import annotations

import json

from agent.llm import CadenaLLM
from agent.llm.prompts import SISTEMA_DATO, SISTEMA_REDACCION, SISTEMA_REVISION
from agent.modelos import Borrador, Grupo
from agent.util import limitar_emojis, sin_emojis

MAX_ICONOS_TEXTO = 3


def _fuentes(grupo: Grupo) -> list[dict]:
    salida = []
    for n in grupo.noticias[:5]:
        fuente = {"medio": n.medio, "titulo": n.titulo, "resumen": n.resumen[:800]}
        if n.cuerpo:
            fuente["articulo"] = n.cuerpo
        salida.append(fuente)
    return salida


def entrada_redaccion(grupos: dict[str, Grupo]) -> str:
    datos = [
        {
            "id": gid,
            "confirmado": g.confirmada,
            "fuente_oficial": g.oficial,
            "medios": g.medios,
            "fuentes": _fuentes(g),
        }
        for gid, g in grupos.items()
    ]
    return json.dumps({"grupos": datos}, ensure_ascii=False)


def _texto(valor, largo: int) -> str:
    return str(valor or "").strip()[:largo]


def _hashtags(valor) -> list[str]:
    if not isinstance(valor, list):
        return []
    limpios = []
    for h in valor:
        h = "#" + str(h).strip().lstrip("#").replace(" ", "")
        if len(h) > 2 and h.lower() not in (x.lower() for x in limpios):
            limpios.append(h)
    return limpios


def _destacar(valor) -> list[str]:
    if isinstance(valor, str):
        valor = [valor]
    if not isinstance(valor, list):
        return []
    return [str(v).strip()[:40] for v in valor if str(v).strip()][:2]


def _contexto(valor) -> dict:
    if not isinstance(valor, dict):
        return {}

    def lista(clave):
        v = valor.get(clave)
        return [str(x).strip()[:60] for x in v if str(x).strip()][:2] if isinstance(v, list) else []

    return {
        "competicion": _texto(valor.get("competicion"), 10).upper(),
        "equipos": lista("equipos"),
        "jugadores": lista("jugadores"),
    }


def _partido(valor) -> dict | None:
    if not isinstance(valor, dict):
        return None
    try:
        if valor.get("goles_local") is None or valor.get("goles_visita") is None:
            return None
        valor["goles_local"] = int(valor["goles_local"])
        valor["goles_visita"] = int(valor["goles_visita"])
    except (TypeError, ValueError):
        return None
    return valor


def redactar(llm: CadenaLLM, grupos: dict[str, Grupo]) -> dict[str, Borrador]:
    respuesta = llm.json(SISTEMA_REDACCION, entrada_redaccion(grupos))
    borradores: dict[str, Borrador] = {}
    for item in respuesta.get("borradores", []):
        gid = str(item.get("id", ""))
        if gid not in grupos or not item.get("titular") or not item.get("texto"):
            continue
        borradores[gid] = Borrador(
            id_grupo=gid,
            # la tarjeta no dibuja emojis: titular y bajada van sin íconos
            titular=sin_emojis(_texto(item.get("titular"), 120)).rstrip("."),
            bajada=sin_emojis(_texto(item.get("bajada"), 300)),
            texto=limitar_emojis(_texto(item.get("texto"), 1800), MAX_ICONOS_TEXTO),
            hashtags=_hashtags(item.get("hashtags")),
            categoria=_texto(item.get("categoria"), 20).upper() or "NOTICIA",
            es_rumor=bool(item.get("es_rumor")),
            tema_sensible=bool(item.get("tema_sensible")),
            partido=_partido(item.get("partido")),
            destacar=_destacar(item.get("destacar")),
            contexto=_contexto(item.get("contexto")),
            descartar=_texto(item.get("descartar"), 20).lower(),
        )
    return borradores


def revisar(
    llm: CadenaLLM, grupos: dict[str, Grupo], borradores: dict[str, Borrador]
) -> dict[str, tuple[bool, list[str]]]:
    """Segunda pasada (regla 4). Devuelve {id: (ok, problemas)}; lo que falte cuenta como no ok."""
    casos = [
        {
            "id": gid,
            "fuentes": _fuentes(grupos[gid]),
            "post": {"titular": b.titular, "bajada": b.bajada, "texto": b.texto},
        }
        for gid, b in borradores.items()
    ]
    respuesta = llm.json(SISTEMA_REVISION, json.dumps({"casos": casos}, ensure_ascii=False))
    resultados: dict[str, tuple[bool, list[str]]] = {
        gid: (False, ["la revisión no devolvió resultado"]) for gid in borradores
    }
    for item in respuesta.get("resultados", []):
        gid = str(item.get("id", ""))
        if gid in resultados:
            problemas = [str(p) for p in item.get("problemas") or []]
            resultados[gid] = (item.get("ok") is True and not problemas, problemas)
    return resultados


def redactar_datos(
    llm: CadenaLLM, borradores: dict[str, Borrador], hechos: dict[str, list[str]]
) -> dict[str, str]:
    """Una llamada para todos: redacta "El dato" a partir de los hechos con cifras reales."""
    casos = [
        {"id": gid, "titular": borradores[gid].titular, "hechos": h}
        for gid, h in hechos.items()
        if h
    ]
    if not casos:
        return {}
    respuesta = llm.json(SISTEMA_DATO, json.dumps({"casos_dato": casos}, ensure_ascii=False))
    return {
        str(item.get("id", "")): _texto(item.get("dato"), 400)
        for item in respuesta.get("datos", [])
        if str(item.get("id", "")) in hechos
    }

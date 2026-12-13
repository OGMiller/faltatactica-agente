"""Apodos frecuentes en la prensa chilena -> nombre del club, para buscar datos y marcadores."""

from agent.util import normalizar

ALIAS = {
    "la u": "universidad de chile",
    "u de chile": "universidad de chile",
    "los azules": "universidad de chile",
    "romanticos viajeros": "universidad de chile",
    "cacique": "colo colo",
    "el cacique": "colo colo",
    "albos": "colo colo",
    "los albos": "colo colo",
    "uc": "universidad catolica",
    "la uc": "universidad catolica",
    "u catolica": "universidad catolica",
    "cruzados": "universidad catolica",
    "los cruzados": "universidad catolica",
    "u de concepcion": "universidad de concepcion",
    "udec": "universidad de concepcion",
    "wanderers": "santiago wanderers",
    "la calera": "union la calera",
    "cementeros": "union la calera",
    "acereros": "huachipato",
    "loinos": "cobreloa",
    "celeste": "o higgins",
    "pirata": "coquimbo unido",
    "piratas": "coquimbo unido",
    "dragones celestes": "iquique",
}


def canonico(nombre: str) -> str:
    """Nombre normalizado, reemplazando el apodo por el nombre del club si corresponde."""
    clave = " ".join(normalizar(nombre).split())
    return ALIAS.get(clave, clave)

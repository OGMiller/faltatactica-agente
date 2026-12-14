"""Estructuras de datos del agente."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from agent.util import clave_medio


@dataclass
class Noticia:
    id: str  # hash de la URL
    titulo: str
    url: str
    resumen: str
    medio: str
    feed: str
    region: str  # "chile" | "europa"
    publicada: datetime | None = None
    oficial: bool = False
    curada: bool = True  # False: medio que solo llegó vía Google News (fuera de la lista)
    cuerpo: str = ""  # texto del artículo (agent/articulo.py); vacío si no se pudo leer


@dataclass
class Grupo:
    """Varias noticias de distintos medios sobre el mismo hecho."""

    noticias: list[Noticia] = field(default_factory=list)

    @property
    def principal(self) -> Noticia:
        # La más completa: oficial primero, luego la de resumen más largo
        return max(self.noticias, key=lambda n: (n.oficial, len(n.resumen)))

    @property
    def medios(self) -> list[str]:
        """Medios distintos (un mismo medio con dos nombres cuenta una vez)."""
        vistos: dict[str, str] = {}
        for n in self.noticias:
            vistos.setdefault(clave_medio(n.medio), n.medio)
        return list(vistos.values())

    @property
    def oficial(self) -> bool:
        return any(n.oficial for n in self.noticias)

    @property
    def confirmada(self) -> bool:
        """Regla 1: fuente oficial, o al menos 2 medios distintos con uno de la lista curada."""
        return self.oficial or (len(self.medios) >= 2 and any(n.curada for n in self.noticias))

    @property
    def region(self) -> str:
        return "chile" if any(n.region == "chile" for n in self.noticias) else "europa"

    @property
    def ids(self) -> list[str]:
        return [n.id for n in self.noticias]


@dataclass
class Borrador:
    id_grupo: str
    titular: str
    bajada: str
    texto: str
    hashtags: list[str]
    categoria: str
    es_rumor: bool
    tema_sensible: bool
    partido: dict | None = None
    destacar: list[str] = field(default_factory=list)
    contexto: dict = field(default_factory=dict)  # competición, equipos y jugadores (para datos)
    dato: str = ""  # sección "📊 El dato" (cifras de football-data)
    descartar: str = ""  # "sin_hechos" | "fuera_de_nicho" (lo decide la IA al redactar)

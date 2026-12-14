"""Los 5 estilos de tarjeta: uno por tipo de noticia (decisión de Matías, 13-dic-2026).

Todos son diseño propio: tipografía, bloques de color, grano y semitono. Sin escudos.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Estilo:
    nombre: str
    fondo: str  # color de fondo principal
    tinta: str  # color del titular
    texto: str  # color de la bajada
    marcador: str  # resaltado detrás de las palabras destacadas
    tinta_marcador: str  # texto sobre el marcador
    sticker: str  # fondo de la etiqueta de categoría
    tinta_sticker: str
    cinta: str  # cinta inferior (ticker)
    tinta_cinta: str
    fondo_palabra: str  # palabra gigante de fondo (contorno)
    semitono: str  # puntos de semitono
    panel: str | None = None  # bloque inferior de otro color (estilo "bloque")
    grano: float = 0.10
    contorno_alterno: bool = False  # líneas del titular alternando relleno y contorno
    # Foto (Wikimedia Commons, regla 6): duotono de sombra a luz y color del marco
    foto_oscuro: str = "#111111"
    foto_claro: str = "#EFEBE2"
    marco: str = "#111111"
    adorno: str | None = None  # "radar" (ondas de rumor) o "estrella" (la Roja)


ESTILOS = {
    "zine": Estilo(
        nombre="Zine",
        fondo="#EFEBE2",
        tinta="#111111",
        texto="#2A2A2A",
        marcador="#FF4D2E",
        tinta_marcador="#111111",
        sticker="#1F3BFF",
        tinta_sticker="#FFFFFF",
        cinta="#111111",
        tinta_cinta="#EFEBE2",
        fondo_palabra="#11111118",
        semitono="#11111130",
        grano=0.16,
        foto_oscuro="#141414",
        foto_claro="#F2EEE4",
        marco="#111111",
    ),
    "bloque": Estilo(
        nombre="Bloque",
        fondo="#2F45FF",
        tinta="#FFFFFF",
        texto="#E9E9EE",
        marcador="#FFE14D",
        tinta_marcador="#0E0E10",
        sticker="#FF5FA2",
        tinta_sticker="#0E0E10",
        cinta="#FFE14D",
        tinta_cinta="#0E0E10",
        fondo_palabra="#FFFFFF2E",
        semitono="#FFFFFF38",
        panel="#0E0E10",
        grano=0.10,
        foto_oscuro="#0E0E10",
        foto_claro="#FFE14D",
        marco="#FFFFFF",
    ),
    "acida": Estilo(
        nombre="Ácida",
        fondo="#0B0B0C",
        tinta="#F4F4F0",
        texto="#BDBDB6",
        marcador="#C8FF2E",
        tinta_marcador="#0B0B0C",
        sticker="#0B0B0C",
        tinta_sticker="#C8FF2E",
        cinta="#C8FF2E",
        tinta_cinta="#0B0B0C",
        fondo_palabra="#C8FF2E22",
        semitono="#C8FF2E50",
        grano=0.12,
        contorno_alterno=True,
        foto_oscuro="#0B0B0C",
        foto_claro="#C8FF2E",
        marco="#C8FF2E",
    ),
    "radar": Estilo(
        nombre="Radar",
        fondo="#16131F",
        tinta="#EEEAFF",
        texto="#B9B3CF",
        marcador="#B69CFF",
        tinta_marcador="#16131F",
        sticker="#16131F",
        tinta_sticker="#B69CFF",
        cinta="#B69CFF",
        tinta_cinta="#16131F",
        fondo_palabra="#B69CFF26",
        semitono="#B69CFF40",
        grano=0.12,
        foto_oscuro="#16131F",
        foto_claro="#CDBBFF",
        marco="#B69CFF",
        adorno="radar",
    ),
    "roja": Estilo(
        nombre="Roja",
        fondo="#D3121B",
        tinta="#FFFFFF",
        texto="#FFE9E7",
        marcador="#0B2F8C",
        tinta_marcador="#FFFFFF",
        sticker="#FFFFFF",
        tinta_sticker="#D3121B",
        cinta="#0B2F8C",
        tinta_cinta="#FFFFFF",
        fondo_palabra="#FFFFFF2E",
        semitono="#FFFFFF33",
        grano=0.11,
        foto_oscuro="#0B2F8C",
        foto_claro="#FFFFFF",
        marco="#FFFFFF",
        adorno="estrella",
    ),
}

# Un estilo por tipo de noticia. El rumor manda sobre la categoría.
ESTILO_POR_CATEGORIA = {
    "MERCADO": "bloque",
    "CHILE": "zine",
    "LA ROJA": "roja",
    "CHILENOS AFUERA": "roja",
    "EUROPA": "acida",
    "CHAMPIONS": "acida",
}

# Compatibilidad: el resto del código habla de "paletas"
PALETAS = ESTILOS


def estilo_para(categoria: str, es_rumor: bool = False) -> str:
    """Estilo según el tipo de noticia; las noticias sin categoría conocida van en Zine."""
    if es_rumor:
        return "radar"
    return ESTILO_POR_CATEGORIA.get((categoria or "").upper().strip(), "zine")

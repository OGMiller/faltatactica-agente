"""Las 3 paletas propuestas. Matías elige una al ver los borradores de la Fase 1."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Paleta:
    nombre: str
    fondo: str
    fondo2: str  # degradado inferior
    lineas: str  # líneas de cancha (decoración)
    acento: str
    texto: str
    texto_suave: str
    chip_texto: str


PALETAS = {
    "roja": Paleta(
        nombre="La Roja",
        fondo="#14193A",
        fondo2="#0A0D22",
        lineas="#262D5C",
        acento="#E0322A",
        texto="#FFFFFF",
        texto_suave="#B9BEDB",
        chip_texto="#FFFFFF",
    ),
    "pizarra": Paleta(
        nombre="Pizarra",
        fondo="#11402F",
        fondo2="#0A2A1F",
        lineas="#22644B",
        acento="#F2C14E",
        texto="#F5F1E6",
        texto_suave="#BFD3C6",
        chip_texto="#11402F",
    ),
    "noche": Paleta(
        nombre="Noche",
        fondo="#121216",
        fondo2="#050506",
        lineas="#24242C",
        acento="#C6FF1A",
        texto="#F5F5F5",
        texto_suave="#A8A8B3",
        chip_texto="#121216",
    ),
}


def paleta_para(indice: int) -> str:
    """Fase 1: rota las paletas para que Matías vea las tres en los borradores."""
    claves = list(PALETAS)
    return claves[indice % len(claves)]

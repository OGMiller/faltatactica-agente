"""Paso 4: reglas editoriales (sección 7 del CLAUDE.md).

Resultado:
- motivos: si hay alguno, el borrador se descarta (se registra el motivo).
- avisos: el borrador puede seguir, pero nunca se publicará en automático (va a Telegram).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz

from agent.filter import PALABRAS_VACIAS, Palabras, coincidencias
from agent.modelos import Borrador, Grupo
from agent.util import normalizar

MAX_HASHTAGS = 5
MAX_PALABRAS_CITA = 30  # cita textual breve (Ley 17.336, art. 71 B)
CITA = re.compile(r"[“\"«]([^”\"»]{8,400})[”\"»]")
LARGO_COPIA = 10  # palabras seguidas idénticas a la fuente...
MIN_PALABRAS_PROPIAS = 4  # ...de las cuales al menos 4 son redacción (no nombres ni "de", "la")
SIMILITUD_TITULAR = 85


@dataclass
class Resultado:
    motivos: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.motivos


def _ngramas(texto: str, n: int) -> set[tuple[str, ...]]:
    palabras = normalizar(texto).split()
    return {tuple(palabras[i : i + n]) for i in range(len(palabras) - n + 1)}


def _nombres_propios(textos: list[str]) -> set[str]:
    """Palabras que aparecen con mayúscula inicial (equipos, jugadores, torneos)."""
    nombres = set()
    for t in textos:
        for palabra in re.findall(r"\b[A-ZÁÉÍÓÚÑ][\wáéíóúñü]*", t or ""):
            nombres.update(normalizar(palabra).split())
    return nombres


def copia_textual(redactado: str, fuentes: list[str], n: int = LARGO_COPIA) -> str:
    """Devuelve el fragmento copiado de la fuente, o '' si no hay copia.

    Una frase hecha casi solo de nombres ("la final de la Copa Chile entre Colo Colo y la U")
    no es copia: hace falta que al menos 4 de las palabras repetidas sean de redacción.
    """
    nombres = _nombres_propios([redactado, *fuentes])
    propios = _ngramas(redactado, n)
    for f in fuentes:
        if not f:
            continue
        for ngrama in propios & _ngramas(f, n):
            redaccion = [p for p in ngrama if p not in PALABRAS_VACIAS and p not in nombres]
            if len(redaccion) >= MIN_PALABRAS_PROPIAS:
                return " ".join(ngrama)
    return ""


def _plano(texto: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9ñ]+", " ", normalizar(texto)).split())


def revisar_citas(redactado: str, fuentes: list[str]) -> list[str]:
    """Las citas entre comillas deben ser breves y aparecer tal cual en alguna fuente."""
    problemas = []
    todo = " ".join(_plano(f) for f in fuentes)
    for cita in CITA.findall(redactado):
        if len(cita.split()) > MAX_PALABRAS_CITA:
            problemas.append(f"cita de más de {MAX_PALABRAS_CITA} palabras")
        elif _plano(cita) not in todo:
            problemas.append(f"cita que no aparece textual en la fuente: «{cita[:60]}»")
    return problemas


def titular_copiado(titular: str, titulos_fuente: list[str]) -> bool:
    t = normalizar(titular)
    return any(fuzz.ratio(t, normalizar(f)) >= SIMILITUD_TITULAR for f in titulos_fuente)


def filtrar_hashtags(hashtags: list[str], recientes: list[str]) -> list[str]:
    """Quita los hashtags usados en posts recientes y deja como máximo 5."""
    usados = {h.lower() for h in recientes}
    return [h for h in hashtags if h.lower() not in usados][:MAX_HASHTAGS]


def validar(
    borrador: Borrador,
    grupo: Grupo,
    kw: Palabras,
    revision: tuple[bool, list[str]],
    cifras: tuple[str, str],
) -> Resultado:
    res = Resultado()
    redactado = f"{borrador.titular} {borrador.bajada} {borrador.texto}"
    if borrador.descartar in ("sin_hechos", "fuera_de_nicho"):
        motivo = {
            "sin_hechos": "nota sin hechos concretos (solo pregunta, previa o relleno)",
            "fuera_de_nicho": "fuera del nicho (no es fútbol chileno, europeo top ni Conmebol)",
        }[borrador.descartar]
        res.motivos.append(motivo)
    atribuido = "segun" in normalizar(redactado)

    # 1. Confirmación: oficial o 2 medios. Si no, debe ir atribuido ("Según X").
    if not grupo.confirmada:
        if not atribuido:
            res.motivos.append("una sola fuente no oficial y no está atribuido con 'Según'")
        else:
            res.avisos.append("una sola fuente: redactado con 'Según'")

    # 2. Rumores: siempre "Según [medio]…" y nunca en automático.
    senales = coincidencias(" ".join(n.titulo for n in grupo.noticias), kw.rumor)
    if borrador.es_rumor:
        if not atribuido:
            res.motivos.append("rumor redactado como hecho (falta 'Según')")
        res.avisos.append("rumor")
    elif senales:
        res.avisos.append(f"posible rumor ('{senales[0]}' en la fuente)")

    # 3. Cifras contrastadas con football-data.
    estado, detalle = cifras
    if estado == "no_cuadra":
        res.motivos.append(f"marcador no cuadra ({detalle})")
    elif estado == "no_contrastable":
        res.avisos.append(f"cifras no contrastables: {detalle}")

    # 4. Doble pasada LLM.
    ok_revision, problemas = revision
    if not ok_revision:
        res.motivos.append("revisión: " + ("; ".join(problemas[:3]) or "datos sin respaldo"))

    # 5. Redacción propia.
    titulos = [n.titulo for n in grupo.noticias]
    if titular_copiado(borrador.titular, titulos):
        res.motivos.append("titular casi idéntico al de la fuente")
    fuentes = titulos + [n.resumen for n in grupo.noticias] + [n.cuerpo for n in grupo.noticias]
    res.motivos += revisar_citas(redactado, fuentes)
    # las citas textuales (breves, entre comillas y atribuidas) no cuentan como copia
    copiado = copia_textual(CITA.sub(" ", redactado), fuentes)
    if copiado:
        res.motivos.append(f"copia textual de la fuente: «{copiado}»")

    # 8. Temas vetados (palabras clave o detectado por el LLM).
    vetados = coincidencias(f"{redactado} {' '.join(titulos)}", kw.vetados)
    if vetados or borrador.tema_sensible:
        res.avisos.append("tema vetado" + (f" ({vetados[0].rstrip('*')})" if vetados else ""))

    # Formato
    if len(borrador.titular) > 90:
        res.motivos.append("titular de más de 90 caracteres")
    if not borrador.hashtags:
        res.avisos.append("sin hashtags nuevos")
    return res

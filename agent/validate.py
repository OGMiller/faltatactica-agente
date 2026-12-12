"""Paso 4: reglas editoriales (sección 7 del CLAUDE.md).

Resultado:
- motivos: si hay alguno, el borrador se descarta (se registra el motivo).
- avisos: el borrador puede seguir, pero nunca se publicará en automático (va a Telegram).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from rapidfuzz import fuzz

from agent.filter import Palabras, coincidencias
from agent.modelos import Borrador, Grupo
from agent.util import normalizar

MAX_HASHTAGS = 5
LARGO_COPIA = 8  # palabras seguidas idénticas a la fuente = copia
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


def copia_textual(redactado: str, fuentes: list[str], n: int = LARGO_COPIA) -> bool:
    propios = _ngramas(redactado, n)
    return any(propios & _ngramas(f, n) for f in fuentes if f)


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
    atribuido = "segun" in normalizar(redactado)

    # 1. Confirmación: oficial o 2 medios. Si no, debe ir atribuido ("Según X") como rumor.
    if not grupo.confirmada:
        if not atribuido:
            res.motivos.append("una sola fuente no oficial y no está atribuido con 'Según'")
        else:
            res.avisos.append("una sola fuente: atribuido como rumor")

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
    fuentes = titulos + [n.resumen for n in grupo.noticias]
    if copia_textual(redactado, fuentes):
        res.motivos.append(f"copia {LARGO_COPIA}+ palabras seguidas de la fuente")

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

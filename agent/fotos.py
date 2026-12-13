"""Foto del protagonista desde Wikimedia Commons (regla 6, excepción del 13-dic-2026).

Solo se usa si cumple las 5 condiciones:
1. Foto principal (P18) en Wikidata de la persona correcta: humano, futbolista o entrenador,
   nombre exacto y un solo candidato (si hay dudas, sin foto).
2. Licencia libre de la lista blanca (dominio público, CC0, CC BY, CC BY-SA; nunca NC ni ND).
3. Crédito en el pie de foto (Foto.credito).
4. Siempre estilizada: aquí se recorta al rostro y la tarjeta le aplica el duotono.
5. Nunca en temas sensibles.
Cualquier duda o error -> None, y la tarjeta sale sin foto.
"""

from __future__ import annotations

import io
import re
import time
from dataclasses import dataclass

import requests
from PIL import Image, ImageOps
from rapidfuzz import fuzz

from agent.sources.equipos import canonico
from agent.util import log, normalizar

WIKIDATA = "https://www.wikidata.org/w/api.php"
COMMONS = "https://commons.wikimedia.org/w/api.php"
# Identificador genérico del cliente (sin datos personales ni del proyecto)
AGENTE_HTTP = "noticias-futbol-bot/1.0 (python-requests)"
HUMANO = "Q5"
OCUPACIONES = {"Q937857", "Q628099"}  # futbolista, entrenador de fútbol
ESPERA_TOTAL = 75  # segundos máximos esperando a Wikimedia por corrida (responde 429 a menudo)
LADO_MINIMO = 260  # recorte más chico que esto se ve pixelado


class SinTiempo(Exception):
    """Wikimedia pidió esperar más de lo que permite el presupuesto de la corrida."""


@dataclass
class Foto:
    imagen: Image.Image  # recortada al rostro, RGB, sin estilizar
    persona: str
    qid: str
    archivo: str
    autor: str
    licencia: str

    def credito(self) -> str:
        return f"📷 Foto: {self.autor}, {self.licencia}, vía Wikimedia Commons (editada)"

    def a_dict(self) -> dict:
        return {
            "persona": self.persona,
            "qid": self.qid,
            "archivo": self.archivo,
            "autor": self.autor,
            "licencia": self.licencia,
        }


class Wikimedia:
    """Cliente con pausas entre consultas y respeto del Retry-After (límite para anónimos)."""

    def __init__(self, sesion: requests.Session | None = None, dormir=time.sleep):
        self.sesion = sesion or requests.Session()
        self.sesion.headers["User-Agent"] = AGENTE_HTTP
        self.dormir = dormir
        self.esperado = 0.0

    def _esperar(self, segundos: float) -> None:
        if self.esperado + segundos > ESPERA_TOTAL:
            raise SinTiempo
        self.esperado += segundos
        self.dormir(segundos)

    def get(self, url: str, params: dict) -> dict:
        for _ in range(3):
            self._esperar(1.0)
            r = self.sesion.get(url, params={**params, "format": "json"}, timeout=20)
            if r.status_code == 429:
                self._esperar(float(r.headers.get("Retry-After") or 20))
                continue
            r.raise_for_status()
            return r.json()
        raise SinTiempo

    def bajar(self, url: str) -> bytes:
        for _ in range(3):
            self._esperar(1.0)
            r = self.sesion.get(url, timeout=30)
            if r.status_code == 429:
                self._esperar(float(r.headers.get("Retry-After") or 20))
                continue
            r.raise_for_status()
            return r.content
        raise SinTiempo


# --- 1. identidad -----------------------------------------------------------------------
def _ids(claims: dict, propiedad: str) -> set[str]:
    return {
        ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value", {}).get("id")
        for c in claims.get(propiedad, [])
        if isinstance(((c.get("mainsnak") or {}).get("datavalue") or {}).get("value"), dict)
    } - {None}


def _nombres(entidad: dict) -> set[str]:
    nombres = {v.get("value", "") for v in (entidad.get("labels") or {}).values()}
    for lista in (entidad.get("aliases") or {}).values():
        nombres |= {a.get("value", "") for a in lista}
    return {" ".join(normalizar(n).split()) for n in nombres if n}


def _p18(claims: dict) -> str:
    for c in claims.get("P18", []):
        valor = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(valor, str):
            return valor
    return ""


def candidatos(api: Wikimedia, nombre: str) -> list[dict]:
    """Humanos futbolistas o entrenadores cuyo nombre o alias coincide exacto con `nombre`."""
    buscado = " ".join(normalizar(nombre).split())
    if len(buscado) < 3:
        return []
    r = api.get(
        WIKIDATA,
        {
            "action": "wbsearchentities",
            "search": nombre,
            "language": "es",
            "type": "item",
            "limit": 7,
        },
    )
    ids = [x["id"] for x in r.get("search", []) if x.get("id")]
    if not ids:
        return []
    entidades = api.get(
        WIKIDATA,
        {
            "action": "wbgetentities",
            "ids": "|".join(ids),
            "props": "claims|labels|aliases",
            "languages": "es|en",
        },
    ).get("entities", {})
    salida = []
    for qid in ids:
        e = entidades.get(qid) or {}
        claims = e.get("claims") or {}
        if HUMANO not in _ids(claims, "P31") or not (_ids(claims, "P106") & OCUPACIONES):
            continue
        if buscado not in _nombres(e):
            continue
        salida.append({"qid": qid, "p18": _p18(claims), "equipos": _ids(claims, "P54")})
    return salida


def elegir(api: Wikimedia, cands: list[dict], equipos_noticia: list[str]) -> dict | None:
    """Un solo candidato; si hay varios, se desempata por los equipos de la noticia."""
    if len(cands) == 1:
        return cands[0]
    if not cands or not equipos_noticia:
        return None
    ids = sorted(set().union(*(c["equipos"] for c in cands)))[:50]
    if not ids:
        return None
    etiquetas = api.get(
        WIKIDATA,
        {"action": "wbgetentities", "ids": "|".join(ids), "props": "labels", "languages": "es|en"},
    ).get("entities", {})
    objetivos = [canonico(e) for e in equipos_noticia if e]

    def calza(c):
        for t in c["equipos"]:
            for v in ((etiquetas.get(t) or {}).get("labels") or {}).values():
                nombre = canonico(v.get("value", ""))
                if any(fuzz.partial_ratio(o, nombre) >= 90 for o in objetivos if len(o) >= 4):
                    return True
        return False

    quedan = [c for c in cands if calza(c)]
    return quedan[0] if len(quedan) == 1 else None


# --- 2 y 3. licencia y crédito ---------------------------------------------------------
def licencia_ok(codigo: str) -> bool:
    c = (codigo or "").lower().strip()
    if not c or "-nc" in c or "-nd" in c:
        return False
    return c in ("pd", "cc0", "cc-zero", "public domain") or c.startswith(("cc-by-", "cc-by-sa-"))


def _limpio(html: str, largo: int = 60) -> str:
    texto = re.sub(r"<[^>]+>", " ", html or "")
    return " ".join(texto.split())[:largo].strip()


# --- 4. recorte al rostro ---------------------------------------------------------------
def recortar_rostro(img: Image.Image) -> Image.Image | None:
    """Recorte vertical centrado en el rostro. None si no hay uno claro (o hay varios)."""
    import cv2
    import numpy as np

    img = ImageOps.exif_transpose(img).convert("RGB")
    escala = min(1.0, 900 / max(img.size))
    chica = img.resize((int(img.width * escala), int(img.height * escala)))
    gris = cv2.cvtColor(np.asarray(chica), cv2.COLOR_RGB2GRAY)
    detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    minimo = max(24, int(min(chica.size) * 0.06))
    caras = sorted(
        detector.detectMultiScale(gris, scaleFactor=1.1, minNeighbors=6, minSize=(minimo, minimo)),
        key=lambda f: f[2] * f[3],
        reverse=True,
    )
    if len(caras) == 0:
        return None
    if len(caras) > 1 and caras[1][2] * caras[1][3] > 0.5 * caras[0][2] * caras[0][3]:
        return None  # foto grupal: no se sabe quién es
    x, y, w, h = (int(v / escala) for v in caras[0])
    ancho = int(w * 2.6)
    alto = int(ancho * 1.15)
    cx = x + w // 2
    izq = max(0, min(img.width - ancho, cx - ancho // 2))
    arriba = max(0, min(img.height - alto, y - int(h * 0.7)))
    recorte = img.crop((izq, arriba, min(img.width, izq + ancho), min(img.height, arriba + alto)))
    if min(recorte.size) < LADO_MINIMO:
        return None
    return recorte


# --- búsqueda completa ------------------------------------------------------------------
def _foto_de(api: Wikimedia, qid: str, persona: str, archivo: str) -> Foto | None:
    if not archivo:
        return None
    r = api.get(
        COMMONS,
        {
            "action": "query",
            "titles": f"File:{archivo}",
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
            "iiurlwidth": 1400,
        },
    )
    paginas = list((r.get("query") or {}).get("pages", {}).values())
    info = ((paginas[0].get("imageinfo") or [{}])[0]) if paginas else {}
    meta = info.get("extmetadata") or {}
    codigo = _limpio((meta.get("License") or {}).get("value", ""))
    nombre_lic = _limpio((meta.get("LicenseShortName") or {}).get("value", ""))
    autor = _limpio((meta.get("Artist") or {}).get("value", ""))
    if not licencia_ok(codigo):
        log.info("Foto de %s descartada: licencia '%s'", persona, codigo or "desconocida")
        return None
    if not autor:
        log.info("Foto de %s descartada: sin autor para el crédito", persona)
        return None
    url = info.get("thumburl") or info.get("url")
    if not url:
        return None
    imagen = Image.open(io.BytesIO(api.bajar(url)))
    recorte = recortar_rostro(imagen)
    if recorte is None:
        log.info("Foto de %s descartada: sin un rostro claro", persona)
        return None
    return Foto(recorte, persona, qid, archivo, autor, nombre_lic or codigo.upper())


def buscar_foto(
    api: Wikimedia | None, personas: list[str], equipos: list[str], sensible: bool
) -> Foto | None:
    """Foto estilizable del primer protagonista que cumpla las 5 condiciones."""
    if api is None or sensible:
        return None
    try:
        for persona in [p for p in personas if p][:2]:
            elegido = elegir(api, candidatos(api, persona), equipos)
            if elegido and elegido["p18"]:
                foto = _foto_de(api, elegido["qid"], persona, elegido["p18"])
                if foto:
                    return foto
    except SinTiempo:
        log.warning("Wikimedia pidió esperar demasiado: borrador sin foto")
    except Exception as ex:
        log.warning("Foto no disponible: %s", type(ex).__name__)
    return None


def foto_por_qid(api: Wikimedia, qid: str, persona: str) -> Foto | None:
    """Para reenvíos: vuelve a bajar la foto de una persona ya identificada."""
    try:
        e = api.get(WIKIDATA, {"action": "wbgetentities", "ids": qid, "props": "claims"})
        claims = ((e.get("entities") or {}).get(qid) or {}).get("claims") or {}
        return _foto_de(api, qid, persona, _p18(claims))
    except Exception as ex:
        log.warning("Foto no disponible: %s", type(ex).__name__)
        return None

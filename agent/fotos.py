"""Foto del protagonista desde Wikimedia Commons (regla 6, excepción del 13-dic-2026).

Solo se usa si cumple las 5 condiciones:
1. Persona correcta en Wikidata: humano, futbolista o entrenador, nombre exacto y un solo
   candidato (si hay dudas, sin foto). La foto es su foto principal (P18) o, si esa es chica,
   una de su categoría de Commons (P373) con un solo rostro y su apellido en el nombre del archivo.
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
LADO_MINIMO = 420  # la foto ocupa ~470 px en la tarjeta: más chica se vería pixelada
MAX_INTENTOS = 4  # fotos que se bajan como máximo por persona (cuida el límite de Wikimedia)
EXTENSIONES = (".jpg", ".jpeg", ".png")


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


def _p18(claims: dict, propiedad: str = "P18") -> str:
    for c in claims.get(propiedad, []):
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
        salida.append(
            {
                "qid": qid,
                "p18": _p18(claims),
                "categoria": _p18(claims, "P373"),
                "equipos": _ids(claims, "P54"),
            }
        )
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
def recortar_rostro(img: Image.Image, estricto: bool = False) -> Image.Image | None:
    """Recorte vertical centrado en el rostro. None si no hay uno claro (o hay varios).

    estricto: exige un único rostro en toda la foto (fotos de la categoría de Commons, donde
    podría aparecer otra persona más grande que el protagonista)."""
    import cv2
    import numpy as np

    img = ImageOps.exif_transpose(img).convert("RGB")
    escala = min(1.0, 900 / max(img.size))
    chica = img.resize((int(img.width * escala), int(img.height * escala)))
    rgb = np.asarray(chica)
    gris = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    ycc = cv2.cvtColor(rgb, cv2.COLOR_RGB2YCrCb)
    detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    minimo = max(24, int(min(chica.size) * 0.05))
    caras = []
    for x, y, w, h in detector.detectMultiScale(
        gris, scaleFactor=1.1, minNeighbors=6, minSize=(minimo, minimo)
    ):
        # centro del recuadro: debe tener tono de piel (descarta graderías, carteles, tramas)
        c = ycc[y + h // 4 : y + 3 * h // 4, x + w // 4 : x + 3 * w // 4]
        cr, cb = c[..., 1], c[..., 2]
        piel = float(np.mean((cr >= 133) & (cr <= 180) & (cb >= 77) & (cb <= 135)))
        nitidez = float(cv2.Laplacian(gris[y : y + h, x : x + w], cv2.CV_64F).var())
        if piel >= 0.25:
            caras.append((x, y, w, h, nitidez))
    if caras:
        # el protagonista está enfocado: fuera los rostros borrosos del público
        tope = max(c[4] for c in caras)
        caras = [c for c in caras if c[4] >= 0.35 * tope]
    caras.sort(key=lambda f: f[2] * f[3], reverse=True)
    if len(caras) == 0 or (estricto and len(caras) > 1):
        return None
    if len(caras) > 1 and caras[1][2] * caras[1][3] > 0.5 * caras[0][2] * caras[0][3]:
        return None  # foto grupal: no se sabe quién es
    x, y, w, h = (int(v / escala) for v in caras[0][:4])
    # rostro chico (foto de cuerpo entero): se amplía el recorte a medio cuerpo
    ancho = min(img.width, max(int(w * 2.6), int(LADO_MINIMO * 1.15)))
    alto = min(img.height, int(ancho * 1.15))
    ancho = min(ancho, int(alto / 1.15))
    cx = x + w // 2
    izq = max(0, min(img.width - ancho, cx - ancho // 2))
    arriba = max(0, min(img.height - alto, y - int(max(h * 0.7, alto * 0.18))))
    recorte = img.crop((izq, arriba, izq + ancho, arriba + alto))
    if min(recorte.size) < LADO_MINIMO:
        return None
    return recorte


# --- búsqueda completa ------------------------------------------------------------------
def _infos(api: Wikimedia, archivos: list[str]) -> dict[str, dict]:
    """imageinfo (url, tamaño y licencia) de hasta 50 archivos en una sola consulta."""
    if not archivos:
        return {}
    r = api.get(
        COMMONS,
        {
            "action": "query",
            "titles": "|".join(f"File:{a}" for a in archivos[:50]),
            "prop": "imageinfo",
            "iiprop": "url|size|extmetadata",
            "iiurlwidth": 1400,
        },
    )
    salida = {}
    for p in ((r.get("query") or {}).get("pages") or {}).values():
        info = (p.get("imageinfo") or [{}])[0]
        if info:
            salida[p.get("title", "").removeprefix("File:").replace("_", " ")] = info
    return salida


def _archivos_categoria(api: Wikimedia, categoria: str) -> list[str]:
    if not categoria:
        return []
    r = api.get(
        COMMONS,
        {
            "action": "query",
            "list": "categorymembers",
            "cmtitle": f"Category:{categoria}",
            "cmtype": "file",
            "cmlimit": 50,
        },
    )
    return [
        m["title"].removeprefix("File:")
        for m in (r.get("query") or {}).get("categorymembers", [])
        if m.get("title", "").lower().endswith(EXTENSIONES)
    ]


def _apellido_en(archivo: str, persona: str) -> bool:
    partes = [p for p in normalizar(persona).split() if len(p) >= 3]
    return bool(partes) and partes[-1] in normalizar(archivo)


def _foto_de(
    api: Wikimedia, qid: str, persona: str, archivo: str, info: dict, estricto: bool
) -> Foto | None:
    meta = info.get("extmetadata") or {}
    codigo = _limpio((meta.get("License") or {}).get("value", ""))
    nombre_lic = _limpio((meta.get("LicenseShortName") or {}).get("value", ""))
    autor = _limpio((meta.get("Artist") or {}).get("value", ""))
    if not licencia_ok(codigo):
        log.info("Foto %s descartada: licencia '%s'", archivo[:40], codigo or "desconocida")
        return None
    if not autor:
        log.info("Foto %s descartada: sin autor para el crédito", archivo[:40])
        return None
    url = info.get("thumburl") or info.get("url")
    if not url:
        return None
    imagen = Image.open(io.BytesIO(api.bajar(url)))
    recorte = recortar_rostro(imagen, estricto=estricto)
    if recorte is None:
        log.info("Foto %s descartada: sin un rostro claro o muy chica", archivo[:40])
        return None
    return Foto(recorte, persona, qid, archivo, autor, nombre_lic or codigo.upper())


def _mejor_foto(api: Wikimedia, elegido: dict, persona: str) -> Foto | None:
    """P18 primero; si no sirve, las fotos más grandes de su categoría de Commons."""
    p18 = elegido.get("p18", "")
    de_categoria = [
        a
        for a in _archivos_categoria(api, elegido.get("categoria", ""))
        if a != p18 and _apellido_en(a, persona)
    ]
    infos = _infos(api, ([p18] if p18 else []) + de_categoria[:49])
    lado = lambda a: min(infos[a].get("width", 0), infos[a].get("height", 0))  # noqa: E731
    orden = ([p18] if p18 in infos else []) + sorted(
        (a for a in de_categoria if a in infos and lado(a) >= LADO_MINIMO * 2),
        key=lado,
        reverse=True,
    )
    for archivo in orden[:MAX_INTENTOS]:
        foto = _foto_de(api, elegido["qid"], persona, archivo, infos[archivo], archivo != p18)
        if foto:
            return foto
    return None


def protagonistas(personas: list[str], titular: str) -> list[str]:
    """Personas que pueden ir en la foto: las nombradas en el titular (por su apellido) o, si el
    titular no nombra a nadie, solo la primera de la lista. Nunca un nombre secundario."""
    personas = [p for p in personas if p]
    en_titular = [p for p in personas if _apellido_en(titular, p)]
    return en_titular or personas[:1]


def buscar_foto(
    api: Wikimedia | None,
    personas: list[str],
    equipos: list[str],
    sensible: bool,
    titular: str = "",
) -> Foto | None:
    """Foto estilizable del protagonista del titular que cumpla las 5 condiciones."""
    if api is None or sensible:
        return None
    try:
        for persona in protagonistas(personas, titular)[:2]:
            elegido = elegir(api, candidatos(api, persona), equipos)
            if elegido:
                foto = _mejor_foto(api, elegido, persona)
                if foto:
                    return foto
    except SinTiempo:
        log.warning("Wikimedia pidió esperar demasiado: borrador sin foto")
    except Exception as ex:
        log.warning("Foto no disponible: %s", type(ex).__name__)
    return None


def foto_guardada(api: Wikimedia, datos: dict) -> Foto | None:
    """Para reenvíos: vuelve a bajar la misma foto ya validada (persona, archivo y licencia)."""
    try:
        archivo = datos.get("archivo", "")
        info = _infos(api, [archivo]).get(archivo)
        if not info:
            return None
        return _foto_de(api, datos.get("qid", ""), datos.get("persona", ""), archivo, info, False)
    except Exception as ex:
        log.warning("Foto no disponible: %s", type(ex).__name__)
        return None

"""Paso 5: tarjeta 1080x1350 con diseño propio (sin fotos ajenas ni escudos).

Estilo póster/zine: titular gigante condensado con palabras resaltadas, etiqueta tipo sticker,
palabra de fondo en contorno, semitono, grano y una cinta inferior con la marca.
Tipografías OFL en templates/fonts: Anton, Bricolage Grotesque y Space Mono.
"""

from __future__ import annotations

import math
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from agent.render.palettes import ESTILOS, Estilo
from agent.util import normalizar

ANCHO, ALTO = 1080, 1350
MARGEN = 64
MAX_BYTES = 8 * 1024 * 1024
DIR_FUENTES = Path(__file__).resolve().parents[2] / "templates" / "fonts"
INTERLINEA = 1.03
MARCA = "FALTATÁCTICA"
HANDLE = "@FALTATACTICA.CL"

PALABRA_FONDO = {
    "CHILE": "CHILE",
    "LA ROJA": "ROJA",
    "CHILENOS AFUERA": "AFUERA",
    "EUROPA": "EUROPA",
    "CHAMPIONS": "UCL",
    "MERCADO": "MERCADO",
}


# --- tipografías -------------------------------------------------------------------------
@lru_cache(maxsize=64)
def _fuente(nombre: str, tam: int, peso: int = 500) -> ImageFont.FreeTypeFont:
    archivos = {
        "titular": "Anton-Regular.ttf",
        "mono": "SpaceMono-Bold.ttf",
        "texto": "BricolageGrotesque.ttf",
    }
    ruta = DIR_FUENTES / archivos[nombre]
    if not ruta.exists():
        return ImageFont.load_default(tam)
    f = ImageFont.truetype(str(ruta), tam)
    if nombre == "texto":
        # ejes de Bricolage: tamaño óptico, peso y ancho
        valores = []
        for a in f.get_variation_axes():
            if a["name"] == b"Optical size":
                valores.append(max(a["minimum"], min(a["maximum"], tam)))
            elif a["name"] == b"Weight":
                valores.append(max(a["minimum"], min(a["maximum"], peso)))
            else:
                valores.append(a["default"])
        if valores:
            f.set_variation_by_axes(valores)
    return f


def _rgba(color: str) -> tuple[int, int, int, int]:
    c = color.lstrip("#")
    r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    a = int(c[6:8], 16) if len(c) == 8 else 255
    return r, g, b, a


# --- piezas gráficas ---------------------------------------------------------------------
def _destello(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color) -> None:
    """Estrella de 4 puntas (no existe como glifo en las tipografías)."""
    puntos = []
    for i in range(8):
        ang = math.pi / 4 * i - math.pi / 2
        radio = r if i % 2 == 0 else r * 0.28
        puntos.append((cx + radio * math.cos(ang), cy + radio * math.sin(ang)))
    draw.polygon(puntos, fill=color)


def _grano(img: Image.Image, intensidad: float) -> Image.Image:
    ruido = Image.effect_noise((ANCHO, ALTO), 70).convert("RGB")
    base = img.convert("RGB")
    return Image.blend(base, ImageChops.overlay(base, ruido), intensidad)


def _adorno(capa: Image.Image, e: Estilo, con_foto: bool) -> None:
    """Elemento propio de los estilos Radar (ondas) y Roja (estrella de cinco puntas)."""
    d = ImageDraw.Draw(capa)
    color = _rgba(e.semitono)
    if e.adorno == "radar":
        # ondas concéntricas que salen de una esquina, como un radar que capta un rumor
        cx, cy = (ANCHO + 60, 620) if con_foto else (ANCHO - 40, 120)
        for i, r in enumerate(range(90, 900, 85)):
            d.arc([cx - r, cy - r, cx + r, cy + r], 0, 360, fill=color, width=6 if i % 2 else 3)
        d.ellipse([cx - 22, cy - 22, cx + 22, cy + 22], fill=_rgba(e.marcador))
    elif e.adorno == "estrella":
        # estrella grande en contorno, cortada por el borde
        cx, cy, r = (150, 760, 330) if con_foto else (ANCHO - 120, 230, 300)
        puntos = []
        for i in range(10):
            ang = math.radians(-90 + i * 36)
            rr = r if i % 2 == 0 else r * 0.40
            puntos.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
        d.polygon(puntos, outline=color, width=6)


def _semitono(capa: Image.Image, caja: tuple[int, int, int, int], color: str, hacia: str) -> None:
    """Puntos de semitono que crecen hacia la esquina indicada ('abajo-izq' o 'arriba-der')."""
    d = ImageDraw.Draw(capa)
    x0, y0, x1, y1 = caja
    paso = 22
    for y in range(y0, y1, paso):
        for x in range(x0, x1, paso):
            if hacia == "arriba-der":
                t = ((x - x0) / (x1 - x0) + (y1 - y) / (y1 - y0)) / 2
            else:
                t = ((x1 - x) / (x1 - x0) + (y - y0) / (y1 - y0)) / 2
            r = 9 * t**1.6
            if r > 0.8:
                d.ellipse([x - r, y - r, x + r, y + r], fill=_rgba(color))


def _sticker(
    texto: str, fondo: str, tinta: str, angulo: float, borde: str | None = None
) -> Image.Image:
    f = _fuente("mono", 30)
    medida = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    ancho = int(medida.textlength(texto, font=f)) + 52
    alto = 62
    img = Image.new("RGBA", (ancho + 8, alto + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(
        [4, 4, ancho + 4, alto + 4],
        radius=alto // 2,
        fill=_rgba(fondo),
        outline=_rgba(borde) if borde else None,
        width=3 if borde else 0,
    )
    d.text((ancho / 2 + 4, alto / 2 + 5), texto, font=f, fill=_rgba(tinta), anchor="mm")
    return img.rotate(angulo, resample=Image.BICUBIC, expand=True)


def _sello(color: str, angulo: float = -9.0) -> Image.Image:
    """Sello de goma "RUMOR / SIN CONFIRMAR": que un rumor nunca parezca un hecho."""
    f1, f2 = _fuente("titular", 92), _fuente("mono", 24)
    ancho, alto = 340, 150
    img = Image.new("RGBA", (ancho, alto), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = _rgba(color)
    d.rectangle([3, 3, ancho - 4, alto - 4], outline=c, width=6)
    d.rectangle([15, 15, ancho - 16, alto - 16], outline=c, width=2)
    d.text((ancho / 2, 64), "RUMOR", font=f1, fill=c, anchor="mm")
    d.text((ancho / 2, 118), "SIN CONFIRMAR", font=f2, fill=c, anchor="mm")
    return img.rotate(angulo, resample=Image.BICUBIC, expand=True)


def _cinta(e: Estilo, angulo: float = -3.0) -> Image.Image:
    alto = 88
    largo = ANCHO + 400
    img = Image.new("RGBA", (largo, alto), _rgba(e.cinta))
    d = ImageDraw.Draw(img)
    f = _fuente("titular", 46)
    x = -40.0
    textos = [MARCA, HANDLE]
    i = 0
    while x < largo:
        t = textos[i % 2]
        d.text((x, alto / 2), t, font=f, fill=_rgba(e.tinta_cinta), anchor="lm")
        x += d.textlength(t, font=f) + 34
        _destello(d, x, alto / 2, 17, _rgba(e.tinta_cinta))
        x += 34
        i += 1
    return img.rotate(angulo, resample=Image.BICUBIC, expand=True)


# --- foto (Wikimedia Commons, siempre estilizada) ---------------------------------------
FOTO_ANCHO, FOTO_ALTO, FOTO_Y = 470, 500, 128


def foto_estilizada(foto: Image.Image, e: Estilo) -> Image.Image:
    """Duotono con los colores del estilo, marco y leve giro: nunca la foto tal cual."""
    recorte = ImageOps.fit(foto.convert("RGB"), (FOTO_ANCHO, FOTO_ALTO), Image.LANCZOS)
    gris = ImageOps.autocontrast(ImageOps.grayscale(recorte), cutoff=1)
    duo = ImageOps.colorize(gris, black=e.foto_oscuro, white=e.foto_claro).convert("RGBA")
    # trama de semitono suave sobre las sombras (look impreso)
    trama = Image.new("RGBA", duo.size, (0, 0, 0, 0))
    dt = ImageDraw.Draw(trama)
    oscuro = _rgba(e.foto_oscuro)[:3]
    for y in range(0, FOTO_ALTO, 9):
        for x in range((y // 9 % 2) * 4, FOTO_ANCHO, 9):
            nivel = 1 - gris.getpixel((min(x, FOTO_ANCHO - 1), min(y, FOTO_ALTO - 1))) / 255
            r = 3.2 * nivel
            if r > 0.6:
                dt.ellipse([x - r, y - r, x + r, y + r], fill=(*oscuro, 70))
    duo = Image.alpha_composite(duo, trama)
    borde = 10
    marco = Image.new("RGBA", (FOTO_ANCHO + 2 * borde, FOTO_ALTO + 2 * borde), _rgba(e.marco))
    marco.paste(duo, (borde, borde))
    return marco.rotate(3, resample=Image.BICUBIC, expand=True)


# --- titular -----------------------------------------------------------------------------
def _envolver(palabras: list[str], fuente, ancho_max: int, draw) -> list[list[str]]:
    lineas: list[list[str]] = []
    actual: list[str] = []
    for p in palabras:
        prueba = " ".join([*actual, p])
        if actual and draw.textlength(prueba, font=fuente) > ancho_max:
            lineas.append(actual)
            actual = [p]
        else:
            actual.append(p)
    if actual:
        lineas.append(actual)
    return lineas


def _envolver_texto(texto: str, fuente, ancho_max: int, draw) -> list[str]:
    return [" ".join(lin) for lin in _envolver(texto.split(), fuente, ancho_max, draw)]


def destacadas(palabras: list[str], destacar: list[str]) -> set[int]:
    """Índices de las palabras del titular que van con marcador."""
    objetivo = {t for d in destacar for t in normalizar(d).split() if len(t) > 1}
    idx = {i for i, p in enumerate(palabras) if normalizar(p) in objetivo}
    if not idx and palabras:
        # sin indicación: la palabra más larga
        idx = {max(range(len(palabras)), key=lambda i: len(palabras[i]))}
    return idx


def _dibujar_titular(
    img: Image.Image,
    e: Estilo,
    palabras: list[str],
    marcadas: set[int],
    fuente,
    tam: int,
    x0: int,
    y0: int,
    ancho_max: int,
) -> None:
    d = ImageDraw.Draw(img)
    lineas = _envolver(palabras, fuente, ancho_max, d)
    interlinea = int(tam * INTERLINEA)
    espacio = d.textlength(" ", font=fuente)
    _, top, _, base = fuente.getbbox("H")  # alto de mayúsculas (sin tildes) para el marcador
    idx = 0
    y = y0
    for num_linea, linea in enumerate(lineas):
        contorno = e.contorno_alterno and num_linea % 2 == 1
        x = float(x0)
        posiciones = []
        for p in linea:
            w = d.textlength(p, font=fuente)
            posiciones.append((idx, p, x, w))
            x += w + espacio
            idx += 1
        # marcadores: tramos seguidos de palabras destacadas
        tramo: list[tuple[float, float]] = []
        for i, _p, px, w in [*posiciones, (None, "", 0.0, 0.0)]:
            if i is not None and i in marcadas:
                tramo.append((px, w))
                continue
            if tramo:
                xa = tramo[0][0] - 12
                xb = tramo[-1][0] + tramo[-1][1] + 12
                ya, yb = y + top - 4, y + base + 8
                d.polygon(
                    [(xa + 6, ya), (xb, ya + 4), (xb - 6, yb), (xa, yb - 4)],
                    fill=_rgba(e.marcador),
                )
                tramo = []
        for i, p, px, _w in posiciones:
            if i in marcadas:
                d.text((px, y), p, font=fuente, fill=_rgba(e.tinta_marcador))
            elif contorno:
                d.text(
                    (px, y),
                    p,
                    font=fuente,
                    fill=_rgba(e.fondo),
                    stroke_width=3,
                    stroke_fill=_rgba(e.tinta),
                )
            else:
                d.text((px, y), p, font=fuente, fill=_rgba(e.tinta))
        y += interlinea


# --- tarjeta -----------------------------------------------------------------------------
def generar_tarjeta(
    titular: str,
    bajada: str,
    categoria: str,
    fecha: datetime,
    clave_estilo: str,
    destino: Path,
    destacar: list[str] | None = None,
    es_rumor: bool = False,
    foto: Image.Image | None = None,
) -> Path:
    e = ESTILOS[clave_estilo]
    img = Image.new("RGBA", (ANCHO, ALTO), _rgba(e.fondo))
    d = ImageDraw.Draw(img)
    util = ANCHO - 2 * MARGEN

    # 1. Medir titular y bajada para decidir el tamaño del titular
    palabras = titular.upper().split()
    marcadas = destacadas(palabras, destacar or [])
    f_baj = _fuente("texto", 38, peso=500)
    # con foto, el titular baja y tiene menos líneas
    max_baj, y_tit, max_lineas, tam_max = (
        (3, FOTO_Y + FOTO_ALTO + 50, 4, 130) if foto else (4, 330, 5, 160)
    )
    lineas_baj = _envolver_texto(bajada, f_baj, util - 40, d)[:max_baj]
    alto_baj = len(lineas_baj) * 50
    limite = 1110
    for tam in range(tam_max, 71, -6):
        f_tit = _fuente("titular", tam)
        n = len(_envolver(palabras, f_tit, util, d))
        alto_tit = n * int(tam * INTERLINEA)
        if n <= max_lineas and y_tit + alto_tit + 40 + alto_baj <= limite:
            break
    y_fin_tit = y_tit + alto_tit

    # 2. Fondo: panel (estilo bloque), palabra gigante en contorno y semitono
    if e.panel:
        d.rectangle([0, y_fin_tit + 26, ANCHO, ALTO], fill=_rgba(e.panel))
    capa = Image.new("RGBA", (ANCHO, ALTO), (0, 0, 0, 0))
    cat = categoria.upper().strip()
    palabra = "RUMOR" if es_rumor else PALABRA_FONDO.get(cat, cat.split()[0] if cat else "")
    if palabra:
        ImageDraw.Draw(capa).text(
            (ANCHO + 30, 150),
            palabra,
            font=_fuente("titular", 380),
            anchor="ra",
            fill=(0, 0, 0, 0),
            stroke_width=4,
            stroke_fill=_rgba(e.fondo_palabra),
        )
    if e.adorno:
        _adorno(capa, e, foto is not None)
    elif foto:
        _semitono(capa, (0, 270, 560, FOTO_Y + FOTO_ALTO + 20), e.semitono, "abajo-izq")
    else:
        _semitono(capa, (640, 0, ANCHO, 380), e.semitono, "arriba-der")
    img = Image.alpha_composite(img, capa)
    if foto:
        pieza = foto_estilizada(foto, e)
        img.alpha_composite(pieza, (ANCHO - MARGEN - pieza.width + 18, FOTO_Y - 14))
    d = ImageDraw.Draw(img)

    # 3. Cabecera: marca + fecha
    f_marca = _fuente("titular", 40)
    d.text((MARGEN, 58), MARCA, font=f_marca, fill=_rgba(e.tinta))
    w_marca = d.textlength(MARCA, font=f_marca)
    _destello(d, MARGEN + w_marca + 26, 82, 15, _rgba(e.marcador))
    f_mono = _fuente("mono", 26)
    d.text((ANCHO - MARGEN, 82), f"{fecha:%d.%m.%y}", font=f_mono, fill=_rgba(e.tinta), anchor="rm")

    # 4. Stickers de categoría (y rumor)
    borde = e.tinta_sticker if e.sticker == e.fondo else None
    s1 = _sticker(cat[:20] or "NOTICIA", e.sticker, e.tinta_sticker, 4, borde)
    img.alpha_composite(s1, (MARGEN - 6, 190))
    if es_rumor:
        sello = _sello(e.marcador)
        # con foto, en el espacio libre a su izquierda (sin tapar la cara)
        pos = (MARGEN - 16, 300) if foto else (ANCHO - MARGEN - sello.width + 10, 150)
        img.alpha_composite(sello, pos)

    # 5. Titular con marcadores
    _dibujar_titular(img, e, palabras, marcadas, f_tit, tam, MARGEN, y_tit, util)
    d = ImageDraw.Draw(img)

    # 6. Bajada con una barra a la izquierda
    y = y_fin_tit + (70 if e.panel else 44)
    d.rectangle([MARGEN, y + 6, MARGEN + 8, y + alto_baj - 14], fill=_rgba(e.marcador))
    for linea in lineas_baj:
        d.text((MARGEN + 34, y), linea, font=f_baj, fill=_rgba(e.texto))
        y += 50

    # 7. Cinta inferior inclinada con la marca
    cinta = _cinta(e)
    img.alpha_composite(cinta, ((ANCHO - cinta.width) // 2, ALTO - 106 - cinta.height // 2))

    final = _grano(img, e.grano)
    destino.parent.mkdir(parents=True, exist_ok=True)
    for calidad in (92, 85, 75, 65):
        final.save(destino, "JPEG", quality=calidad, optimize=True, progressive=True)
        if destino.stat().st_size <= MAX_BYTES:
            break
    return destino


if __name__ == "__main__":
    # python -m agent.render.card -> una muestra de cada estilo en salida/
    salida = Path(__file__).resolve().parents[2] / "salida"
    for clave in ESTILOS:
        print(
            generar_tarjeta(
                "Barcelona golea al Málaga y saca ventaja en la punta",
                "El conjunto culé venció 6-0 en La Rosaleda con dobletes de Fermín López y "
                "Gabriel Jesus para sacar once puntos de ventaja.",
                "EUROPA",
                datetime.now(),
                clave,
                salida / f"muestra_{clave}.jpg",
                destacar=["golea"],
            )
        )

"""Paso 5: tarjeta 1080x1350 con plantilla propia (sin fotos ajenas ni escudos).

Tipografías: se buscan en templates/fonts (licencia libre, OFL). Si no están, se usa
DejaVu (incluida en Ubuntu de GitHub Actions) o la fuente por defecto de Pillow.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from agent.render.palettes import PALETAS, Paleta

ANCHO, ALTO = 1080, 1350
MARGEN = 72
MAX_BYTES = 8 * 1024 * 1024
DIR_FUENTES = Path(__file__).resolve().parents[2] / "templates" / "fonts"

FUENTES = {
    "titular": ["Anton-Regular.ttf", "BebasNeue-Regular.ttf", "Oswald-Bold.ttf"],
    "negrita": ["Inter-Bold.ttf", "Montserrat-Bold.ttf", "Roboto-Bold.ttf"],
    "normal": ["Inter-Regular.ttf", "Montserrat-Regular.ttf", "Roboto-Regular.ttf"],
}
RESPALDO = {
    "titular": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ],
    "negrita": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ],
    "normal": ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf"],
}
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def _fuente(tipo: str, tamano: int) -> ImageFont.FreeTypeFont:
    candidatos = [DIR_FUENTES / f for f in FUENTES[tipo]] + [Path(p) for p in RESPALDO[tipo]]
    for ruta in candidatos:
        if ruta.exists():
            return ImageFont.truetype(str(ruta), tamano)
    return ImageFont.load_default(tamano)


def _ancho(draw: ImageDraw.ImageDraw, texto: str, fuente) -> float:
    return draw.textlength(texto, font=fuente)


def envolver(draw: ImageDraw.ImageDraw, texto: str, fuente, ancho_max: int) -> list[str]:
    lineas: list[str] = []
    actual = ""
    for palabra in texto.split():
        prueba = f"{actual} {palabra}".strip()
        if _ancho(draw, prueba, fuente) <= ancho_max or not actual:
            actual = prueba
        else:
            lineas.append(actual)
            actual = palabra
    if actual:
        lineas.append(actual)
    return lineas


def _fondo(p: Paleta) -> Image.Image:
    # degradado vertical suave
    arriba = Image.new("RGB", (ANCHO, ALTO), p.fondo)
    abajo = Image.new("RGB", (ANCHO, ALTO), p.fondo2)
    mascara = Image.linear_gradient("L").resize((ANCHO, ALTO))
    img = Image.composite(abajo, arriba, mascara)
    d = ImageDraw.Draw(img)
    # líneas de cancha (pizarra táctica): medio campo, círculo central y área
    grosor = 4
    cx, cy = ANCHO // 2, int(ALTO * 0.62)
    d.line([(0, cy), (ANCHO, cy)], fill=p.lineas, width=grosor)
    d.ellipse([cx - 190, cy - 190, cx + 190, cy + 190], outline=p.lineas, width=grosor)
    d.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], fill=p.lineas)
    d.rectangle([cx - 330, ALTO - 230, cx + 330, ALTO + 10], outline=p.lineas, width=grosor)
    d.rectangle([cx - 150, ALTO - 110, cx + 150, ALTO + 10], outline=p.lineas, width=grosor)
    # flechas tácticas
    d.arc([140, cy - 420, 520, cy - 40], start=200, end=320, fill=p.lineas, width=grosor)
    for x, y in ((210, cy + 120), (860, cy - 300), (300, cy - 360)):
        d.line([(x - 18, y - 18), (x + 18, y + 18)], fill=p.lineas, width=grosor + 2)
        d.line([(x - 18, y + 18), (x + 18, y - 18)], fill=p.lineas, width=grosor + 2)
    d.ellipse([760, cy + 70, 810, cy + 120], outline=p.lineas, width=grosor)
    return img


def _fecha(fecha: datetime) -> str:
    return f"{fecha.day} {MESES[fecha.month - 1]} {fecha.year}"


def generar_tarjeta(
    titular: str,
    bajada: str,
    categoria: str,
    fuentes: list[str],
    fecha: datetime,
    clave_paleta: str,
    destino: Path,
) -> Path:
    p = PALETAS[clave_paleta]
    img = _fondo(p)
    d = ImageDraw.Draw(img)
    util = ANCHO - 2 * MARGEN

    # Cabecera: marca + chip de categoría
    marca = _fuente("titular", 46)
    d.text((MARGEN, 70), "FALTATÁCTICA", font=marca, fill=p.texto)
    d.rectangle([MARGEN, 132, MARGEN + 90, 138], fill=p.acento)
    chip = _fuente("negrita", 28)
    texto_chip = categoria.upper()[:22]
    ancho_chip = _ancho(d, texto_chip, chip) + 44
    x_chip = ANCHO - MARGEN - ancho_chip
    d.rounded_rectangle([x_chip, 70, ANCHO - MARGEN, 122], radius=26, fill=p.acento)
    d.text((x_chip + 22, 96), texto_chip, font=chip, fill=p.chip_texto, anchor="lm")

    # Titular: el tamaño más grande que quepa en 5 líneas y ~560 px de alto
    y = 250
    for tam in range(104, 51, -4):
        f_tit = _fuente("titular", tam)
        lineas = envolver(d, titular.upper(), f_tit, util)
        if len(lineas) <= 5 and len(lineas) * tam * 1.08 <= 560:
            break
    alto_linea = int(tam * 1.08)
    for linea in lineas[:5]:
        d.text((MARGEN, y), linea, font=f_tit, fill=p.texto)
        y += alto_linea

    # Separador y bajada
    y += 30
    d.rectangle([MARGEN, y, MARGEN + 140, y + 10], fill=p.acento)
    y += 50
    f_baj = _fuente("normal", 40)
    for linea in envolver(d, bajada, f_baj, util)[:5]:
        d.text((MARGEN, y), linea, font=f_baj, fill=p.texto_suave)
        y += 54

    # Pie: fuente y fecha
    f_pie = _fuente("normal", 28)
    f_pie_b = _fuente("negrita", 28)
    texto_fuentes = "Fuente: " + ", ".join(fuentes[:3])
    lineas_fuente = envolver(d, texto_fuentes, f_pie, util)[:2]
    y_pie = ALTO - 70 - 40 * len(lineas_fuente)
    for linea in lineas_fuente:
        d.text((MARGEN, y_pie), linea, font=f_pie, fill=p.texto_suave)
        y_pie += 40
    d.text((MARGEN, ALTO - 62), _fecha(fecha), font=f_pie, fill=p.texto_suave)
    d.text(
        (ANCHO - MARGEN, ALTO - 62), "@faltatactica.cl", font=f_pie_b, fill=p.acento, anchor="ra"
    )

    destino.parent.mkdir(parents=True, exist_ok=True)
    for calidad in (92, 85, 75, 65):
        img.save(destino, "JPEG", quality=calidad, optimize=True, progressive=True)
        if destino.stat().st_size <= MAX_BYTES:
            break
    return destino


if __name__ == "__main__":
    # python -m agent.render.card -> genera una muestra de cada paleta en salida/
    salida = Path(__file__).resolve().parents[2] / "salida"
    for clave in PALETAS:
        ruta = generar_tarjeta(
            "Colo-Colo gana el Superclásico y se acerca a la cima del torneo",
            "El Cacique se impuso en el Monumental y quedó a dos puntos del líder a falta de tres fechas.",
            "CHILE",
            ["La Tercera", "ADN Radio"],
            datetime.now(),
            clave,
            salida / f"muestra_{clave}.jpg",
        )
        print(ruta)

"""Reel vertical (1080x1920, 30 fps) a partir de un borrador. Prototipo de la Fase 4.

Escenas: 1) titular palabra por palabra sobre la foto estilizada con zoom lento,
2) "El dato" con la cifra contando, 3) cierre con la marca. Diseño propio, sin imágenes
de partidos (derechos de TV). La foto, si hay, es de Wikimedia Commons y lleva su crédito.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from agent.render.card import (
    HANDLE,
    MARCA,
    PALABRA_FONDO,
    _destello,
    _envolver,
    _fuente,
    _rgba,
    _semitono,
    destacadas,
)
from agent.render.palettes import ESTILOS, Estilo

W, H, FPS = 1080, 1920, 30
DUR = 13.0
CORTE = 6.5  # cambio a la escena del dato (coincide con el drop de la música)
FIN = 10.6  # cambio a la escena de cierre
M = 72
FOTO_W, FOTO_H, FOTO_Y = 700, 760, 270
CINTA_Y = H - 250  # sobre la zona de botones y texto de Instagram


# --- curvas de animación -------------------------------------------------------------------
def _p(t: float, ini: float, dur: float) -> float:
    return min(1.0, max(0.0, (t - ini) / dur))


def _salida(x: float) -> float:
    return 1 - (1 - x) ** 3


def _rebote(x: float) -> float:
    c = 1.70158
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2 if x > 0 else 0.0


# --- piezas estáticas ----------------------------------------------------------------------
def _fondo(e: Estilo, palabra: str) -> Image.Image:
    img = Image.new("RGBA", (W, H), _rgba(e.fondo))
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if palabra:
        ImageDraw.Draw(capa).text(
            (W + 40, 1180),
            palabra,
            font=_fuente("titular", 520),
            anchor="ra",
            fill=(0, 0, 0, 0),
            stroke_width=5,
            stroke_fill=_rgba(e.fondo_palabra),
        )
    _semitono(capa, (0, 160, 620, 760), e.semitono, "abajo-izq")
    return Image.alpha_composite(img, capa)


def _duotono(foto: Image.Image, e: Estilo, tam: tuple[int, int]) -> Image.Image:
    base = ImageOps.fit(foto.convert("RGB"), tam, Image.LANCZOS)
    gris = ImageOps.autocontrast(ImageOps.grayscale(base), cutoff=1)
    duo = ImageOps.colorize(gris, black=e.foto_oscuro, white=e.foto_claro).convert("RGBA")
    trama = Image.new("RGBA", tam, (0, 0, 0, 0))
    d = ImageDraw.Draw(trama)
    oscuro = _rgba(e.foto_oscuro)[:3]
    paso = 12
    for y in range(0, tam[1], paso):
        for x in range((y // paso % 2) * paso // 2, tam[0], paso):
            r = 4.2 * (1 - gris.getpixel((min(x, tam[0] - 1), min(y, tam[1] - 1))) / 255)
            if r > 0.8:
                d.ellipse([x - r, y - r, x + r, y + r], fill=(*oscuro, 70))
    return Image.alpha_composite(duo, trama)


def _cinta_larga(e: Estilo) -> Image.Image:
    alto, largo = 96, 3400
    img = Image.new("RGBA", (largo, alto), _rgba(e.cinta))
    d = ImageDraw.Draw(img)
    f = _fuente("titular", 50)
    x, i = 0.0, 0
    while x < largo:
        t = (MARCA, HANDLE)[i % 2]
        d.text((x, alto / 2), t, font=f, fill=_rgba(e.tinta_cinta), anchor="lm")
        x += d.textlength(t, font=f) + 36
        _destello(d, x, alto / 2, 18, _rgba(e.tinta_cinta))
        x += 36
        i += 1
    return img


def _sticker(texto: str, fondo: str, tinta: str, tam: int = 34) -> Image.Image:
    f = _fuente("mono", tam)
    ancho = int(ImageDraw.Draw(Image.new("RGBA", (1, 1))).textlength(texto, font=f)) + 60
    alto = int(tam * 2.1)
    img = Image.new("RGBA", (ancho, alto), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, ancho - 1, alto - 1], radius=alto // 2, fill=_rgba(fondo))
    d.text((ancho / 2, alto / 2 + 3), texto, font=f, fill=_rgba(tinta), anchor="mm")
    return img


def _pegar_escalado(img: Image.Image, pieza: Image.Image, cx: float, cy: float, s: float):
    if s <= 0.01:
        return
    p = pieza.resize((max(1, int(pieza.width * s)), max(1, int(pieza.height * s))))
    img.alpha_composite(p, (int(cx - p.width / 2), int(cy - p.height / 2)))


# --- render ----------------------------------------------------------------------------------
class Reel:
    def __init__(
        self,
        titular: str,
        bajada: str,
        categoria: str,
        clave_estilo: str,
        dato_cifra: str,
        dato_lineas: list[str],
        dato_sub: str = "",
        foto: Image.Image | None = None,
        credito: str = "",
        destacar: list[str] | None = None,
    ):
        self.e = e = ESTILOS[clave_estilo]
        cat = categoria.upper().strip()
        self.fondo = _fondo(e, PALABRA_FONDO.get(cat, cat.split()[0] if cat else ""))
        self.cinta = _cinta_larga(e)
        self.sticker = _sticker(cat or "NOTICIA", e.sticker, e.tinta_sticker)
        self.foto = _duotono(foto, e, (int(FOTO_W * 1.12), int(FOTO_H * 1.12))) if foto else None
        self.credito = credito
        self.dato = (dato_cifra, dato_lineas, dato_sub)
        self.bajada = bajada
        # titular: tamaño que entra en 4 líneas
        palabras = titular.upper().split()
        d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        y0 = FOTO_Y + FOTO_H + 70 if foto else 560
        for tam in range(124, 70, -4):
            f = _fuente("titular", tam)
            lineas = _envolver(palabras, f, W - 2 * M, d)
            if len(lineas) <= 3:
                break
        self.f_tit, self.tam = f, tam
        marcadas = destacadas(palabras, destacar or [])
        _, top, _, base = f.getbbox("H")
        self.palabras = []  # (texto, x, y, marcada, ancho)
        idx, y = 0, y0
        for linea in lineas:
            x = float(M)
            for p in linea:
                w = d.textlength(p, font=f)
                self.palabras.append((p, x, y, idx in marcadas, w))
                x += w + d.textlength(" ", font=f)
                idx += 1
            y += int(tam * 1.03)
        self.y_baj = y + 30
        self.caja_h = (top, base)
        # grano: cuatro capas que se alternan (parpadeo de película)
        self.granos = []
        for _ in range(4):
            ruido = Image.effect_noise((W // 2, H // 2), 90).resize((W, H))
            capa = Image.new("RGBA", (W, H), (128, 128, 128, 0))
            capa.putalpha(ruido.point(lambda v: abs(v - 128) // 6))
            self.granos.append(Image.merge("RGBA", (ruido, ruido, ruido, capa.getchannel("A"))))

    # escena 1: titular y foto
    def _escena1(self, t: float) -> Image.Image:
        e = self.e
        img = self.fondo.copy()
        d = ImageDraw.Draw(img)
        # cabecera
        dy = int(-80 * (1 - _salida(_p(t, 0, 0.5))))
        f_marca = _fuente("titular", 56)
        d.text((M, 70 + dy), MARCA, font=f_marca, fill=_rgba(e.tinta))
        _destello(d, M + d.textlength(MARCA, font=f_marca) + 34, 104 + dy, 20, _rgba(e.marcador))
        self._pegar_sticker(img, t)
        # foto con zoom lento
        if self.foto:
            entra = _salida(_p(t, 0.5, 0.8))
            zoom = 1.0 + 0.12 * _p(t, 0.5, CORTE)
            fw, fh = self.foto.size
            cw, ch = fw / zoom, fh / zoom
            caja = ((fw - cw) / 2, (fh - ch) / 2, (fw + cw) / 2, (fh + ch) / 2)
            pieza = self.foto.crop(tuple(int(v) for v in caja)).resize((FOTO_W, FOTO_H))
            marco = Image.new("RGBA", (FOTO_W + 28, FOTO_H + 28), _rgba(e.marco))
            marco.alpha_composite(pieza, (14, 14))
            if self.credito:
                dc = ImageDraw.Draw(marco)
                dc.text(
                    (FOTO_W + 8, FOTO_H + 6),
                    self.credito,
                    font=_fuente("mono", 18),
                    fill=_rgba(e.foto_claro),
                    anchor="rs",
                    stroke_width=2,
                    stroke_fill=_rgba(e.foto_oscuro),
                )
            girada = marco.rotate(3 * entra, resample=Image.BICUBIC, expand=True)
            x = int((W - girada.width) / 2 + (1 - entra) * 900)
            img.alpha_composite(girada, (x, FOTO_Y - 20))
        # titular palabra por palabra
        d = ImageDraw.Draw(img)
        top, base = self.caja_h
        for i, (p, x, y, marcada, w) in enumerate(self.palabras):
            k = _p(t, 1.3 + i * 0.16, 0.22)
            if k <= 0:
                continue
            sube = int(40 * (1 - _salida(k)))
            if marcada:
                ancho = (w + 24) * _salida(_p(t, 1.3 + i * 0.16 + 0.15, 0.25))
                d.rectangle(
                    [x - 12, y + top - 6, x - 12 + ancho, y + base + 10], fill=_rgba(e.marcador)
                )
            color = _rgba(e.tinta_marcador if marcada else e.tinta)
            color = (*color[:3], int(255 * min(1, k * 1.5)))
            d.text((x, y + sube), p, font=self.f_tit, fill=color)
        # bajada
        k = _p(t, 1.3 + len(self.palabras) * 0.16 + 0.4, 0.5)
        if k > 0:
            f = _fuente("texto", 42, peso=500)
            lineas = _envolver(self.bajada.split(), f, W - 2 * M - 40, d)[:2]
            a = int(255 * k)
            y = self.y_baj
            d.rectangle(
                [M, y + 8, M + 9, y + len(lineas) * 56 - 12], fill=(*_rgba(e.marcador)[:3], a)
            )
            for linea in lineas:
                d.text((M + 36, y), " ".join(linea), font=f, fill=(*_rgba(e.texto)[:3], a))
                y += 56
        return img

    def _pegar_sticker(self, img: Image.Image, t: float) -> None:
        s = _rebote(_p(t, 0.3, 0.5))
        _pegar_escalado(img, self.sticker, M + self.sticker.width / 2, 210, s)

    # escena 2: el dato
    def _escena2(self, t: float) -> Image.Image:
        e = self.e
        img = Image.new("RGBA", (W, H), _rgba(e.marcador))
        d = ImageDraw.Draw(img)
        tinta = _rgba(e.tinta_marcador)
        cifra, lineas, sub = self.dato
        _pegar_escalado(
            img,
            _sticker("EL DATO", e.tinta_marcador, e.marcador, 40),
            W / 2,
            330,
            _rebote(_p(t, CORTE + 0.4, 0.5)),
        )
        # la cifra cuenta desde 0 si es un número entero
        k = _salida(_p(t, CORTE + 0.6, 1.0))
        texto = str(round(int(cifra) * k)) if cifra.isdigit() else cifra
        if k > 0:
            s = 0.6 + 0.4 * _rebote(_p(t, CORTE + 0.6, 0.6))
            f = _fuente("titular", int(600 * s))
            d.text((W / 2, 820), texto, font=f, fill=tinta, anchor="mm")
        y = 1200
        for i, linea in enumerate(lineas):
            k = _p(t, CORTE + 1.6 + i * 0.25, 0.3)
            if k > 0:
                d.text(
                    (W / 2, y + int(30 * (1 - _salida(k)))),
                    linea.upper(),
                    font=_fuente("titular", 110),
                    fill=(*tinta[:3], int(255 * k)),
                    anchor="mm",
                )
            y += 120
        k = _p(t, CORTE + 2.4, 0.4)
        if sub and k > 0:
            d.text(
                (W / 2, y + 30),
                sub.upper(),
                font=_fuente("mono", 38),
                fill=(*tinta[:3], int(255 * k)),
                anchor="mm",
            )
        return img

    # escena 3: cierre
    def _escena3(self, t: float) -> Image.Image:
        e = self.e
        img = self.fondo.copy()
        d = ImageDraw.Draw(img)
        k = _rebote(_p(t, FIN + 0.1, 0.6))
        pieza = Image.new("RGBA", (W, 260), (0, 0, 0, 0))
        dp = ImageDraw.Draw(pieza)
        dp.text((W / 2, 130), MARCA, font=_fuente("titular", 170), fill=_rgba(e.tinta), anchor="mm")
        _pegar_escalado(img, pieza, W / 2, 820, k)
        _destello(d, W / 2, 620, 46 * _salida(_p(t, FIN + 0.3, 0.5)), _rgba(e.marcador))
        a = int(255 * _p(t, FIN + 0.7, 0.4))
        d.text(
            (W / 2, 1010),
            "La nota completa, en el post",
            font=_fuente("texto", 52, peso=600),
            fill=(*_rgba(e.texto)[:3], a),
            anchor="mm",
        )
        d.text(
            (W / 2, 1090),
            HANDLE,
            font=_fuente("mono", 44),
            fill=(*_rgba(e.tinta)[:3], a),
            anchor="mm",
        )
        return img

    def cuadro(self, n: int) -> Image.Image:
        t = n / FPS
        if t < CORTE:
            img = self._escena1(t)
        elif t < FIN:
            img = self._escena2(t)
        else:
            img = self._escena3(t)
        # transiciones: barrido de color desde abajo
        for ini, color in ((CORTE - 0.35, self.e.marcador), (FIN - 0.35, self.e.fondo)):
            k = _p(t, ini, 0.35)
            if 0 < k < 1:
                ImageDraw.Draw(img).rectangle(
                    [0, int(H * (1 - _salida(k))), W, H], fill=_rgba(color)
                )
        # cinta inferior que se desplaza
        if t < CORTE or t >= FIN:
            off = int(t * 140) % 1700
            tira = self.cinta.crop((off, 0, off + W + 300, self.cinta.height)).rotate(
                -3, resample=Image.BICUBIC, expand=True
            )
            img.alpha_composite(tira, ((W - tira.width) // 2, CINTA_Y))
        img.alpha_composite(self.granos[n % 4])
        return img.convert("RGB")

    def exportar(self, destino: Path, musica: Path | None = None, ffmpeg: str = "ffmpeg") -> Path:
        destino.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{W}x{H}",
            "-r",
            str(FPS),
            "-i",
            "-",
        ]
        if musica:
            cmd += ["-i", str(musica)]
        cmd += [
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-profile:v",
            "high",
            "-movflags",
            "+faststart",
        ]
        cmd += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest"] if musica else ["-an"]
        cmd.append(str(destino))
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for n in range(int(DUR * FPS)):
            proc.stdin.write(self.cuadro(n).tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg falló al codificar el reel")
        return destino

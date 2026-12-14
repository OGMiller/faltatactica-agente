"""Pista musical original generada por código (sin samples ajenos: libre de derechos).

Beat estilo trap a 140 BPM en La menor: 808 con caída de tono, palmas, hi-hats con
redobles y un colchón de acordes. Incluye un "riser" antes del cambio de escena.
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 48000
BPM = 140
NEGRA = 60 / BPM


def _env(n: int, ataque: float, caida: float) -> np.ndarray:
    t = np.arange(n) / SR
    a = np.clip(t / max(ataque, 1e-4), 0, 1)
    return a * np.exp(-t / caida)


def _paso_bajo(x: np.ndarray, ancho: int) -> np.ndarray:
    k = np.ones(ancho) / ancho
    return np.convolve(x, k, mode="same")


def _ruido(n: int, rng) -> np.ndarray:
    return rng.uniform(-1, 1, n)


def _808(nota_hz: float, dur: float) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = nota_hz * (1 + 2.5 * np.exp(-t / 0.03))  # golpe inicial que cae al tono
    fase = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(fase) * _env(n, 0.002, dur * 0.55)
    return np.tanh(2.2 * x) * 0.9


def _palma(rng) -> np.ndarray:
    n = int(0.22 * SR)
    r = _ruido(n, rng)
    r = r - _paso_bajo(r, 6)  # quita graves
    env = np.zeros(n)
    for d in (0, 0.011, 0.022):  # tres golpes muy juntos, como manos
        i = int(d * SR)
        env[i:] += _env(n - i, 0.0005, 0.035 if d < 0.02 else 0.09)
    return r * env * 0.55


def _hat(rng, largo: float = 0.04) -> np.ndarray:
    n = int(largo * SR)
    r = _ruido(n, rng)
    r = r - _paso_bajo(r, 3)
    return r * _env(n, 0.0003, largo / 4) * 0.22


def _acorde(frecs: list[float], dur: float) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    for f in frecs:
        for desafine in (0.997, 1.003):  # sierra doble levemente desafinada
            x += 2 * ((t * f * desafine) % 1) - 1
    x = _paso_bajo(x, 40)
    env = np.minimum(1, t / 0.25) * np.minimum(1, (dur - t) / 0.3)
    return x / len(frecs) * env * 0.10


def _poner(pista: np.ndarray, sonido: np.ndarray, seg: float) -> None:
    i = int(seg * SR)
    if i >= len(pista):
        return
    fin = min(len(pista), i + len(sonido))
    pista[i:fin] += sonido[: fin - i]


def generar(destino: Path, duracion: float = 13.0, corte: float = 6.5, semilla: int = 7) -> Path:
    """Escribe un WAV estéreo de 48 kHz. `corte`: segundo del cambio de escena (riser + drop)."""
    rng = np.random.default_rng(semilla)
    n = int(duracion * SR)
    pista = np.zeros(n)
    compas = 4 * NEGRA
    # progresión La menor - Fa - Do - Sol (colchón)
    acordes = [
        [220.0, 261.63, 329.63],
        [174.61, 220.0, 261.63],
        [196.0, 261.63, 329.63],
        [196.0, 246.94, 293.66],
    ]
    bajos = [55.0, 43.65, 65.41, 49.0]
    c = 0
    t = 0.0
    while t < duracion:
        _poner(pista, _acorde(acordes[c % 4], compas), t)
        hueco = corte - 0.5 <= t + compas and t < corte  # silencio del 808 antes del drop
        if not hueco or t + 2 * NEGRA < corte - 0.5:
            _poner(pista, _808(bajos[c % 4], 1.6 * NEGRA), t)
            _poner(pista, _808(bajos[c % 4], 0.9 * NEGRA), t + 2.5 * NEGRA)
        _poner(pista, _palma(rng), t + 2 * NEGRA)
        # hi-hats en corcheas, con redoble de semicorcheas y tresillos al final del compás
        for k in range(8):
            _poner(pista, _hat(rng), t + k * NEGRA / 2)
        for k in range(4):
            _poner(pista, _hat(rng, 0.025), t + 3 * NEGRA + k * NEGRA / 4)
        if c % 2 == 1:
            for k in range(3):
                _poner(pista, _hat(rng, 0.02), t + 3.5 * NEGRA + k * NEGRA / 6)
        t += compas
        c += 1
    # riser de ruido que sube hasta el corte, e impacto en el drop
    dur_r = 1.6
    nr = int(dur_r * SR)
    r = _ruido(nr, rng)
    r = r - _paso_bajo(r, 4)
    _poner(pista, r * np.linspace(0, 1, nr) ** 2 * 0.35, corte - dur_r)
    _poner(pista, _808(41.2, 1.2) * 1.1, corte)
    # mezcla final: normalizar, fade out y estéreo levemente abierto
    pista /= np.max(np.abs(pista)) + 1e-9
    pista *= 0.85
    fade = int(1.0 * SR)
    pista[-fade:] *= np.linspace(1, 0, fade)
    retraso = int(0.012 * SR)
    der = np.concatenate([np.zeros(retraso), pista[:-retraso]]) * 0.25 + pista * 0.75
    estereo = np.stack([pista, der], axis=1)
    datos = (np.clip(estereo, -1, 1) * 32767).astype("<i2")
    destino.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(destino), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(datos.tobytes())
    return destino

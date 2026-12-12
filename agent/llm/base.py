"""Interfaz común de los proveedores LLM."""

from __future__ import annotations

import requests


class ProveedorError(Exception):
    def __init__(self, mensaje: str, reintentable: bool = False, espera: int | None = None):
        super().__init__(mensaje)
        self.reintentable = reintentable
        self.espera = espera


class SinProveedores(Exception):
    pass


class Proveedor:
    nombre = "base"

    def generar(self, sistema: str, usuario: str) -> str:  # pragma: no cover
        raise NotImplementedError


def post_json(url: str, headers: dict, cuerpo: dict, nombre: str, timeout: int = 90) -> dict:
    """POST con errores sin URL ni headers (no exponen claves)."""
    try:
        r = requests.post(url, headers=headers, json=cuerpo, timeout=timeout)
    except requests.RequestException as ex:
        raise ProveedorError(
            f"{nombre}: error de red ({type(ex).__name__})", reintentable=True
        ) from None
    if r.status_code == 429 or r.status_code >= 500:
        espera = r.headers.get("Retry-After")
        raise ProveedorError(
            f"{nombre}: HTTP {r.status_code}",
            reintentable=True,
            espera=int(espera) if espera and espera.isdigit() else None,
        )
    if r.status_code >= 400:
        raise ProveedorError(f"{nombre}: HTTP {r.status_code}")
    return r.json()

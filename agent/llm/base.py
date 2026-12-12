"""Interfaz común de los proveedores LLM."""

from __future__ import annotations

import re

import requests

from agent.util import log


class ProveedorError(Exception):
    def __init__(
        self,
        mensaje: str,
        reintentable: bool = False,
        espera: int | None = None,
        codigo: int | None = None,
        detalle: str = "",
    ):
        super().__init__(mensaje)
        self.reintentable = reintentable
        self.espera = espera
        self.codigo = codigo
        self.detalle = detalle

    @property
    def modelo_no_disponible(self) -> bool:
        """El modelo no existe, fue retirado o no tiene cuota gratis: probar otro modelo."""
        d = self.detalle.lower()
        if self.codigo == 404:
            return True
        if (
            self.codigo == 400
            and "model" in d
            and any(
                x in d
                for x in (
                    "decommission",
                    "not found",
                    "does not exist",
                    "not supported",
                    "no longer",
                )
            )
        ):
            return True
        return self.codigo == 429 and bool(re.search(r"limit:\s*0\b", d))


class SinProveedores(Exception):
    pass


class Proveedor:
    nombre = "base"

    def generar(self, sistema: str, usuario: str) -> str:  # pragma: no cover
        raise NotImplementedError


def _detalle(r: requests.Response) -> str:
    """Mensaje de error de la API (Gemini y Groq lo ponen en error.message). No trae claves."""
    try:
        err = r.json().get("error")
        texto = err.get("message", "") if isinstance(err, dict) else str(err or "")
    except ValueError:
        texto = r.text
    return re.sub(r"\s+", " ", texto).strip()[:300]


def post_json(url: str, headers: dict, cuerpo: dict, nombre: str, timeout: int = 90) -> dict:
    """POST con errores sin URL ni headers (no exponen claves)."""
    try:
        r = requests.post(url, headers=headers, json=cuerpo, timeout=timeout)
    except requests.RequestException as ex:
        raise ProveedorError(
            f"{nombre}: error de red ({type(ex).__name__})", reintentable=True
        ) from None
    if r.status_code >= 400:
        detalle = _detalle(r)
        espera = r.headers.get("Retry-After")
        raise ProveedorError(
            f"{nombre}: HTTP {r.status_code} {detalle}".strip(),
            reintentable=r.status_code == 429 or r.status_code >= 500,
            espera=int(espera) if espera and espera.isdigit() else None,
            codigo=r.status_code,
            detalle=detalle,
        )
    return r.json()


class ConModelos(Proveedor):
    """Proveedor que, si su modelo no está disponible, prueba otros de la lista de la API."""

    MAX_CAMBIOS = 4

    def __init__(self, modelo: str):
        self.modelo = modelo
        self._probados: set[str] = set()
        self._lista: list[str] | None = None

    def listar_modelos(self) -> list[str]:  # pragma: no cover - lo implementa cada proveedor
        raise NotImplementedError

    def ordenar(self, modelos: list[str]) -> list[str]:  # pragma: no cover
        raise NotImplementedError

    def llamar(self, sistema: str, usuario: str) -> str:  # pragma: no cover
        raise NotImplementedError

    def _siguiente(self) -> bool:
        if self._lista is None:
            try:
                self._lista = self.ordenar(self.listar_modelos())
            except Exception as ex:
                log.warning("%s: no se pudo listar modelos (%s)", self.nombre, type(ex).__name__)
                self._lista = []
            log.info("%s: modelos candidatos %s", self.nombre, self._lista[:8])
        for m in self._lista:
            if m not in self._probados:
                log.warning("%s: cambio de modelo %s -> %s", self.nombre, self.modelo, m)
                self.modelo = m
                return True
        return False

    def generar(self, sistema: str, usuario: str) -> str:
        for _ in range(self.MAX_CAMBIOS + 1):
            self._probados.add(self.modelo)
            try:
                return self.llamar(sistema, usuario)
            except ProveedorError as ex:
                if not ex.modelo_no_disponible:
                    raise
                log.warning("%s: modelo %s no disponible (%s)", self.nombre, self.modelo, ex)
                if not self._siguiente():
                    raise
        raise ProveedorError(f"{self.nombre}: ningún modelo disponible")

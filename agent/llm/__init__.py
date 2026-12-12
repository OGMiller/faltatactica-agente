"""Capa de proveedores LLM intercambiables: Gemini -> Groq -> IA local (opcional)."""

from __future__ import annotations

import time

from agent.llm.base import Proveedor, ProveedorError, SinProveedores
from agent.util import extraer_json, log

__all__ = ["CadenaLLM", "Proveedor", "ProveedorError", "SinProveedores", "crear_cadena"]


class CadenaLLM:
    """Prueba cada proveedor en orden. Ante 429 espera con backoff y reintenta."""

    def __init__(self, proveedores: list[Proveedor], dormir=time.sleep, esperas=(5, 20)):
        self.proveedores = proveedores
        self.dormir = dormir
        self.esperas = esperas
        self.llamadas = 0

    def json(self, sistema: str, usuario: str) -> dict:
        if not self.proveedores:
            raise SinProveedores("No hay proveedores LLM configurados")
        for prov in self.proveedores:
            for intento in range(len(self.esperas) + 1):
                try:
                    self.llamadas += 1
                    texto = prov.generar(sistema, usuario)
                    try:
                        datos = extraer_json(texto)
                        log.info(
                            "LLM: respondió %s (%s)", prov.nombre, getattr(prov, "modelo", "?")
                        )
                        return datos
                    except ValueError:
                        # ai.local y otros pueden ignorar el modo JSON: un reintento
                        if intento == 0:
                            log.warning("%s devolvió JSON inválido, reintento", prov.nombre)
                            continue
                        raise ProveedorError(f"{prov.nombre}: JSON inválido") from None
                except ProveedorError as ex:
                    if ex.reintentable and intento < len(self.esperas):
                        espera = min(ex.espera or self.esperas[intento], 60)
                        log.warning("%s: %s; espero %ds", prov.nombre, ex, espera)
                        self.dormir(espera)
                        continue
                    log.warning("%s falló: %s; paso al siguiente proveedor", prov.nombre, ex)
                    break
        raise SinProveedores("Todos los proveedores LLM fallaron")


def crear_cadena(cfg) -> CadenaLLM:
    from agent.llm.gemini import Gemini
    from agent.llm.groq import Groq
    from agent.llm.local import Local

    proveedores: list[Proveedor] = []
    if cfg.gemini_key:
        proveedores.append(Gemini(cfg.gemini_key, cfg.gemini_model))
    if cfg.groq_key:
        proveedores.append(Groq(cfg.groq_key, cfg.groq_model))
    if cfg.local_llm_url:
        proveedores.append(Local(cfg.local_llm_url, cfg.local_llm_model))
    return CadenaLLM(proveedores)

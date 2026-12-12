"""Groq (plan gratis), API compatible con OpenAI."""

from __future__ import annotations

import requests

from agent.llm.base import Proveedor, ProveedorError, post_json
from agent.util import log

BASE = "https://api.groq.com/openai/v1"


class Groq(Proveedor):
    nombre = "groq"

    def __init__(self, clave: str, modelo: str):
        self.clave = clave
        self.modelo = modelo
        self._modelo_resuelto = False

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.clave}", "Content-Type": "application/json"}

    def _resolver_modelo(self) -> bool:
        if self._modelo_resuelto:
            return False
        self._modelo_resuelto = True
        try:
            r = requests.get(f"{BASE}/models", headers=self._headers(), timeout=30)
            r.raise_for_status()
        except requests.RequestException:
            return False
        ids = [m["id"] for m in r.json().get("data", []) if m.get("active", True)]
        preferidos = [i for i in ids if "llama" in i and "70b" in i] or [
            i for i in ids if "llama" in i
        ]
        if not preferidos:
            return False
        log.warning("Modelo Groq %s no disponible; uso %s", self.modelo, preferidos[0])
        self.modelo = preferidos[0]
        return True

    def generar(self, sistema: str, usuario: str) -> str:
        cuerpo = {
            "model": self.modelo,
            "messages": [
                {"role": "system", "content": sistema},
                {"role": "user", "content": usuario},
            ],
            "temperature": 0.4,
            "response_format": {"type": "json_object"},
        }
        try:
            datos = post_json(f"{BASE}/chat/completions", self._headers(), cuerpo, self.nombre)
        except ProveedorError as ex:
            if ("HTTP 404" in str(ex) or "HTTP 400" in str(ex)) and self._resolver_modelo():
                return self.generar(sistema, usuario)
            raise
        try:
            return datos["choices"][0]["message"]["content"]
        except (KeyError, IndexError):
            raise ProveedorError("groq: respuesta vacía") from None

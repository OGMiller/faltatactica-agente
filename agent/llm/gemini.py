"""Gemini (plan gratis) vía REST. La clave va en un header, nunca en la URL."""

from __future__ import annotations

import requests

from agent.llm.base import Proveedor, ProveedorError, post_json
from agent.util import log

BASE = "https://generativelanguage.googleapis.com/v1beta"


class Gemini(Proveedor):
    nombre = "gemini"

    def __init__(self, clave: str, modelo: str):
        self.clave = clave
        self.modelo = modelo
        self._modelo_resuelto = False

    def _headers(self) -> dict:
        return {"x-goog-api-key": self.clave, "Content-Type": "application/json"}

    def _resolver_modelo(self) -> bool:
        """Si el modelo configurado no existe (Google los retira), elige el Flash más nuevo."""
        if self._modelo_resuelto:
            return False
        self._modelo_resuelto = True
        try:
            r = requests.get(f"{BASE}/models", headers=self._headers(), timeout=30)
            r.raise_for_status()
        except requests.RequestException:
            return False
        candidatos = [
            m["name"].removeprefix("models/")
            for m in r.json().get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])
            and "flash" in m["name"]
            and not any(
                x in m["name"]
                for x in ("lite", "image", "tts", "live", "audio", "exp", "preview", "thinking")
            )
        ]
        if not candidatos:
            return False
        nuevo = sorted(candidatos)[-1]
        log.warning("Modelo Gemini %s no disponible; uso %s", self.modelo, nuevo)
        self.modelo = nuevo
        return True

    def generar(self, sistema: str, usuario: str) -> str:
        cuerpo = {
            "systemInstruction": {"parts": [{"text": sistema}]},
            "contents": [{"role": "user", "parts": [{"text": usuario}]}],
            "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
        }
        try:
            datos = post_json(
                f"{BASE}/models/{self.modelo}:generateContent", self._headers(), cuerpo, self.nombre
            )
        except ProveedorError as ex:
            if "HTTP 404" in str(ex) and self._resolver_modelo():
                return self.generar(sistema, usuario)
            raise
        try:
            partes = datos["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in partes)
        except (KeyError, IndexError):
            motivo = (datos.get("promptFeedback") or {}).get("blockReason", "respuesta vacía")
            raise ProveedorError(f"gemini: {motivo}") from None

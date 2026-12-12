"""Gemini (plan gratis) vía REST. La clave va en un header, nunca en la URL."""

from __future__ import annotations

import re

import requests

from agent.llm.base import ConModelos, ProveedorError, post_json

BASE = "https://generativelanguage.googleapis.com/v1beta"
EXCLUIR = ("lite", "image", "tts", "live", "audio", "exp", "preview", "thinking", "embed", "omni")


def ordenar_gemini(nombres: list[str]) -> list[str]:
    """Prefiere el alias 'gemini-flash-latest' y luego gemini-<versión>-flash, de la más nueva."""
    flash = [n for n in nombres if "flash" in n and not any(x in n for x in EXCLUIR)]

    def clave(n: str):
        if n == "gemini-flash-latest":
            return (2, 0.0)
        m = re.fullmatch(r"gemini-(\d+(?:\.\d+)?)-flash(?:-\d+)?", n)
        return (1, float(m.group(1))) if m else (0, 0.0)

    return sorted(flash, key=clave, reverse=True)


class Gemini(ConModelos):
    nombre = "gemini"

    def __init__(self, clave: str, modelo: str):
        super().__init__(modelo)
        self.clave = clave

    def _headers(self) -> dict:
        return {"x-goog-api-key": self.clave, "Content-Type": "application/json"}

    def listar_modelos(self) -> list[str]:
        r = requests.get(
            f"{BASE}/models", headers=self._headers(), params={"pageSize": 200}, timeout=30
        )
        r.raise_for_status()
        return [
            m["name"].removeprefix("models/")
            for m in r.json().get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])
        ]

    def ordenar(self, modelos: list[str]) -> list[str]:
        return ordenar_gemini(modelos)

    def llamar(self, sistema: str, usuario: str) -> str:
        cuerpo = {
            "systemInstruction": {"parts": [{"text": sistema}]},
            "contents": [{"role": "user", "parts": [{"text": usuario}]}],
            "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
        }
        datos = post_json(
            f"{BASE}/models/{self.modelo}:generateContent", self._headers(), cuerpo, self.nombre
        )
        try:
            partes = datos["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in partes if not p.get("thought"))
        except (KeyError, IndexError):
            motivo = (datos.get("promptFeedback") or {}).get("blockReason", "respuesta vacía")
            raise ProveedorError(f"gemini: {motivo}") from None

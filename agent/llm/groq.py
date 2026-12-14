"""Groq (plan gratis), API compatible con OpenAI."""

from __future__ import annotations

import requests

from agent.llm.base import ConModelos, ProveedorError, post_json

BASE = "https://api.groq.com/openai/v1"
# Modelos de chat en orden de preferencia; se usa el primero que la API liste.
# (llama-3.3-70b-versatile fue retirado por Groq en dic-2026.)
PREFERIDOS = (
    "openai/gpt-oss-120b",
    "moonshotai/kimi-k2-instruct",
    "qwen/qwen3-32b",
    "openai/gpt-oss-20b",
    "llama-3.1-8b-instant",
)
# Modelos que no sirven para redactar (seguridad, audio, embeddings...)
EXCLUIR = (
    "guard",
    "whisper",
    "tts",
    "embed",
    "orpheus",
    "playai",
    "distil",
    "compound",
    "safeguard",
)


def ordenar_groq(ids: list[str]) -> list[str]:
    utiles = [i for i in ids if not any(x in i.lower() for x in EXCLUIR)]
    conocidos = [p for p in PREFERIDOS if p in utiles]
    otros = sorted(
        (
            i
            for i in utiles
            if i not in conocidos and any(x in i for x in ("llama", "gpt-oss", "qwen", "kimi"))
        ),
        reverse=True,
    )
    return conocidos + otros


class Groq(ConModelos):
    nombre = "groq"

    def __init__(self, clave: str, modelo: str):
        super().__init__(modelo)
        self.clave = clave

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.clave}", "Content-Type": "application/json"}

    def listar_modelos(self) -> list[str]:
        r = requests.get(f"{BASE}/models", headers=self._headers(), timeout=30)
        r.raise_for_status()
        return [m["id"] for m in r.json().get("data", []) if m.get("active", True)]

    def ordenar(self, modelos: list[str]) -> list[str]:
        return ordenar_groq(modelos)

    def llamar(self, sistema: str, usuario: str) -> str:
        cuerpo = {
            "model": self.modelo,
            "messages": [
                {"role": "system", "content": sistema},
                {"role": "user", "content": usuario},
            ],
            "temperature": 0.4,
            "response_format": {"type": "json_object"},
        }
        datos = post_json(f"{BASE}/chat/completions", self._headers(), cuerpo, self.nombre)
        try:
            return datos["choices"][0]["message"]["content"]
        except (KeyError, IndexError):
            raise ProveedorError("groq: respuesta vacía") from None

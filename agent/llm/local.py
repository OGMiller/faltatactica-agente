"""IA local opcional (Ollama del PC o ai.local del iPad), solo para pruebas en el PC.

Usa /api/chat (ai.local ignora `system` en /api/generate) y las opciones de rendimiento
del PC (num_gpu=99, num_ctx=4096). No se usa en GitHub Actions: allá no hay red local.
"""

from __future__ import annotations

from agent.llm.base import Proveedor, ProveedorError, post_json


class Local(Proveedor):
    nombre = "local"

    def __init__(self, url: str, modelo: str):
        self.url = url.rstrip("/")
        self.modelo = modelo

    def generar(self, sistema: str, usuario: str) -> str:
        cuerpo = {
            "model": self.modelo,
            "messages": [
                {"role": "system", "content": sistema},
                {"role": "user", "content": usuario},
            ],
            "stream": False,
            "format": "json",
            "keep_alive": "10m",
            "options": {"num_gpu": 99, "num_ctx": 4096, "temperature": 0.4},
        }
        datos = post_json(f"{self.url}/api/chat", {}, cuerpo, self.nombre, timeout=300)
        try:
            return datos["message"]["content"]
        except KeyError:
            raise ProveedorError("local: respuesta vacía") from None

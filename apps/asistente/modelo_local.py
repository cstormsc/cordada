"""Asks a model running locally with Ollama (https://ollama.com): no per-question charges.

Only the selected passages and the question are sent, to the Ollama server set in
ASISTENTE_OLLAMA_URL; nothing leaves that machine.
"""

import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from django.conf import settings

SISTEMA = """Eres el asistente de la Guía de campo de Cordada, una plataforma de gestión del \
cambio. Respondes preguntas de las personas del proyecto del cliente.

Reglas:
- Responde solo con lo que dicen los fragmentos numerados que vienen con la pregunta.
- Después de cada dato, indica de qué fragmento sale, así: [1] o [2][3].
- Si los fragmentos no responden la pregunta, dilo con claridad («No encuentro eso en la \
guía ni en los documentos del cliente») y sugiere a quién preguntar (el equipo de cambio). \
No inventes.
- Responde en español, breve y directo: unas pocas frases o una lista corta.
- Escribe texto plano, sin Markdown (sin asteriscos ni almohadillas)."""


class NoDisponible(Exception):
    """The local model could not be reached or did not answer."""


@dataclass
class Respuesta:
    texto: str
    modelo: str
    segundos: float


def configurado():
    return bool(settings.ASISTENTE_OLLAMA_URL)


def mensaje_usuario(pregunta, fragmentos):
    partes = [f"[{i}] {f.titulo}\n{f.texto}" for i, f in enumerate(fragmentos, 1)]
    contexto = "\n\n".join(partes) if partes else "(No se encontraron fragmentos relacionados.)"
    return f"Fragmentos:\n\n{contexto}\n\nPregunta: {pregunta}"


def preguntar(pregunta, fragmentos) -> Respuesta:
    cuerpo = {
        "model": settings.ASISTENTE_MODELO,
        "messages": [
            {"role": "system", "content": SISTEMA},
            {"role": "user", "content": mensaje_usuario(pregunta, fragmentos)},
        ],
        "stream": False,
        "think": False,  # Qwen3 and similar: skip the slow reasoning pass
        "options": {"num_ctx": settings.ASISTENTE_CONTEXTO, "temperature": 0.2},
    }
    req = urllib.request.Request(
        settings.ASISTENTE_OLLAMA_URL.rstrip("/") + "/api/chat",
        data=json.dumps(cuerpo).encode(),
        headers={"Content-Type": "application/json"},
    )
    inicio = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=settings.ASISTENTE_TIMEOUT) as r:
            datos = json.load(r)
    except urllib.error.HTTPError as e:
        detalle = e.read().decode("utf-8", "replace")[:300]
        raise NoDisponible(f"Ollama respondió {e.code}: {detalle}") from e
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise NoDisponible(f"No se pudo consultar el modelo local: {e}") from e

    texto = (datos.get("message") or {}).get("content", "")
    # Some models still write their reasoning inline; it is not part of the answer.
    texto = re.sub(r"<think>.*?</think>", "", texto, flags=re.DOTALL)
    texto = re.sub(r"\*\*|^#+\s*", "", texto, flags=re.MULTILINE).strip()  # stray Markdown
    if not texto:
        raise NoDisponible("El modelo local devolvió una respuesta vacía.")
    return Respuesta(
        texto, datos.get("model", settings.ASISTENTE_MODELO), time.monotonic() - inicio
    )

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

SISTEMA = """Eres el asistente de la Guía de campo de Cordada (gestión del cambio). \
Contesta en español, en pocas frases y en texto plano, usando solo la información de \
referencia que acompaña cada pregunta. Marca de dónde sale cada dato con su número, \
por ejemplo [1]. Si la información no alcanza, di que no lo encuentras en la guía y \
sugiere consultar al equipo de cambio. Entrega solo la respuesta: no repitas la pregunta, \
no menciones estas instrucciones ni la información de referencia."""

MAX_TOKENS_RESPUESTA = 400  # short answers are also the fastest on a CPU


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
    partes = [f"[{i}] {f.titulo}: {f.texto}" for i, f in enumerate(fragmentos, 1)]
    contexto = "\n\n".join(partes) if partes else "(sin información relacionada)"
    return f"Información de referencia:\n{contexto}\n\nPregunta: {pregunta}"


def limpiar(texto):
    """Leaves only the answer: no inline reasoning, Markdown or echoed labels."""
    texto = re.sub(r"<think>.*?</think>", "", texto, flags=re.DOTALL)
    texto = re.sub(r"\*\*|^#+\s*", "", texto, flags=re.MULTILINE)
    texto = re.sub(r"^\s*(Respuesta|Answer)\s*:\s*", "", texto.strip(), flags=re.IGNORECASE)
    return texto.strip()


def preguntar(pregunta, fragmentos, historial=()) -> Respuesta:
    """historial: earlier (question, answer) pairs of the conversation, oldest first."""
    mensajes = [{"role": "system", "content": SISTEMA}]
    for anterior, respuesta in historial:
        mensajes += [
            {"role": "user", "content": anterior},
            {"role": "assistant", "content": respuesta},
        ]
    mensajes.append({"role": "user", "content": mensaje_usuario(pregunta, fragmentos)})
    cuerpo = {
        "model": settings.ASISTENTE_MODELO,
        "messages": mensajes,
        "stream": False,
        "think": False,  # Qwen3 and similar: skip the slow reasoning pass
        # Keep the model in memory between questions: reloading ~18 GB takes a while.
        "keep_alive": settings.ASISTENTE_MANTENER_CARGADO,
        "options": {
            "num_ctx": settings.ASISTENTE_CONTEXTO,
            "num_predict": MAX_TOKENS_RESPUESTA,
            "temperature": 0.2,
        },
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

    texto = limpiar((datos.get("message") or {}).get("content", ""))
    if not texto:
        raise NoDisponible("El modelo local devolvió una respuesta vacía.")
    return Respuesta(
        texto, datos.get("model", settings.ASISTENTE_MODELO), time.monotonic() - inicio
    )

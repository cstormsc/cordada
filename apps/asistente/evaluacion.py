"""Grading of the model's answers, for the `probar_asistente` command."""

import re
import unicodedata

PALABRAS_INGLES = {
    "the", "is", "are", "and", "of", "to", "this", "that", "which", "with",
    "for", "user", "answer", "should", "it", "be", "an",
}  # fmt: skip
PALABRAS_ESPANOL = {"el", "la", "de", "que", "es", "en", "los", "las", "se", "un", "una", "y"}
MAX_PALABRAS = 70  # the instructions ask for about 60


def normalizar(texto):
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sin_tildes.lower()


def _palabras(texto):
    return re.findall(r"[a-zñ]+", normalizar(texto))


def en_espanol(texto):
    palabras = _palabras(texto)
    ingles = sum(w in PALABRAS_INGLES for w in palabras)
    espanol = sum(w in PALABRAS_ESPANOL for w in palabras)
    return espanol > ingles


def faltantes(texto, claves):
    """The items of claves the answer does not mention ("a|b": either one will do)."""
    t = normalizar(texto)
    return [c for c in claves if not any(normalizar(alt) in t for alt in c.split("|"))]


def problemas(texto, bruto="", claves=(), citas=True):
    """What is wrong with an answer, as short labels; empty when it is fine."""
    out = []
    if not en_espanol(texto):
        out.append("no está en español")
    if len(_palabras(texto)) > MAX_PALABRAS:
        out.append(f"larga ({len(_palabras(texto))} palabras)")
    if citas and not re.search(r"\[\d+\]", texto):
        out.append("sin cita")
    if falta := faltantes(texto, claves):
        out.append("no menciona: " + ", ".join(falta))
    if "<think>" in bruto or "</think>" in bruto:
        out.append("razonó (se ocultó)")
    elif bruto and "<respuesta>" not in bruto:
        out.append("sin marcas <respuesta>")
    return out

"""Asks the real local model the questions of casos.py and writes a report.

    docker compose exec web python manage.py probar_asistente
    docker compose exec web python manage.py probar_asistente --modelo gemma3:12b --limite 5

The report (informe_asistente.md, in the project folder) lists each answer, what is
wrong with it and how long it took. Questions asked here are not saved as Consultas
and do not count against anyone's daily limit.
"""

import json
import statistics
import time
import urllib.request
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.test import override_settings
from django.utils import timezone

from apps.core.models import Client
from apps.core.tenancy import tenant_context

from ... import evaluacion, fuentes, modelo_local
from ...casos import CASOS, CASOS_DE_CONDUCTA


def _modelos_instalados():
    url = settings.ASISTENTE_OLLAMA_URL.rstrip("/") + "/api/tags"
    with urllib.request.urlopen(url, timeout=10) as r:
        return [m["name"] for m in json.load(r).get("models", [])]


def _seg(ns):
    return (ns or 0) / 1e9


class Command(BaseCommand):
    help = "Prueba el asistente con el modelo local real y escribe un informe."

    def add_arguments(self, parser):
        parser.add_argument("--cliente", help="Slug del cliente (por defecto, el primero).")
        parser.add_argument("--modelo", help="Modelo de Ollama (por defecto, ASISTENTE_MODELO).")
        parser.add_argument("--limite", type=int, help="Solo las primeras N preguntas.")
        parser.add_argument("--salida", default="informe_asistente.md")

    def handle(self, *args, **opts):
        if not modelo_local.configurado():
            raise CommandError("ASISTENTE_OLLAMA_URL está vacío: configura el asistente en .env.")
        modelo = opts["modelo"] or settings.ASISTENTE_MODELO
        try:
            instalados = _modelos_instalados()
        except OSError as e:
            raise CommandError(f"No se pudo conectar con Ollama: {e}") from e
        if modelo not in instalados and f"{modelo}:latest" not in instalados:
            raise CommandError(
                f"El modelo {modelo} no está instalado. Instalados: {', '.join(instalados)}. "
                f"Descárgalo en el Mac con: ollama pull {modelo}"
            )
        cliente = (
            Client.objects.get(slug=opts["cliente"])
            if opts["cliente"]
            else Client.objects.order_by("pk").first()
        )
        if not cliente:
            raise CommandError("No hay clientes: crea uno o carga la demo (seed_demo).")

        casos = [(p, e, c, True) for p, e, c in CASOS]
        casos += [(p, None, c, False) for p, c in CASOS_DE_CONDUCTA]
        if opts["limite"]:
            casos = casos[: opts["limite"]]

        with tenant_context(cliente), override_settings(ASISTENTE_MODELO=modelo):
            lista, _no_leidos = fuentes.fuentes(cliente.slug)
            resultados = [self._caso(i, len(casos), lista, *c) for i, c in enumerate(casos, 1)]

        informe = self._informe(modelo, cliente, resultados)
        Path(opts["salida"]).write_text(informe, encoding="utf-8")
        ok = sum(not r["problemas"] for r in resultados)
        self.stdout.write(
            self.style.SUCCESS(f"\n{ok}/{len(resultados)} sin problemas. Informe: {opts['salida']}")
        )

    def _caso(self, i, total, lista, pregunta, esperado, claves, citas):
        self.stdout.write(f"[{i}/{total}] {pregunta}", ending=" ")
        self.stdout.flush()
        fragmentos = fuentes.buscar(pregunta, lista)
        titulos = [f.titulo for f in fragmentos]
        r = {"pregunta": pregunta, "titulos": titulos, "texto": "", "bruto": "", "metricas": {}}
        r["fuente_ok"] = esperado is None or any(esperado in t for t in titulos[:3])
        inicio = time.monotonic()
        try:
            resp = modelo_local.preguntar(pregunta, fragmentos)
        except modelo_local.NoDisponible as e:
            r["segundos"] = time.monotonic() - inicio
            r["problemas"] = [f"error: {e}"]
            self.stdout.write(self.style.ERROR(f"error ({r['segundos']:.0f} s): {e}"))
            return r
        r.update(texto=resp.texto, bruto=resp.bruto, metricas=resp.metricas)
        r["segundos"] = resp.segundos
        r["problemas"] = evaluacion.problemas(resp.texto, resp.bruto, claves, citas)
        if not r["fuente_ok"]:
            r["problemas"].insert(0, f"no encontró «{esperado}»")
        estado = "ok" if not r["problemas"] else "; ".join(r["problemas"])
        self.stdout.write(f"{resp.segundos:.0f} s, {estado}")
        return r

    def _informe(self, modelo, cliente, resultados):
        tiempos = [r["segundos"] for r in resultados]
        ok = sum(not r["problemas"] for r in resultados)
        tokens = [
            r["metricas"]["eval_count"] / _seg(r["metricas"]["eval_duration"])
            for r in resultados
            if r["metricas"].get("eval_duration")
        ]
        lectura = [
            r["metricas"]["prompt_eval_count"] / _seg(r["metricas"]["prompt_eval_duration"])
            for r in resultados
            if r["metricas"].get("prompt_eval_duration")
        ]
        conteo = {}
        for r in resultados:
            for p in r["problemas"]:
                clave = p.split(":")[0].split(" (")[0]
                conteo[clave] = conteo.get(clave, 0) + 1

        lineas = [
            "# Prueba del asistente",
            "",
            f"- Fecha: {timezone.localtime():%Y-%m-%d %H:%M}",
            f"- Modelo: {modelo}",
            f"- Cliente: {cliente.slug}",
            f"- Contexto: {settings.ASISTENTE_CONTEXTO} tokens; máximo de respuesta: "
            f"{modelo_local.MAX_TOKENS_RESPUESTA} tokens",
            f"- Sin problemas: {ok} de {len(resultados)}",
            f"- Tiempo por pregunta: mediana {statistics.median(tiempos):.0f} s, "
            f"máximo {max(tiempos):.0f} s (la primera incluye cargar el modelo)",
        ]
        if tokens:
            lineas.append(
                f"- Velocidad: lee {statistics.median(lectura):.0f} tokens/s y escribe "
                f"{statistics.median(tokens):.1f} tokens/s (medianas)"
            )
        if conteo:
            lineas += ["", "## Problemas más frecuentes", ""]
            lineas += [f"- {k}: {n}" for k, n in sorted(conteo.items(), key=lambda x: -x[1])]
        lineas += ["", "## Respuestas", ""]
        for i, r in enumerate(resultados, 1):
            m = r["metricas"]
            lineas += [
                f"### {i}. {r['pregunta']}",
                "",
                f"- Resultado: {'; '.join(r['problemas']) or 'ok'}",
                f"- Tiempo: {r['segundos']:.1f} s"
                + (
                    f" (carga {_seg(m.get('load_duration')):.1f} s, "
                    f"lectura {m.get('prompt_eval_count', 0)} tokens en "
                    f"{_seg(m.get('prompt_eval_duration')):.1f} s, "
                    f"respuesta {m.get('eval_count', 0)} tokens en "
                    f"{_seg(m.get('eval_duration')):.1f} s, fin: {m.get('done_reason', '?')})"
                    if m
                    else ""
                ),
                "- Fuentes: " + " · ".join(f"[{n}] {t}" for n, t in enumerate(r["titulos"], 1)),
                "",
                "Respuesta:",
                "",
                "> " + (r["texto"] or "(sin respuesta)").replace("\n", "\n> "),
                "",
            ]
            if r["bruto"] and r["bruto"].strip() != r["texto"].strip():
                lineas += [
                    "<details><summary>Salida sin limpiar</summary>",
                    "",
                    "```",
                    r["bruto"][:3000],
                    "```",
                    "",
                    "</details>",
                    "",
                ]
        return "\n".join(lineas) + "\n"

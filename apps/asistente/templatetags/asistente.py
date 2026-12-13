import re

from django import template
from django.utils.html import escape, format_html
from django.utils.safestring import mark_safe

register = template.Library()


@register.filter
def con_citas(consulta):
    """The answer as paragraphs, with each [n] turned into a small link to its source."""
    urls = {f["n"]: f for f in consulta.fuentes}

    def cita(match):
        fuente = urls.get(int(match.group(1)))
        if not fuente:
            return ""  # a number the model made up: drop it
        return format_html(
            '<sup><a href="{}" title="{}">{}</a></sup>',
            fuente["url"],
            fuente["titulo"],
            match.group(1),
        )

    parrafos = [p.strip() for p in re.split(r"\n\s*\n", consulta.respuesta) if p.strip()]
    html = "".join(
        "<p>" + re.sub(r"\[(\d+)\]", cita, escape(p)).replace("\n", "<br>") + "</p>"
        for p in parrafos
    )
    return mark_safe(html)

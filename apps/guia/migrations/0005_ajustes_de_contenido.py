"""Content decisions of the change team:

- The topic on impacts no longer names the source model, and leaves out the emotional
  aspects (mentality, attitudes and beliefs; stress and resistance).
- The sponsor is defined once, in the glossary; the topic on roles points to it.
- The "Glosario" topic is removed: the platform glossary replaces it.

Each text is replaced only while it is still the seeded one, so admin edits are kept.
"""

import importlib

from django.db import migrations

ANTERIOR = importlib.import_module("apps.guia.migrations.0003_tema_que_es_un_impacto")
SEMILLA = importlib.import_module("apps.guia.migrations.0002_seed_parte_a")

CAMBIOS_IMPACTO = [
    (
        "carga laboral, rutina diaria o nivel de estrés y resistencia.",
        "carga laboral o rutina diaria.",
    ),
    (
        "Para revisar un impacto: los 10 aspectos del impacto del cambio (Prosci)",
        "Para revisar un impacto: los aspectos del trabajo que puede tocar",
    ),
    (
        """6. Mentalidad, actitudes y creencias: la disposición que se refleja en cómo actúa.
7. Estructura de reporte: quién reporta a quién.
8. Evaluaciones de desempeño: cómo y con qué indicadores se mide su trabajo.
9. Compensación: la remuneración, monetaria y no monetaria.
10. Ubicación: dónde trabaja físicamente.""",
        """6. Estructura de reporte: quién reporta a quién.
7. Evaluaciones de desempeño: cómo y con qué indicadores se mide su trabajo.
8. Compensación: la remuneración, monetaria y no monetaria.
9. Ubicación: dónde trabaja físicamente.""",
    ),
]

PATROCINADOR_ANTES = """Patrocinador
Es único, o si hay varios, uno es el principal. Define la vocería y el liderazgo del equipo.
- Perfil: de negocio y no solo técnico, por ejemplo la vicepresidencia de finanzas, la gerencia general o la de compras. Debe poder aprobar recursos con rapidez en casos extraordinarios y estar cerca de las contrataciones.
- Funciones: vocero del cambio, respaldo al acceso del equipo de cambio, aprobación de recursos, decisión de salida a producción y reconocimiento a quienes avanzan.
- Condiciones: un acuerdo de patrocinio inicial con la dedicación mínima acordada, y un patrocinador delegado para el día a día [propuesta]."""
PATROCINADOR_DESPUES = """Patrocinador
Su definición completa (perfil, funciones y condiciones) está en el glosario: Patrocinador (Sponsor)."""


def _tema_glosario():
    return next(t for t in SEMILLA.TEMAS if t[0] == "glosario")


def _reemplazar(Tema, slug, cambios):
    tema = Tema.objects.filter(slug=slug).first()
    if not tema:
        return
    texto = tema.contenido
    for viejo, nuevo in cambios:
        texto = texto.replace(viejo, nuevo)
    if texto != tema.contenido:
        tema.contenido = texto
        tema.save(update_fields=["contenido"])


def forward(apps, schema_editor):
    Tema = apps.get_model("guia", "Tema")
    _reemplazar(Tema, ANTERIOR.SLUG, CAMBIOS_IMPACTO)
    _reemplazar(Tema, "figuras", [(PATROCINADOR_ANTES, PATROCINADOR_DESPUES)])
    slug, _titulo, contenido = _tema_glosario()
    Tema.objects.filter(slug=slug, contenido=contenido).delete()


def backward(apps, schema_editor):
    Tema = apps.get_model("guia", "Tema")
    _reemplazar(Tema, ANTERIOR.SLUG, [(n, v) for v, n in reversed(CAMBIOS_IMPACTO)])
    _reemplazar(Tema, "figuras", [(PATROCINADOR_DESPUES, PATROCINADOR_ANTES)])
    slug, titulo, contenido = _tema_glosario()
    if not Tema.objects.filter(slug=slug).exists():
        orden = Tema.objects.filter(slug="principios").values_list("orden", flat=True).first()
        Tema.objects.create(slug=slug, titulo=titulo, contenido=contenido, orden=(orden or 0) + 1)


class Migration(migrations.Migration):
    dependencies = [("guia", "0004_criterio_de_cierre_al_evaluar")]
    operations = [migrations.RunPython(forward, backward)]

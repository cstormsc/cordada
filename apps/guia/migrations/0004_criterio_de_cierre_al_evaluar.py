"""The matriz topic said the closing criterion is set when the impact is registered; the
lifecycle, the glossary and the platform set it at evaluation. Only the seeded sentence
is replaced, so an admin edit of the topic is kept."""

from django.db import migrations

ANTES = "Criterio de cierre: se define al registrar el impacto, no al final."
DESPUES = "Criterio de cierre: se define al evaluar el impacto, no al final."


def reemplazar(apps, viejo, nuevo):
    Tema = apps.get_model("guia", "Tema")
    for tema in Tema.objects.filter(contenido__contains=viejo):
        tema.contenido = tema.contenido.replace(viejo, nuevo)
        tema.save(update_fields=["contenido"])


def forward(apps, schema_editor):
    reemplazar(apps, ANTES, DESPUES)


def backward(apps, schema_editor):
    reemplazar(apps, DESPUES, ANTES)


class Migration(migrations.Migration):
    dependencies = [("guia", "0003_tema_que_es_un_impacto")]
    operations = [migrations.RunPython(forward, backward)]

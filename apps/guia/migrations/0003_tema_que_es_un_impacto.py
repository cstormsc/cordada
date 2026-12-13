from django.db import migrations

SLUG = "que-es-un-impacto"
TITULO = "¿Qué es un impacto?"
CONTENIDO = """En gestión del cambio, el impacto es el efecto concreto que una iniciativa, proceso, herramienta o decisión genera en el día a día de las personas, equipos, sistemas y operaciones de una organización al pasar de un estado actual a un estado futuro.

No se trata solo de qué cambia en el papel, sino de cómo se modifica el trabajo real y qué necesita cada grupo para adaptarse sin perder eficiencia ni generar fricción innecesaria.

¿Qué abarca el impacto del cambio?
- En las personas: cambios en roles, responsabilidades, habilidades requeridas, carga laboral, rutina diaria o nivel de estrés y resistencia.
- En los procesos: nuevas formas de ejecutar tareas, flujos de aprobación distintos, tiempos de entrega o métricas de desempeño.
- En la tecnología y herramientas: adopción de nuevos sistemas, software o interfaces que reemplazan o modifican las actuales.
- En la estructura y cultura: reasignación de equipos, nuevos líderes o ajustes en la comunicación y toma de decisiones.

Del cambio de la organización al trabajo de cada persona
El reto es traducir un cambio de la organización («implementamos un nuevo ERP») a lo que cambia en el día a día de cada persona y grupo. El mismo cambio puede afectar poco a un grupo y trastornar por completo a otro, por eso cada impacto se registra por grupo impactado. Si las personas no completan su propia transición, vuelven a la forma anterior de trabajar y el proyecto no logra el valor esperado.

Para revisar un impacto: los 10 aspectos del impacto del cambio (Prosci)
Para cada grupo, pregunta qué cambia en cada aspecto, del estado actual al futuro. Un cambio puede no tocar algunos aspectos, pero no se sabe hasta preguntarlo.
1. Procesos: los pasos que sigue la persona para lograr un resultado.
2. Sistemas: las aplicaciones y el modo en que personas y sistemas se organizan para cumplir objetivos.
3. Herramientas: los instrumentos que usa para una tarea específica, físicos o de software.
4. Roles: qué hace la persona y qué competencias necesita para hacerlo bien.
5. Comportamientos críticos: las acciones clave que se esperan de la persona o del grupo.
6. Mentalidad, actitudes y creencias: la disposición que se refleja en cómo actúa.
7. Estructura de reporte: quién reporta a quién.
8. Evaluaciones de desempeño: cómo y con qué indicadores se mide su trabajo.
9. Compensación: la remuneración, monetaria y no monetaria.
10. Ubicación: dónde trabaja físicamente.

Revisar estos aspectos ayuda a detectar impactos que el equipo del proyecto pasó por alto, a definir qué debe saber hacer cada grupo (la base de la formación) y a decidir qué medir para saber si el cambio se adoptó (la base del criterio de cierre).

Fuentes:
- https://www.projectmanager.com/es/evaluacion-del-impacto-del-cambio
- https://www.heflo.com/es/guias/gestion-del-cambio/practica-de-la-gestion-del-cambio/analisis-de-impacto-del-cambio
- https://www.item.com/es/integrated-business-planning/change-management-change-impact-analysis
- https://www.prosci.com/es/blog/definir-el-impacto-del-cambio
- https://cyfuss.com/impacto-de-la-gestion-del-cambio/
- https://bepm.academy/blog/que-es-la-gestion-del-cambio/
- https://www.youtube.com/watch?v=wQZIHQxNzK4"""


def seed(apps, schema_editor):
    """Adds the topic right before "La Matriz de Impactos", moving later topics down one."""
    Tema = apps.get_model("guia", "Tema")
    if Tema.objects.filter(slug=SLUG).exists():
        return
    matriz = Tema.objects.filter(slug="matriz").first()
    orden = matriz.orden if matriz else 0
    for tema in Tema.objects.filter(orden__gte=orden):
        tema.orden += 1
        tema.save(update_fields=["orden"])
    Tema.objects.create(slug=SLUG, titulo=TITULO, contenido=CONTENIDO, orden=orden)


def unseed(apps, schema_editor):
    apps.get_model("guia", "Tema").objects.filter(slug=SLUG).delete()


class Migration(migrations.Migration):
    dependencies = [("guia", "0002_seed_parte_a")]

    operations = [migrations.RunPython(seed, unseed)]

"""Search quality: realistic questions and the source that must come back for each.

Each case lists text that must appear in the title of one of the first three passages.
Add a case whenever the assistant answers from the wrong source.
"""

import pytest

from apps.asistente import fuentes
from apps.core.tenancy import tenant_context

pytestmark = pytest.mark.django_db

CASOS = [
    ("¿Qué es un impacto?", "Glosario: Impacto"),
    ("¿Cuándo se considera atendido un impacto?", "Glosario: Atendido"),
    ("¿Qué es la bitácora?", "Glosario: Bitácora"),
    ("¿Cuándo se define el criterio de cierre?", "Glosario: Criterio de cierre"),
    ("¿Cómo se calcula la prioridad de un impacto?", "Glosario: Prioridad"),
    ("¿Qué hace un capitán?", "Capitán"),
    ("¿Qué hace un guía?", "Guía"),
    ("¿Cuáles son los cuatro frentes?", "Los cuatro frentes"),
    ("¿Cuáles son los tiempos del marco?", "Tiempos"),
    ("¿Qué pasa en la Travesía?", "Travesía"),
    ("¿Qué significa una magnitud profunda?", "Escala: Magnitud"),
    ("¿Qué mide la severidad?", "Escala: Severidad"),
    ("¿Cuándo se deriva un ticket a TI?", "Derivado a TI"),
    ("¿Qué es un fallo grave?", "Glosario: Fallo grave"),
    ("Si solo hay que informar, ¿es comunicación o movilización?", "Regla de decisión"),
    ("¿Qué es el índice de preparación?", "Índice de preparación"),
    ("¿Quién decide la salida a producción?", "Figuras y gobierno"),
    ("¿Qué es ADKAR?", "Glosario: ADKAR"),
    ("¿Qué es un punto de barrera?", "Glosario: Punto de barrera"),
    ("¿Qué es la resistencia al cambio?", "Glosario: Resistencia al cambio"),
    ("¿Quiénes son las partes interesadas?", "Partes interesadas"),
    ("¿Qué es una actividad huérfana?", "Glosario: Huérfana"),
    ("¿Cuál es la nota mínima de un cuestionario?", "Glosario: Nota mínima"),
    ("¿Qué ceremonias tiene el marco?", "Ceremonias"),
    ("¿Cuándo sale el equipo de cambio del proyecto?", "Salida del equipo"),
    ("¿Cómo se mide la adopción?", "Adopción"),
    ("¿Qué es el diagnóstico previo?", "Diagnóstico previo"),
    ("¿Qué hace el patrocinador?", "Patrocinador"),
    ("¿Cómo funciona la cadena de soporte?", "Cadena de soporte"),
    ("¿Qué categorías de ticket existen?", "Categorías de ticket"),
    ("¿Qué tipos de evidencia de cierre hay?", "evidencia de cierre"),
    ("¿Qué es un triunfo rápido?", "Triunfos rápidos"),
    ("¿Qué son los campeones del cambio?", "Agentes de cambio"),
    ("¿Qué aspectos del trabajo puede cambiar un impacto?", "¿Qué es un impacto?"),
]


@pytest.fixture
def lista(acme):
    with tenant_context(acme):
        return fuentes.fuentes("acme")[0]


@pytest.mark.parametrize("pregunta, esperado", CASOS, ids=[c[0] for c in CASOS])
def test_question_finds_its_source(lista, pregunta, esperado):
    titulos = [f.titulo for f in fuentes.buscar(pregunta, lista)][:3]
    assert any(esperado in t for t in titulos), titulos

"""Search quality: each realistic question of casos.py finds its source in the top three."""

import pytest

from apps.asistente import fuentes
from apps.asistente.casos import CASOS
from apps.core.tenancy import tenant_context

pytestmark = pytest.mark.django_db


@pytest.fixture
def lista(acme):
    with tenant_context(acme):
        return fuentes.fuentes("acme")[0]


@pytest.mark.parametrize("pregunta, esperado, _claves", CASOS, ids=[c[0] for c in CASOS])
def test_question_finds_its_source(lista, pregunta, esperado, _claves):
    titulos = [f.titulo for f in fuentes.buscar(pregunta, lista)][:3]
    assert any(esperado in t for t in titulos), titulos

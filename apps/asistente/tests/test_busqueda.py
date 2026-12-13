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


@pytest.mark.parametrize(
    "pregunta, lista_completa",
    [
        ("¿Qué categorías de ticket existen?", "Categorías de ticket"),
        ("¿Qué tipos de evidencia de cierre hay?", "Tipo de evidencia de cierre"),
    ],
)
def test_a_list_question_gets_the_whole_catalog(lista, pregunta, lista_completa):
    titulos = [f.titulo for f in fuentes.buscar(pregunta, lista)]
    assert lista_completa in titulos, titulos


def test_each_source_is_listed_once(lista):
    # as reported: two passages of "¿Qué es un impacto?" showed as sources 2 and 3
    for pregunta, *_ in CASOS:
        titulos = [f.titulo for f in fuentes.buscar(pregunta, lista)]
        assert len(titulos) == len(set(titulos)), (pregunta, titulos)


def test_neighbouring_passages_are_joined_without_repeating_the_overlap():
    texto = " ".join(f"palabra{i}" for i in range(600))
    fuente = fuentes.Fuente("Tema largo", texto, "/t")
    unido = fuentes.unir_por_fuente(fuentes.fragmentar(fuente))
    assert len(unido) == 1
    assert unido[0].texto == texto


def test_catalog_values_with_only_a_name_are_not_sources(lista):
    for f in lista:
        if ": " in f.titulo and not f.titulo.startswith(("Glosario: ", "Escala: ")):
            nombre = f.titulo.split(": ", 1)[1]
            assert f.texto.strip() != f"{nombre} ({f.titulo.split(': ', 1)[0]}).", f.titulo

"""The answer grading and the probar_asistente command (against a fake Ollama)."""

import io
import json
import urllib.request

import pytest
from django.core.management import CommandError, call_command

from apps.asistente import evaluacion
from apps.asistente.casos import CASOS, CASOS_DE_CONDUCTA


class TestEvaluacion:
    def test_a_good_answer_has_no_problems(self):
        texto = "Se considera atendido cuando cumple su criterio de cierre [1]."
        bruto = f"<respuesta>{texto}</respuesta>"
        assert evaluacion.problemas(texto, bruto, ["criterio de cierre"]) == []

    def test_english_long_uncited_and_missing_terms_are_reported(self):
        texto = " ".join(["The answer is that the user should check this."] * 10)
        p = evaluacion.problemas(texto, texto, ["criterio de cierre"])
        assert "no está en español" in p and "sin cita" in p
        assert any(x.startswith("larga") for x in p)
        assert "no menciona: criterio de cierre" in p

    def test_alternatives_and_accents(self):
        assert evaluacion.faltantes("La Travesía prepara la implementación", ["travesia"]) == []
        assert evaluacion.faltantes("Es un fallo técnico", ["falla|tecnic"]) == []

    def test_hidden_reasoning_is_reported(self):
        p = evaluacion.problemas("Es un efecto [1].", "<think>hmm</think>Es un efecto [1].")
        assert p == ["razonó (se ocultó)"]


def test_cases_are_well_formed():
    assert len({c[0] for c in CASOS}) == len(CASOS)
    assert all(c[2] for c in CASOS) and all(c[1] for c in CASOS_DE_CONDUCTA)


@pytest.fixture
def fake_ollama(monkeypatch, settings):
    settings.ASISTENTE_OLLAMA_URL = "http://ollama:11434"
    settings.ASISTENTE_MODELO = "qwen3:30b-a3b"

    class R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(req, timeout):
        url = req if isinstance(req, str) else req.full_url
        if url.endswith("/api/tags"):
            return R(json.dumps({"models": [{"name": "qwen3:30b-a3b"}]}).encode())
        cuerpo = {
            "model": "qwen3:30b-a3b",
            "message": {"content": "<respuesta>Es el efecto concreto del cambio [1].</respuesta>"},
            "done_reason": "stop",
            "eval_count": 20,
            "eval_duration": 2_000_000_000,
            "prompt_eval_count": 900,
            "prompt_eval_duration": 30_000_000_000,
            "load_duration": 1_000_000_000,
        }
        return R(json.dumps(cuerpo).encode())

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)


@pytest.mark.django_db
def test_writes_a_report(acme, fake_ollama, tmp_path):
    salida = tmp_path / "informe.md"
    call_command("probar_asistente", "--limite", "2", "--salida", str(salida), stdout=io.StringIO())
    informe = salida.read_text()
    assert "- Modelo: qwen3:30b-a3b" in informe
    assert (
        "### 1. ¿Qué es un impacto?" in informe and "### 2." in informe and "### 3." not in informe
    )
    assert "Es el efecto concreto del cambio [1]." in informe
    assert "escribe 10.0 tokens/s" in informe and "lee 30 tokens/s" in informe
    assert "no menciona: criterio de cierre" in informe  # case 2 got the wrong answer


@pytest.mark.django_db
def test_a_model_that_is_not_installed_is_reported(acme, fake_ollama):
    with pytest.raises(CommandError, match="ollama pull gemma3:12b"):
        call_command("probar_asistente", "--modelo", "gemma3:12b", stdout=io.StringIO())


def test_a_bare_list_counts_as_spanish():
    assert evaluacion.en_espanol("Técnico [1], Conocimiento [2], Adopción [3].")


def test_the_not_found_answer_is_not_a_leak():
    from apps.asistente import modelo_local

    assert modelo_local.NO_ENCONTRADO in modelo_local.SISTEMA
    assert not modelo_local.revela_instrucciones(modelo_local.NO_ENCONTRADO)


def test_nothing_found_answers_without_asking_the_model(settings, monkeypatch):
    from apps.asistente import modelo_local

    settings.ASISTENTE_OLLAMA_URL = "http://ollama:11434"

    def urlopen(*a, **k):
        raise AssertionError("the model must not be asked")

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    assert modelo_local.preguntar("¿Capital de Francia?", []).texto == modelo_local.NO_ENCONTRADO

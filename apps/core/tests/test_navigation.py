import re

import pytest

from apps.core.models import Role

pytestmark = pytest.mark.django_db


def _menu(html):
    nav = html[html.index('id="sidenav"') : html.index("</nav>", html.index('id="sidenav"'))]
    return re.findall(r'class="sidenav-link"[^>]*>.*?<span>([^<]+)</span>', nav, re.S)


def test_menu_follows_the_order_of_the_work(client, member, acme):
    user, _ = member(Role.ADMINISTRACION, client=acme, email="admin@example.com")
    client.force_login(user)
    html = client.get("/c/acme/").content.decode()
    assert _menu(html) == [
        "Inicio",
        "Matriz de Impactos",
        "Ruta",
        "Línea de tiempo",
        "Ascenso y Aprendizaje",
        "Formularios",
        "Bitácora",
        "Dashboard",
        "Guía de campo",
        "Configuración",
    ]
    # The home cards list the modules in the same order; the timeline is a view of the
    # route, with a menu entry but no card of its own.
    cards = re.findall(r'<a class="card card-icon"[^>]*>.*?<strong>([^<]+)</strong>', html, re.S)
    assert cards == [m for m in _menu(html)[1:-1] if m != "Línea de tiempo"]


def test_menu_marks_the_current_module(client, member, acme):
    user, _ = member(Role.EQUIPO_CAMBIO, client=acme, email="equipo@example.com")
    client.force_login(user)
    html = client.get("/c/acme/ruta/").content.decode()
    pattern = r'class="sidenav-link" aria-current="page"[^>]*>.*?<span>([^<]+)'
    current = re.findall(pattern, html, re.S)
    assert current == ["Ruta"]

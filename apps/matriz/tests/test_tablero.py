import datetime
import re

import pytest

from apps.core.models import Role
from apps.matriz.models import Estado, Transicion

pytestmark = pytest.mark.django_db

URL = "/c/acme/matriz/"  # the board is the default view


def column(body, estado):
    """HTML of one board column."""
    match = re.search(
        rf'<section class="kcol[^"]*" data-estado="{estado}".*?</section>', body, re.S
    )
    return match.group(0)


def test_cards_land_in_their_state_column(client, equipo, make_impacto):
    make_impacto(titulo="Uno propuesto")
    make_impacto(complete=True, titulo="Uno en atención", estado=Estado.EN_ATENCION)
    client.force_login(equipo)
    body = client.get(URL).content.decode()
    assert "Uno propuesto" in column(body, "propuesto")
    assert "Uno en atención" in column(body, "en_atencion")
    assert "Uno en atención" not in column(body, "propuesto")
    assert 'class="container wide"' in body  # all columns fit on a laptop screen


def test_finished_columns_start_folded_and_stay_drop_targets(client, equipo, make_impacto):
    make_impacto(complete=True, titulo="Ya cerrado", estado=Estado.CERRADO)
    client.force_login(equipo)
    body = client.get(URL).content.decode()
    folded = re.findall(r'<section class="kcol collapsible collapsed" data-estado="(\w+)"', body)
    assert folded == ["cerrado", "reabierto", "descartado"]  # Reabierto only while empty
    cerrado = column(body, "cerrado")
    assert "Ya cerrado" in cerrado and 'class="kcol-cards" data-estado="cerrado"' in cerrado
    assert "kcol-impacto-" in cerrado


def test_reabierto_stays_open_when_it_has_cards(client, equipo, make_impacto):
    make_impacto(complete=True, titulo="Vuelve", estado=Estado.REABIERTO)
    client.force_login(equipo)
    body = client.get(URL).content.decode()
    assert '<section class="kcol collapsible" data-estado="reabierto"' in body
    assert "Vuelve" in column(body, "reabierto")


def test_editor_cards_carry_allowed_moves(client, equipo, make_impacto):
    make_impacto(estado=Estado.ATENDIDO)
    client.force_login(equipo)
    body = client.get(URL).content.decode()
    assert 'data-editable="1"' in body
    assert 'data-allowed="cerrado,reabierto"' in body
    assert 'data-needs-reason="reabierto"' in body


def test_board_flags(client, equipo, make_impacto):
    make_impacto(
        complete=True,
        estado=Estado.EVALUADO,
        severidad=4,
        fecha_compromiso=datetime.date(2020, 1, 1),
    )
    client.force_login(equipo)
    card = column(client.get(URL).content.decode(), "evaluado")
    assert "Extrema" in card and "Descubierto" in card and "overdue" in card


def test_filters_apply_to_the_board(client, equipo, make_impacto):
    make_impacto(titulo="Coincide")
    make_impacto(titulo="Otro")
    client.force_login(equipo)
    body = client.get(f"{URL}?q=coinc").content.decode()
    assert "Coincide" in body and "Otro" not in body


def test_htmx_refresh_returns_only_the_board(client, equipo):
    client.force_login(equipo)
    body = client.get(URL, HTTP_HX_REQUEST="true").content.decode()
    assert body.lstrip().startswith('<div id="board"')


def test_sponsor_sees_a_read_only_board(client, member, acme, make_impacto):
    impacto = make_impacto(complete=True)
    sponsor, _ = member(Role.PATROCINADOR, client=acme, email="pmo@example.com")
    client.force_login(sponsor)
    body = client.get(URL).content.decode()
    assert "data-editable" not in body and "data-allowed" not in body
    response = client.post(f"/c/acme/matriz/{impacto.numero}/mover/", {"hacia": "evaluado"})
    assert response.status_code == 403
    impacto.refresh_from_db()
    assert impacto.estado == Estado.PROPUESTO


def test_roles_without_matrix_view(client, member, acme):
    captain, _ = member(Role.CAPITAN, client=acme, email="cap@example.com")
    client.force_login(captain)
    assert client.get(URL).url == f"{URL}nuevo/"  # proposers land on their proposal form
    leader, _ = member(Role.LIDER_AREA, client=acme, email="lider@example.com")
    client.force_login(leader)
    assert client.get(URL).status_code == 403
    assert client.get(f"{URL}lista/").status_code == 403


def test_board_is_the_default_and_list_comes_second(client, equipo):
    client.force_login(equipo)
    body = client.get(URL).content.decode()
    assert 'data-move-url="' in body  # the board
    toggle = body.split('class="segmented"')[1].split("</nav>")[0]
    assert toggle.index("Tablero") < toggle.index("Lista")
    assert f'href="{URL}lista/"' in toggle
    assert client.get(f"{URL}lista/").status_code == 200
    home = client.get("/c/acme/").content.decode()
    assert f'href="{URL}"' in home


def test_old_board_address_redirects_with_its_filters(client, equipo):
    client.force_login(equipo)
    response = client.get("/c/acme/matriz/tablero/?prioridad=1")
    assert response.status_code == 301 and response.url == f"{URL}?prioridad=1"


class TestMove:
    def url(self, impacto):
        return f"/c/acme/matriz/{impacto.numero}/mover/"

    def test_valid_move(self, client, equipo, make_impacto):
        impacto = make_impacto(complete=True)
        client.force_login(equipo)
        data = client.post(self.url(impacto), {"hacia": "evaluado"}).json()
        assert data == {"ok": True, "message": "IMP-001: Evaluado.", "warning": None}
        impacto.refresh_from_db()
        assert impacto.estado == Estado.EVALUADO

    def test_missing_fields_are_reported(self, client, equipo, make_impacto):
        impacto = make_impacto()
        client.force_login(equipo)
        response = client.post(self.url(impacto), {"hacia": "evaluado"})
        assert response.status_code == 200
        assert "Faltan campos" in response.json()["errors"][0]

    def test_reason_is_required_and_recorded(self, client, equipo, make_impacto, acme):
        impacto = make_impacto()
        client.force_login(equipo)
        assert client.post(self.url(impacto), {"hacia": "descartado"}).json()["ok"] is False
        client.post(self.url(impacto), {"hacia": "descartado", "motivo": "Duplicado de IMP-002"})
        impacto.refresh_from_db()
        assert impacto.estado == Estado.DESCARTADO
        from apps.core.tenancy import tenant_context

        with tenant_context(acme):
            assert Transicion.objects.get().motivo == "Duplicado de IMP-002"

    def test_disallowed_move(self, client, equipo, make_impacto):
        impacto = make_impacto()
        client.force_login(equipo)
        assert client.post(self.url(impacto), {"hacia": "cerrado"}).json()["ok"] is False

    def test_requires_post(self, client, equipo, make_impacto):
        impacto = make_impacto()
        client.force_login(equipo)
        assert client.get(self.url(impacto)).status_code == 405


@pytest.mark.parametrize("view", ["", "lista/"])
def test_create_button_only_for_who_can_create(client, equipo, member, acme, view):
    sponsor, _ = member(Role.PATROCINADOR, client=acme, email="sponsor@example.com")
    client.force_login(sponsor)
    body = client.get(URL + view).content.decode()
    assert "/c/acme/matriz/nuevo/" not in body
    assert client.get(URL + "nuevo/").status_code == 403
    client.force_login(equipo)
    assert "Nuevo impacto" in client.get(URL + view).content.decode()


def test_detail_reason_field_belongs_to_its_button(client, equipo, make_impacto):
    # as reported: a bare "Motivo" box sat between two buttons and read as shared
    impacto = make_impacto()
    client.force_login(equipo)
    body = client.get(f"{URL}{impacto.numero}/").content.decode()
    assert "Motivo para «Descartar»" in body
    assert 'placeholder="Motivo"' not in body

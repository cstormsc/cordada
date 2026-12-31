import datetime
import json
import re

import pytest

from apps.catalogs.models import GrupoImpactado, SystemCatalogItem
from apps.core.models import Membership, Role
from apps.core.tenancy import tenant_context
from apps.ruta import linea
from apps.ruta.models import Actividad, EstadoActividad

pytestmark = pytest.mark.django_db

URL = "/c/acme/ruta/linea/"
D = datetime.date
TODAY = D(2026, 12, 10)


def catalog(kind, code):
    return SystemCatalogItem.objects.get(catalog=kind, code=code)


@pytest.fixture
def make_actividad(acme, equipo):
    def make(grupos=(), **kwargs):
        data = {
            "titulo": "Reunión de equipo",
            "frente": catalog("frente", "comunicacion"),
            "fecha_planificada": D(2026, 12, 1),
            "registrado_por": equipo,
        }
        data.update(kwargs)
        with tenant_context(acme):
            actividad = Actividad.objects.create(**data)
            actividad.grupos.set(grupos)
        return actividad

    return make


@pytest.fixture
def as_role(client, member, acme):
    def login(role, email=None):
        user, _ = member(role, client=acme, email=email or f"{role}@example.com")
        client.force_login(user)
        return user

    return login


def data_of(body):
    match = re.search(r'<script id="tl-data" type="application/json">(.*?)</script>', body, re.S)
    return json.loads(match.group(1))


class TestItem:
    def item(self, actividad, user=None):
        return linea.item(actividad, today=TODAY, user=user, client_slug="acme")

    def test_done_late_is_a_filled_dot_with_its_delay(self, make_actividad):
        i = self.item(make_actividad(estado=EstadoActividad.COMPLETADO, fecha_real=D(2026, 12, 4)))
        assert (i["tono"], i["hecha"], i["delay"], i["when"]) == ("ok", True, 3, D(2026, 12, 4))

    def test_overdue_counts_days_to_today(self, make_actividad):
        i = self.item(make_actividad(estado=EstadoActividad.EN_CURSO))
        assert (i["tono"], i["atrasada"], i["delay"]) == ("bad", True, 9)

    @pytest.mark.parametrize(
        ("plan", "estado", "tono"),
        [
            (D(2026, 12, 15), EstadoActividad.NO_INICIADO, "warn"),  # due within a week
            (D(2027, 1, 20), EstadoActividad.EN_CURSO, "blue"),
            (D(2027, 1, 20), EstadoActividad.NO_INICIADO, "gray"),
        ],
    )
    def test_upcoming(self, make_actividad, plan, estado, tono):
        assert self.item(make_actividad(fecha_planificada=plan, estado=estado))["tono"] == tono

    def test_unplanned_sits_on_its_real_date(self, make_actividad):
        i = self.item(
            make_actividad(
                fecha_planificada=None,
                no_planificada=True,
                estado=EstadoActividad.COMPLETADO,
                fecha_real=D(2026, 12, 2),
            )
        )
        assert i["no_planificada"] and i["when"] == D(2026, 12, 2) and i["delay"] == 0


class TestTimeline:
    def build(self, acts, fecha_cima=None):
        tiempos = SystemCatalogItem.objects.filter(catalog="tiempo").order_by("order")
        frentes = SystemCatalogItem.objects.filter(catalog="frente").order_by("order")
        return linea.timeline(
            acts,
            todas=acts,
            frentes=frentes,
            tiempos=tiempos,
            today=TODAY,
            fecha_cima=fecha_cima,
            user=None,
            client_slug="acme",
        )

    def test_calendar_lanes_and_stages(self, make_actividad):
        acts = [
            make_actividad(
                fecha_planificada=D(2026, 10, 20), tiempo=catalog("tiempo", "horizonte")
            ),
            make_actividad(
                fecha_planificada=D(2026, 12, 20),
                tiempo=catalog("tiempo", "cumbre"),
                frente=catalog("frente", "formacion"),
            ),
            make_actividad(fecha_planificada=None, titulo="Sin fecha"),
        ]
        t = self.build(acts, fecha_cima=D(2027, 1, 15))
        data = t["data"]
        # Whole months, wide enough for every date and the summit.
        assert (data["start"], data["end"], data["cima"]) == (
            "2026-10-01",
            "2027-02-01",
            "2027-01-15",
        )
        assert [lane["name"] for lane in data["lanes"]] == ["Comunicación", "Formación"]
        assert [(p["name"], p["start"], p["end"]) for p in data["phases"]] == [
            ("Horizonte", "2026-10-01", "2026-12-20"),
            ("Cumbre", "2026-12-20", "2027-02-01"),
        ]
        assert [i["titulo"] for i in t["sin_fecha"]] == ["Sin fecha"]
        assert len(data["items"]) == 2

    def test_agenda_marks_stage_week_and_today(self, make_actividad):
        acts = [
            make_actividad(fecha_planificada=D(2026, 12, 1), tiempo=catalog("tiempo", "travesia")),
            make_actividad(fecha_planificada=D(2026, 12, 14), tiempo=catalog("tiempo", "travesia")),
        ]
        rows = self.build(acts)["agenda"]
        assert rows[0]["phase"] == "Travesía" and rows[0]["week"] == D(2026, 11, 30)
        assert "hoy" not in rows[0] and rows[1]["hoy"] and rows[1]["week"] == D(2026, 12, 14)


class TestView:
    def test_page_draws_the_route(self, client, equipo, make_actividad, acme):
        make_actividad(titulo="Lanzamiento")
        acme.fecha_cima = D(2027, 1, 15)
        acme.save()
        client.force_login(equipo)
        body = client.get(URL).content.decode()
        data = data_of(body)
        assert [i["titulo"] for i in data["items"]] == ["Lanzamiento"]
        assert data["cima"] == "2027-01-15"
        assert 'class="tl-agenda-row' in body  # the list for phones and screen readers
        assert "Falta la fecha de cima" not in body

    def test_missing_summit_date_is_pointed_out(self, client, member, acme, make_actividad):
        make_actividad()
        admin, _ = member(Role.ADMINISTRACION, client=acme, email="admin@example.com")
        client.force_login(admin)
        body = client.get(URL).content.decode()
        assert "Falta la fecha de cima" in body and "/c/acme/configuracion/proyecto/" in body

    def test_only_mine(self, client, equipo, make_actividad):
        make_actividad(titulo="Mía", responsable=equipo)
        make_actividad(titulo="De otra persona")
        client.force_login(equipo)
        data = data_of(client.get(f"{URL}?mias=on").content.decode())
        assert [i["titulo"] for i in data["items"]] == ["Mía"]
        assert data["items"][0]["mia"] is True

    def test_captain_sees_only_their_groups(self, client, as_role, make_actividad, acme):
        with tenant_context(acme):
            mio = GrupoImpactado.objects.create(name="Sucursal Norte")
            otro = GrupoImpactado.objects.create(name="Sucursal Sur")
        make_actividad(titulo="Para el norte", grupos=[mio])
        make_actividad(titulo="Para el sur", grupos=[otro])
        captain = as_role(Role.CAPITAN)
        with tenant_context(acme):
            Membership.objects.get(user=captain).grupos.set([mio])
        body = client.get(URL).content.decode()
        assert "Para el norte" in body and "Para el sur" not in body

    @pytest.mark.parametrize("role", [Role.EQUIPO_TECNICO, Role.LIDER_AREA])
    def test_roles_without_ruta(self, client, as_role, role):
        as_role(role)
        assert client.get(URL).status_code == 403

    def test_menu_entry_after_ruta(self, client, equipo):
        client.force_login(equipo)
        body = client.get(URL).content.decode()
        nav = body[body.index('id="sidenav"') : body.index("</nav>", body.index('id="sidenav"'))]
        links = re.findall(r'class="sidenav-link"([^>]*)>.*?<span>([^<]+)</span>', nav, re.S)
        titles = [t for _, t in links]
        assert titles[titles.index("Ruta") + 1] == "Línea de tiempo"
        current = [t for attrs, t in links if 'aria-current="page"' in attrs]
        assert current == ["Línea de tiempo"]


class TestDashboardStrip:
    def test_positions_and_counts(self, make_actividad):
        acts = [
            make_actividad(fecha_planificada=D(2026, 10, 1), tiempo=catalog("tiempo", "horizonte")),
            make_actividad(
                fecha_planificada=D(2026, 11, 1),
                estado=EstadoActividad.COMPLETADO,
                fecha_real=D(2026, 11, 1),
            ),
        ]
        t = linea.timeline(
            acts,
            todas=acts,
            frentes=SystemCatalogItem.objects.filter(catalog="frente"),
            tiempos=SystemCatalogItem.objects.filter(catalog="tiempo"),
            today=TODAY,
            fecha_cima=D(2026, 12, 20),
            user=None,
            client_slug="acme",
        )
        s = linea.strip(t)  # October to December: 92 days
        assert (s["total"], s["hechas"], s["atrasadas"], s["cima_dias"]) == (2, 1, 1, 10)
        assert [d["left"] for d in s["dots"]] == [0.0, 33.7]
        assert s["phases"] == [{"name": "Horizonte", "left": 0.0, "width": 100.0}]

    def test_on_the_dashboard(self, client, equipo, make_actividad, acme):
        client.force_login(equipo)
        assert 'data-mod="linea"' not in client.get("/c/acme/dashboard/").content.decode()
        make_actividad()
        acme.fecha_cima = D(2099, 1, 1)
        acme.save()
        body = client.get("/c/acme/dashboard/").content.decode()
        main = body[body.index('data-col="main"') :]
        assert main.index('data-mod="linea"') < main.index('data-mod="avance"')
        assert "0</strong> de 1 actividades hechas" in body and "cima en" in body
        assert "/c/acme/ruta/linea/" in body

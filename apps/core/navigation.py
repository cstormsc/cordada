"""The module list a member sees: shared by the client home and the side navigation."""

from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from .models import Module
from .permissions import Action, can_configure, role_actions, visible_modules

DESCRIPTIONS = {
    Module.MATRIZ: _("El mapa del terreno: impactos, riesgos y prioridades"),
    Module.RUTA: _("Las actividades del ascenso, planificadas y hechas"),
    Module.BITACORA: _("Lo que pasa en la travesía: tickets y consultas"),
    Module.FORMULARIOS: _("¿Listos para subir? Verificación de competencias"),
    Module.APRENDIZAJE: _("Cursos para prepararse antes de subir"),
    Module.DASHBOARD: _("El altímetro: indicadores y alertas"),
    Module.GUIA: _("Metodología, escalas, plantillas y documentos"),
}

# The order the work happens in: map the impacts, plan the route, prepare people,
# verify they are ready, support them after go-live, follow the indicators. The field
# guide is reference material for every step, so it goes apart, last.
ORDER = [
    Module.MATRIZ,
    Module.RUTA,
    Module.APRENDIZAJE,
    Module.FORMULARIOS,
    Module.BITACORA,
    Module.DASHBOARD,
    Module.GUIA,
]
REFERENCE = {Module.GUIA}

# Main page of each module; the namespace marks the module as current in the navigation.
ENTRY = {
    Module.MATRIZ: "matriz:tablero",
    Module.RUTA: "ruta:tablero",
    Module.BITACORA: "bitacora:index",
    Module.FORMULARIOS: "formularios:index",
    Module.APRENDIZAJE: "aprendizaje:index",
    Module.DASHBOARD: "dashboard:index",
    Module.GUIA: "guia:index",
}


def module_links(membership):
    """One entry per module this member can open: {module, title, desc, url_name}.

    Area leaders only do the practical evaluation, not the questionnaires; a member who
    cannot read the matrix can still propose an impact.
    """
    role = membership.role
    form_actions = role_actions(role, Module.FORMULARIOS)
    links = []
    for module in sorted(map(Module, visible_modules(membership)), key=ORDER.index):
        title, desc, url_name = module.label, DESCRIPTIONS[module], ENTRY[module]
        if module == Module.MATRIZ and Action.VIEW not in role_actions(role, Module.MATRIZ):
            title = _("Proponer un impacto")
            desc = _("Avisa al equipo de cambio de algo que cambia para las personas")
            url_name = "matriz:crear"
        elif module == Module.FORMULARIOS and not {Action.EDIT, Action.DESIGN} & form_actions:
            if Action.LEADER_EVAL not in form_actions:
                continue
            title, desc = _("Evaluación práctica"), _("Evalúa a tu equipo")
            url_name = "formularios:evaluar_index"
        elif module == Module.APRENDIZAJE and not {Action.EDIT, Action.DESIGN} & role_actions(
            role, Module.APRENDIZAJE
        ):
            continue
        links.append(
            {
                "module": module,
                "title": title,
                "desc": desc,
                "url_name": url_name,
                "reference": module in REFERENCE,
            }
        )
    return links


def nav(request):
    """Context processor: the side navigation of a client's pages."""
    client = getattr(request, "client", None)
    membership = getattr(request, "membership", None)
    if client is None or membership is None:
        return {}
    match = getattr(request, "resolver_match", None)
    current = match.namespace if match else ""
    on_timeline = current == Module.RUTA and match.url_name == "linea"
    items = []
    for link in module_links(membership):
        items.append(
            {
                **link,
                "href": reverse(link["url_name"], args=[client.slug]),
                "active": current == link["module"] and not on_timeline,
            }
        )
        if link["module"] == Module.RUTA:
            # The whole project on one calendar: a view of the route, with its own entry.
            items.append(
                {
                    "module": Module.RUTA,
                    "icon": "linea",
                    "title": _("Línea de tiempo"),
                    "desc": _("Todo el proyecto en un calendario: actividades, fases y cima"),
                    "href": reverse("ruta:linea", args=[client.slug]),
                    "active": on_timeline,
                    "reference": False,
                }
            )
    return {
        "nav_modules": items,
        "nav_home_active": bool(match and match.url_name == "client_home"),
        "nav_can_configure": can_configure(membership),
        "nav_config_active": current == "catalogs",
    }

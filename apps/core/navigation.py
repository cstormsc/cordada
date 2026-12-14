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
    for module in visible_modules(membership):
        module = Module(module)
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
        links.append({"module": module, "title": title, "desc": desc, "url_name": url_name})
    return links


def nav(request):
    """Context processor: the side navigation of a client's pages."""
    client = getattr(request, "client", None)
    membership = getattr(request, "membership", None)
    if client is None or membership is None:
        return {}
    match = getattr(request, "resolver_match", None)
    current = match.namespace if match else ""
    items = [
        {
            **link,
            "href": reverse(link["url_name"], args=[client.slug]),
            "active": current == link["module"],
        }
        for link in module_links(membership)
    ]
    return {
        "nav_modules": items,
        "nav_home_active": bool(match and match.url_name == "client_home"),
        "nav_can_configure": can_configure(membership),
        "nav_config_active": current == "catalogs",
    }

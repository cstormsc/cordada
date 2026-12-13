import re
import uuid

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.decorators import client_permission_required
from apps.core.models import Module
from apps.core.permissions import Action, can_configure

from . import fuentes, modelo_local
from .models import Consulta

MAX_PREGUNTA = 500
TURNOS_DE_CONTEXTO = 2  # earlier exchanges sent with a follow-up; more is slower on a CPU
CITA = re.compile(r"\[\d+\]")  # a real answer cites a passage
PALABRA = re.compile(r"[^\W\d_]{3,}")  # a question has at least one word of three letters


def _sesion_key(request):
    return f"asistente_conversacion_{request.client.pk}"


def _conversacion(request):
    """The chat on screen, kept in the session until "Nueva conversación"."""
    key = _sesion_key(request)
    if key not in request.session:
        request.session[key] = str(uuid.uuid4())
    return uuid.UUID(request.session[key])


def _mensajes(request):
    """This person's turns in the current chat, oldest first."""
    qs = Consulta.objects.filter(usuario=request.user, conversacion=_conversacion(request))
    return list(qs.order_by("fecha", "pk"))


def _usadas_hoy(request):
    return Consulta.objects.filter(
        usuario=request.user, fecha__date=timezone.localdate(), error=""
    ).count()


def _contexto(request, **extra):
    _lista, no_leidos = fuentes.fuentes(request.client.slug)
    return {
        "configurado": modelo_local.configurado(),
        "modelo": settings.ASISTENTE_MODELO,
        "mensajes": _mensajes(request),
        "no_leidos": no_leidos,
        "limite": settings.ASISTENTE_LIMITE_DIARIO,
        "usadas": _usadas_hoy(request),
        "puede_ver_historial": can_configure(request.membership),
        "max_pregunta": MAX_PREGUNTA,
        **extra,
    }


@client_permission_required(Module.GUIA, Action.VIEW)
def index(request, client_slug):
    return render(request, "asistente/index.html", _contexto(request))


def _responder(request, pregunta):
    """Returns (consulta or None, error message or "")."""
    if not modelo_local.configurado():
        return None, _("El asistente no está configurado en este servidor.")
    if not pregunta:
        return None, _("Escribe una pregunta.")
    if not PALABRA.search(pregunta):
        # "¿Qu", sent by mistake: not worth a turn of the daily limit
        return None, _("Tu pregunta parece incompleta. Escríbela completa y envíala de nuevo.")
    if len(pregunta) > MAX_PREGUNTA:
        return None, _("La pregunta es muy larga (máximo %(n)s caracteres).") % {"n": MAX_PREGUNTA}
    if _usadas_hoy(request) >= settings.ASISTENTE_LIMITE_DIARIO:
        return None, _("Llegaste al máximo de %(n)s preguntas por hoy.") % {
            "n": settings.ASISTENTE_LIMITE_DIARIO
        }

    lista, _no_leidos = fuentes.fuentes(request.client.slug)
    historial, anterior = [], ""
    # Only a follow-up ("¿y quién lo hace?") gets the earlier turns. A question that names
    # its own term starts a new topic: with the earlier turns the model may answer the old
    # question again. Turns with no cited answer (not found, failures) are left out too.
    if not fuentes.nombra_un_termino(pregunta, lista):
        anteriores = [m for m in _mensajes(request) if not m.error and CITA.search(m.respuesta)]
        historial = [(m.pregunta, m.respuesta) for m in anteriores[-TURNOS_DE_CONTEXTO:]]
        # The previous question also helps the search, with less weight.
        anterior = historial[-1][0] if historial else ""

    fragmentos = fuentes.buscar(pregunta, lista, contexto=anterior)
    consulta = Consulta(
        usuario=request.user,
        conversacion=_conversacion(request),
        pregunta=pregunta,
        modelo=settings.ASISTENTE_MODELO,
    )
    consulta.fuentes = [
        {"n": i, "titulo": f.titulo, "url": f.url} for i, f in enumerate(fragmentos, 1)
    ]
    try:
        r = modelo_local.preguntar(pregunta, fragmentos, historial)
    except modelo_local.NoDisponible as e:
        consulta.error = str(e)
        consulta.save()
        return consulta, _("El asistente no respondió. Intenta de nuevo en un momento.")
    consulta.respuesta, consulta.modelo, consulta.segundos = r.texto, r.modelo, r.segundos
    consulta.save()
    return consulta, ""


@client_permission_required(Module.GUIA, Action.VIEW)
@require_POST
def preguntar(request, client_slug):
    pregunta = request.POST.get("pregunta", "").strip()
    consulta, error = _responder(request, pregunta)
    if request.htmx:
        return render(
            request,
            "asistente/_mensaje.html",
            {"m": consulta, "error": error, "pregunta": pregunta},
        )
    if error and not consulta:
        from django.contrib import messages

        messages.error(request, error)
    return redirect(reverse("asistente:index", args=[client_slug]) + "#ultimo")


@client_permission_required(Module.GUIA, Action.VIEW)
@require_POST
def nueva(request, client_slug):
    request.session[_sesion_key(request)] = str(uuid.uuid4())
    return redirect(reverse("asistente:index", args=[client_slug]))


@client_permission_required(Module.GUIA, Action.VIEW)
@require_POST
def valorar(request, client_slug, pk):
    consulta = get_object_or_404(Consulta.objects, pk=pk, usuario=request.user)
    consulta.util = request.POST.get("util") == "1"
    consulta.save(update_fields=["util"])
    if request.htmx:
        return render(request, "asistente/_valoracion.html", {"consulta": consulta})
    return redirect(reverse("asistente:index", args=[client_slug]))


@client_permission_required(Module.GUIA, Action.VIEW)
def historial(request, client_slug):
    """Every question of the client, to review answers and usage (Administración)."""
    if not can_configure(request.membership):
        raise PermissionDenied
    consultas = Consulta.objects.select_related("usuario")
    resumen = consultas.aggregate(
        total=Count("pk"),
        utiles=Count("pk", filter=Q(util=True)),
        no_utiles=Count("pk", filter=Q(util=False)),
        errores=Count("pk", filter=~Q(error="")),
    )
    return render(
        request, "asistente/historial.html", {"consultas": consultas[:200], "resumen": resumen}
    )

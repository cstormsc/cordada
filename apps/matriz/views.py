from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.catalogs.models import GrupoImpactado
from apps.core.attachments import file_response
from apps.core.decorators import client_member_required
from apps.core.models import Module
from apps.core.permissions import Action, can

from . import dependencias, export, workflow
from .forms import (
    AdjuntoForm,
    ComentarioForm,
    FiltroForm,
    FotoForm,
    ImpactoForm,
    PriorityOverrideForm,
    ProposalForm,
)
from .models import ACTIVE_STATES, Adjunto, Dependencia, Estado, Foto, Impacto, sin_criterio_q


def _can(request, action):
    return can(request.user, request.client, Module.MATRIZ, action, membership=request.membership)


def _require(request, action):
    if not _can(request, action):
        raise PermissionDenied


def _get_impacto(request, numero):
    """Only viewers open impacts. Proposers follow theirs from the proposal form (state only)."""
    if not _can(request, Action.VIEW):
        raise Http404
    return get_object_or_404(
        Impacto.objects.select_related(
            "grupo", "tipo", "tiempo", "origen", "responsable", "registrado_por"
        ),
        numero=numero,
    )


def _viewers_only(request, client_slug):
    """Proposers who open the matrix land on their proposal form; others without access get 403."""
    if not _can(request, Action.VIEW):
        if _can(request, Action.PROPOSE):
            return redirect("matriz:crear", client_slug=client_slug)
        raise PermissionDenied
    return None


@client_member_required
def index(request, client_slug):
    if response := _viewers_only(request, client_slug):
        return response
    filtro = FiltroForm(request.GET or None)
    impactos = dependencias.with_blocked(
        filtro.filter(Impacto.objects.select_related("grupo", "tipo", "tiempo", "responsable"))
    )
    all_impactos = Impacto.objects.all()
    return render(
        request,
        "matriz/index.html",
        {
            "filtro": filtro,
            "impactos": impactos,
            "can_edit": _can(request, Action.EDIT),
            "can_create": _can(request, Action.EDIT) or _can(request, Action.PROPOSE),
            "querystring": request.GET.urlencode(),
            "resumen": {
                "total": all_impactos.count(),
                "propuestos": all_impactos.filter(estado=Estado.PROPUESTO).count(),
                "p1_sin_criterio": all_impactos.filter(sin_criterio_q(), prioridad=1).count(),
                "extrema": all_impactos.filter(severidad=4)
                .exclude(estado__in=[Estado.CERRADO, Estado.DESCARTADO])
                .count(),
                "descubiertos": all_impactos.filter(
                    estado__in=ACTIVE_STATES, actividades__isnull=True
                ).count(),
            },
        },
    )


@client_member_required
def crear(request, client_slug):
    if _can(request, Action.EDIT):
        form_class = ImpactoForm
    elif _can(request, Action.PROPOSE):
        form_class = ProposalForm
    else:
        raise PermissionDenied
    form = form_class(request.POST or None, client=request.client)
    if request.method == "POST" and form.is_valid():
        impacto = form.save(commit=False)
        impacto.registrado_por = request.user
        impacto.save()
        if not _can(request, Action.VIEW):
            messages.success(
                request,
                _("Impacto enviado (%(codigo)s). El equipo de cambio lo revisará.")
                % {"codigo": impacto.codigo},
            )
            return redirect("matriz:crear", client_slug=client_slug)
        messages.success(
            request, _("%(codigo)s registrado como Propuesto.") % {"codigo": impacto.codigo}
        )
        return redirect("matriz:detalle", client_slug=client_slug, numero=impacto.numero)
    # Proposers can't open impacts, but they follow what they sent (state only).
    mis_propuestas = (
        None
        if _can(request, Action.VIEW)
        else Impacto.objects.filter(registrado_por=request.user)
        .select_related("grupo")
        .order_by("-numero")
    )
    return render(
        request,
        "matriz/form.html",
        {
            "form": form,
            "can_create_group": _can(request, Action.EDIT),
            "mis_propuestas": mis_propuestas,
        },
    )


@client_member_required
def editar(request, client_slug, numero):
    impacto = _get_impacto(request, numero)
    _require(request, Action.EDIT)
    form_class = ImpactoForm
    if impacto.is_locked:
        messages.error(request, _("Reabre el impacto para editarlo."))
        return redirect("matriz:detalle", client_slug=client_slug, numero=numero)
    form = form_class(request.POST or None, instance=impacto, client=request.client)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Cambios guardados."))
        return redirect("matriz:detalle", client_slug=client_slug, numero=numero)
    return render(
        request,
        "matriz/form.html",
        {
            "form": form,
            "impacto": impacto,
            "can_create_group": _can(request, Action.EDIT),
        },
    )


@client_member_required
def detalle(request, client_slug, numero):
    impacto = _get_impacto(request, numero)
    can_edit = _can(request, Action.EDIT)
    ruta = {
        "view": can(
            request.user, request.client, Module.RUTA, Action.VIEW, membership=request.membership
        ),
        "edit": can(
            request.user, request.client, Module.RUTA, Action.EDIT, membership=request.membership
        ),
    }
    return render(
        request,
        "matriz/detalle.html",
        {
            "impacto": impacto,
            "ruta": ruta,
            "actividades": impacto.actividades.select_related("frente") if ruta["view"] else None,
            "descubierto": impacto.estado in ACTIVE_STATES and not impacto.actividades.exists(),
            "dependencias": impacto.dependencias.select_related("depende_de", "creada_por"),
            "dependientes": Impacto.objects.filter(dependencias__depende_de=impacto).order_by(
                "numero"
            ),
            "open_prerequisites": dependencias.open_prerequisites(impacto).order_by("numero"),
            "can_link": _can(request, Action.LINK),
            "verificacion": _verificacion(request, impacto),
            "certificacion": _certificacion(request, impacto),
            "link_candidates": Impacto.objects.exclude(pk=impacto.pk)
            .exclude(dependientes__impacto=impacto)
            .order_by("numero")
            if _can(request, Action.LINK)
            else None,
            "can_edit": can_edit,
            "transitions": workflow.available(impacto) if can_edit else [],
            "missing": workflow.missing_fields(impacto),
            "priority_form": PriorityOverrideForm(instance=impacto),
            "derivacion": [
                (_("Comunicación"), impacto.requiere_comunicacion),
                (_("Movilización"), impacto.requiere_movilizacion),
                (_("Formación"), impacto.requiere_formacion),
            ],
            "comentario_form": ComentarioForm(),
            "adjunto_form": AdjuntoForm(),
            "grupos": GrupoImpactado.objects.filter(is_active=True),
            "historial": _historial(impacto),
            "transiciones": impacto.transiciones.select_related("usuario"),
        },
    )


def _historial(impacto):
    """[(record, [changed field labels])], newest first, skipping no-op saves."""
    records = list(impacto.history.select_related("history_user").order_by("-history_date"))
    rows = []
    for newer, older in zip(records, [*records[1:], None], strict=True):
        if older is None:
            rows.append((newer, [_("creado")]))
            continue
        delta = newer.diff_against(older)
        labels = [Impacto._meta.get_field(c.field).verbose_name for c in delta.changes]
        if labels:
            rows.append((newer, labels))
    return rows


@client_member_required
@require_POST
def cambiar_estado(request, client_slug, numero):
    _require(request, Action.EDIT)
    impacto = _get_impacto(request, numero)
    try:
        workflow.transition(
            impacto,
            request.POST.get("hacia"),
            user=request.user,
            reason=request.POST.get("motivo", ""),
        )
        messages.success(
            request, _("Estado: %(estado)s.") % {"estado": impacto.get_estado_display()}
        )
        if warning := dependencias.transition_warning(impacto):
            messages.warning(request, warning)
    except workflow.TransitionError as e:
        for m in e.messages:
            messages.error(request, m)
    return redirect("matriz:detalle", client_slug=client_slug, numero=numero)


@client_member_required
@require_POST
def ajustar_prioridad(request, client_slug, numero):
    _require(request, Action.EDIT)
    impacto = _get_impacto(request, numero)
    form = PriorityOverrideForm(request.POST, instance=impacto)
    if form.is_valid():
        form.save()
        messages.success(request, _("Prioridad actualizada."))
    else:
        for errors in form.errors.values():
            for e in errors:
                messages.error(request, e)
    return redirect("matriz:detalle", client_slug=client_slug, numero=numero)


@client_member_required
@require_POST
def comentar(request, client_slug, numero):
    impacto = _get_impacto(request, numero)
    form = ComentarioForm(request.POST)
    if form.is_valid():
        comentario = form.save(commit=False)
        comentario.impacto, comentario.autor = impacto, request.user
        comentario.save()
    return redirect(f"{impacto_url(client_slug, numero)}#comentarios")


@client_member_required
@require_POST
def adjuntar(request, client_slug, numero):
    impacto = _get_impacto(request, numero)
    _require(request, Action.EDIT)
    form = AdjuntoForm(request.POST, request.FILES)
    if form.is_valid():
        form.save_for(request.user, impacto=impacto)
        messages.success(request, _("Adjunto agregado."))
    else:
        for errors in form.errors.values():
            for e in errors:
                messages.error(request, e)
    return redirect(f"{impacto_url(client_slug, numero)}#adjuntos")


@client_member_required
def descargar_adjunto(request, client_slug, numero, pk):
    impacto = _get_impacto(request, numero)
    return file_response(get_object_or_404(Adjunto.objects, impacto=impacto, pk=pk))


@client_member_required
@require_POST
def resolver_grupo_sugerido(request, client_slug, numero):
    """Turns a proposer's suggested group into a real one, or maps it to an existing one."""
    _require(request, Action.EDIT)
    impacto = _get_impacto(request, numero)
    if request.POST.get("grupo"):
        grupo = get_object_or_404(GrupoImpactado.objects, pk=request.POST["grupo"])
    else:
        grupo, _created = _get_or_create_grupo(impacto.grupo_sugerido)
    impacto.grupo, impacto.grupo_sugerido = grupo, ""
    impacto.save()
    messages.success(request, _("Grupo asignado: %(grupo)s.") % {"grupo": grupo.name})
    return redirect("matriz:detalle", client_slug=client_slug, numero=numero)


def _get_or_create_grupo(name):
    name = " ".join(name.split())
    existing = GrupoImpactado.objects.filter(name__iexact=name).first()
    if existing:
        return existing, False
    try:
        with transaction.atomic():
            return GrupoImpactado.objects.create(name=name), True
    except IntegrityError:  # created concurrently
        return GrupoImpactado.objects.get(name__iexact=name), False


@client_member_required
@require_POST
def crear_grupo(request, client_slug):
    """htmx: creates a group from the impact form and returns the refreshed selector."""
    _require(request, Action.EDIT)
    name = " ".join(request.POST.get("nuevo_grupo", "").split())
    context = {"can_create_group": True}
    if not name:
        context["grupo_error"] = _("Escribe el nombre del grupo.")
        selected = request.POST.get("grupo")
    else:
        grupo, created = _get_or_create_grupo(name)
        if not grupo.is_active:
            grupo.is_active = True
            grupo.save(update_fields=["is_active"])
        selected = grupo.pk
        context["grupo_message"] = (
            _("Grupo «%(name)s» creado y seleccionado.")
            if created
            else _("Ya existía «%(name)s»; quedó seleccionado.")
        ) % {"name": grupo.name}
    form = ImpactoForm(initial={"grupo": selected}, client=request.client)
    context["field"] = form["grupo"]
    return render(request, "matriz/_grupo_field.html", context)


@client_member_required
def exportar(request, client_slug):
    _require(request, Action.VIEW)
    filtro = FiltroForm(request.GET or None)
    impactos = filtro.filter(
        Impacto.objects.select_related(
            "grupo",
            "tipo",
            "tiempo",
            "origen",
            "responsable",
            "responsable_categoria",
            "criterio_evidencia",
            "tipo_cambio_conocimiento",
            "formacion_momento",
        ).prefetch_related("dependencias__depende_de")
    )
    rows = export.impacto_rows(impactos)
    return _xlsx_response(
        export.workbook(rows, request.client.name), f"matriz-{request.client.slug}.xlsx"
    )


def _xlsx_response(workbook, filename):
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    workbook.save(response)
    return response


@client_member_required
def fotos(request, client_slug):
    _require(request, Action.VIEW)
    can_edit = _can(request, Action.EDIT)
    form = FotoForm(request.POST or None)
    if request.method == "POST":
        _require(request, Action.EDIT)
        if form.is_valid():
            foto = form.save(commit=False)
            foto.creada_por = request.user
            foto.datos = export.impacto_rows(
                Impacto.objects.select_related(
                    "grupo",
                    "tipo",
                    "tiempo",
                    "origen",
                    "responsable",
                    "responsable_categoria",
                    "criterio_evidencia",
                    "tipo_cambio_conocimiento",
                    "formacion_momento",
                ).prefetch_related("dependencias__depende_de")
            )
            foto.save()
            messages.success(
                request, _("Foto de la matriz guardada (%(n)s impactos).") % {"n": len(foto.datos)}
            )
            return redirect("matriz:fotos", client_slug=client_slug)
    return render(
        request,
        "matriz/fotos.html",
        {
            "fotos": Foto.objects.select_related("tiempo", "creada_por"),
            "form": form,
            "can_edit": can_edit,
        },
    )


@client_member_required
def exportar_foto(request, client_slug, pk):
    _require(request, Action.VIEW)
    foto = get_object_or_404(Foto.objects.select_related("tiempo"), pk=pk)
    title = f"{request.client.name} · {foto.tiempo} · {foto.fecha:%Y-%m-%d}"
    return _xlsx_response(
        export.workbook(foto.datos, title), f"matriz-{request.client.slug}-{foto.fecha:%Y%m%d}.xlsx"
    )


def impacto_url(client_slug, numero):
    from django.urls import reverse

    return reverse("matriz:detalle", kwargs={"client_slug": client_slug, "numero": numero})


# --- Kanban board ---

BOARD_COLUMNS = [
    Estado.PROPUESTO,
    Estado.EVALUADO,
    Estado.EN_ATENCION,
    Estado.ATENDIDO,
    Estado.CERRADO,
    Estado.REABIERTO,
    Estado.DESCARTADO,
]


@client_member_required
def tablero(request, client_slug):
    if response := _viewers_only(request, client_slug):
        return response
    filtro = FiltroForm(request.GET or None)
    impactos = (
        dependencias.with_blocked(
            filtro.filter(Impacto.objects.select_related("grupo", "responsable"))
        )
        .annotate(n_actividades=Count("actividades", distinct=True))
        .order_by("prioridad", "numero")
    )
    can_edit = _can(request, Action.EDIT)
    today = timezone.localdate()
    open_states = (Estado.PROPUESTO, *ACTIVE_STATES)
    by_state = {estado: [] for estado in BOARD_COLUMNS}
    for impacto in impactos:
        impacto.vencido = bool(
            impacto.fecha_compromiso
            and impacto.fecha_compromiso < today
            and impacto.estado in open_states
        )
        impacto.descubierto = impacto.estado in ACTIVE_STATES and not impacto.n_actividades
        if can_edit:
            moves = workflow.available(impacto)
            impacto.allowed = ",".join(t.target for t in moves)
            impacto.needs_reason = ",".join(t.target for t in moves if t.needs_reason)
        by_state[impacto.estado].append(impacto)
    context = {
        "columns": [(estado, by_state[estado]) for estado in BOARD_COLUMNS],
        "can_edit": can_edit,
        "can_create": can_edit or _can(request, Action.PROPOSE),
        "filtro": filtro,
        "querystring": request.GET.urlencode(),
    }
    template = "matriz/_tablero_columnas.html" if request.htmx else "matriz/tablero.html"
    return render(request, template, context)


@client_member_required
@require_POST
def mover(request, client_slug, numero):
    """JSON endpoint for drag and drop on the board."""
    if not _can(request, Action.EDIT):
        return JsonResponse(
            {"ok": False, "errors": [_("Tu rol no puede cambiar estados.")]}, status=403
        )
    impacto = _get_impacto(request, numero)
    try:
        workflow.transition(
            impacto,
            request.POST.get("hacia"),
            user=request.user,
            reason=request.POST.get("motivo", ""),
        )
    except workflow.TransitionError as e:
        return JsonResponse(
            # A refused move is an answer, not a failed request: 200 keeps the console clean.
            {"ok": False, "codigo": impacto.codigo, "errors": [str(m) for m in e.messages]}
        )
    return JsonResponse(
        {
            "ok": True,
            "message": _("%(codigo)s: %(estado)s.")
            % {"codigo": impacto.codigo, "estado": impacto.get_estado_display()},
            "warning": dependencias.transition_warning(impacto),
        }
    )


@client_member_required
@require_POST
def agregar_dependencia(request, client_slug, numero):
    _require(request, Action.LINK)
    impacto = _get_impacto(request, numero)
    depende_de = get_object_or_404(Impacto.objects, pk=request.POST.get("depende_de") or 0)
    try:
        dependencias.add(impacto, depende_de, user=request.user)
        messages.success(
            request,
            _("%(a)s ahora depende de %(b)s.") % {"a": impacto.codigo, "b": depende_de.codigo},
        )
    except ValidationError as e:
        for m in e.messages:
            messages.error(request, m)
    return redirect(f"{impacto_url(client_slug, numero)}#dependencias")


@client_member_required
@require_POST
def quitar_dependencia(request, client_slug, numero, pk):
    _require(request, Action.LINK)
    impacto = _get_impacto(request, numero)
    dependencia = get_object_or_404(Dependencia.objects, impacto=impacto, pk=pk)
    dependencia.delete()
    messages.success(request, _("Dependencia quitada."))
    return redirect(f"{impacto_url(client_slug, numero)}#dependencias")


def _verificacion(request, impacto):
    """Questionnaire results for the impact's group (feeds the closing criterion)."""
    if not request.client.has_module(Module.FORMULARIOS):
        return None
    from apps.formularios.results import for_impacto

    return for_impacto(impacto, min_size=request.client.tamano_minimo_grupo) or None


def _certificacion(request, impacto):
    if not (impacto.requiere_certificacion_lider and request.client.has_module(Module.FORMULARIOS)):
        return None
    from apps.formularios.certificacion import summary

    lista = getattr(impacto, "lista_observacion", None)
    return {"lista": lista, "resumen": summary(lista) if lista else None}

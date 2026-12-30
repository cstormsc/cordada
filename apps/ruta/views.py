from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
from openpyxl import Workbook
from openpyxl.styles import Font

from apps.catalogs.models import SystemCatalogItem
from apps.core.attachments import file_response
from apps.core.decorators import client_member_required
from apps.core.models import Module
from apps.core.permissions import Action, can, can_configure
from apps.matriz.export import safe_cell
from apps.matriz.models import Impacto

from . import linea, reports
from .forms import ActividadForm, EvidenciaForm, FiltroForm, InformeForm
from .models import DONE, Actividad, EstadoActividad, Evidencia


def _can(request, action, module=Module.RUTA):
    return can(request.user, request.client, module, action, membership=request.membership)


def _require(request, action):
    if not _can(request, action):
        raise PermissionDenied


def _visible(request):
    """Every activity for viewers; captains only those of their groups."""
    if _can(request, Action.VIEW):
        return Actividad.objects.all()
    if _can(request, Action.VIEW_OWN_GROUP):
        return Actividad.objects.of_groups(request.membership.grupos.all())
    raise PermissionDenied


def _get(request, numero):
    return get_object_or_404(
        _visible(request).select_related(
            "frente", "tiempo", "responsable", "canal", "registrado_por"
        ),
        numero=numero,
    )


def _list_context(request):
    """Filters, summary and the filtered activities: shared by the list and the board."""
    actividades = _visible(request)
    own_group_only = not _can(request, Action.VIEW)
    grupos = request.membership.grupos.all() if own_group_only else None
    filtro = FiltroForm(request.GET or None, grupos=grupos, user=request.user)
    listed = (
        filtro.filter(actividades.with_cumplimiento())
        .select_related("frente", "tiempo", "responsable")
        .prefetch_related("grupos", "impactos")
    )
    return {
        "filtro": filtro,
        "actividades": listed,
        "can_edit": _can(request, Action.EDIT),
        "can_report": _can(request, Action.VIEW),
        "own_group_only": own_group_only,
        "querystring": request.GET.urlencode(),
        "resumen": None
        if own_group_only
        else {
            "total": actividades.count(),
            "huerfanas": actividades.huerfanas().count(),
            "descubiertos": reports.descubiertos().count(),
            "no_realizadas": actividades.with_cumplimiento()
            .filter(cumplimiento="no_realizada")
            .count(),
        },
    }


@client_member_required
def index(request, client_slug):
    return render(request, "ruta/index.html", _list_context(request))


@client_member_required
def tablero(request, client_slug):
    """The activities as cards in one column per state; drag a card to move it."""
    context = _list_context(request)
    by_state = {estado: [] for estado in EstadoActividad}
    for actividad in context["actividades"]:
        if context["can_edit"]:
            others = [e for e in EstadoActividad if e != actividad.estado]
            actividad.allowed = ",".join(others)
            # Done needs the date it was done: asked on drop when the activity has none.
            actividad.needs_date = (
                "" if actividad.fecha_real else ",".join(e for e in others if e in DONE)
            )
        by_state[actividad.estado].append(actividad)
    context["columns"] = list(by_state.items())
    template = "ruta/_tablero_columnas.html" if request.htmx else "ruta/tablero.html"
    return render(request, template, context)


@client_member_required
@client_member_required
def linea_tiempo(request, client_slug):
    """The whole project on one calendar: a dot per activity, a lane per frente."""
    context = _list_context(request)
    todas = list(_visible(request).select_related("frente", "tiempo", "responsable"))
    catalog = SystemCatalogItem.objects.order_by("order", "label")
    context["linea"] = linea.timeline(
        context["actividades"],
        todas=todas,
        frentes=catalog.filter(pk__in={a.frente_id for a in todas}),
        tiempos=catalog.filter(pk__in={a.tiempo_id for a in todas if a.tiempo_id}),
        today=timezone.localdate(),
        fecha_cima=request.client.fecha_cima,
        user=request.user,
        client_slug=client_slug,
    )
    context["can_configure"] = can_configure(request.membership)
    return render(request, "ruta/linea.html", context)


@require_POST
def mover(request, client_slug, numero):
    """JSON endpoint for drag and drop on the board."""
    if not _can(request, Action.EDIT):
        return JsonResponse(
            {"ok": False, "errors": [_("Tu rol no puede cambiar estados.")]}, status=403
        )
    actividad = _get(request, numero)

    def error(*msgs):
        return JsonResponse(
            # A refused move is an answer, not a failed request: 200 keeps the console clean.
            {"ok": False, "codigo": actividad.codigo, "errors": [str(m) for m in msgs]}
        )

    hacia = request.POST.get("hacia")
    if hacia not in EstadoActividad.values:
        return error(_("Estado no válido."))
    if hacia in DONE and not actividad.fecha_real:
        fecha = parse_date(request.POST.get("fecha_real") or "")
        if fecha is None:
            return error(_("Indica cuándo se hizo."))
        if fecha > timezone.localdate():
            return error(_("La fecha real no puede ser futura."))
        actividad.fecha_real = fecha
    actividad.estado = hacia
    actividad.save()
    return JsonResponse(
        {
            "ok": True,
            "message": _("%(codigo)s: %(estado)s.")
            % {"codigo": actividad.codigo, "estado": actividad.get_estado_display()},
        }
    )


def _form_response(request, form, actividad=None):
    return render(request, "ruta/form.html", {"form": form, "actividad": actividad})


@client_member_required
def crear(request, client_slug):
    _require(request, Action.EDIT)
    initial = {}
    if numero := request.GET.get("impacto"):
        impacto = Impacto.objects.filter(numero=numero).select_related("grupo", "tiempo").first()
        if impacto:
            initial = {
                "impactos": [impacto.pk],
                "tiempo": impacto.tiempo_id,
                "grupos": [impacto.grupo_id] if impacto.grupo_id else [],
            }
    form = ActividadForm(request.POST or None, initial=initial, client=request.client)
    if request.method == "POST" and form.is_valid():
        actividad = form.save(commit=False)
        actividad.registrado_por = request.user
        actividad.save()
        form.save_m2m()
        messages.success(request, _("%(codigo)s creada.") % {"codigo": actividad.codigo})
        return redirect("ruta:detalle", client_slug=client_slug, numero=actividad.numero)
    return _form_response(request, form)


@client_member_required
def editar(request, client_slug, numero):
    _require(request, Action.EDIT)
    actividad = _get(request, numero)
    form = ActividadForm(request.POST or None, instance=actividad, client=request.client)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Cambios guardados."))
        return redirect("ruta:detalle", client_slug=client_slug, numero=numero)
    return _form_response(request, form, actividad)


@client_member_required
def detalle(request, client_slug, numero):
    actividad = _get(request, numero)
    can_view_matrix = _can(request, Action.VIEW, Module.MATRIZ)
    return render(
        request,
        "ruta/detalle.html",
        {
            "actividad": actividad,
            "cumplimiento": actividad.get_cumplimiento(),
            "can_edit": _can(request, Action.EDIT),
            "can_view_matrix": can_view_matrix,
            "impactos": actividad.impactos.all() if can_view_matrix else None,
            "adjunto_form": EvidenciaForm(),
        },
    )


@client_member_required
@require_POST
def adjuntar(request, client_slug, numero):
    _require(request, Action.EDIT)
    actividad = _get(request, numero)
    form = EvidenciaForm(request.POST, request.FILES)
    if form.is_valid():
        form.save_for(request.user, actividad=actividad)
        messages.success(request, _("Evidencia agregada."))
    else:
        for errors in form.errors.values():
            for e in errors:
                messages.error(request, e)
    return redirect("ruta:detalle", client_slug=client_slug, numero=numero)


@client_member_required
def descargar(request, client_slug, numero, pk):
    actividad = _get(request, numero)
    return file_response(get_object_or_404(Evidencia.objects, actividad=actividad, pk=pk))


def _informe_context(request):
    form = InformeForm(request.GET or None)
    params = form.cleaned_data if form.is_valid() else {}
    return {
        "form": form,
        "params": params,
        "informe": reports.informe(
            Actividad.objects.all(), **{k: params.get(k) for k in ("tiempo", "mes", "frente")}
        ),
        "generated": timezone.localtime(),
        "querystring": request.GET.urlencode(),
    }


@client_member_required
def informe(request, client_slug):
    _require(request, Action.VIEW)
    return render(request, "ruta/informe.html", _informe_context(request))


@client_member_required
def informe_pdf(request, client_slug):
    _require(request, Action.VIEW)
    from weasyprint import HTML

    html = render_to_string("ruta/informe_pdf.html", _informe_context(request), request=request)
    pdf = HTML(string=html, base_url=request.build_absolute_uri("/")).write_pdf()
    response = HttpResponse(pdf, content_type="application/pdf")
    stamp = timezone.localdate().isoformat()
    response["Content-Disposition"] = (
        f'attachment; filename="cumplimiento-{request.client.slug}-{stamp}.pdf"'
    )
    return response


@client_member_required
def exportar(request, client_slug):
    _require(request, Action.VIEW)
    filtro = FiltroForm(request.GET or None, user=request.user)
    actividades = (
        filtro.filter(Actividad.objects.with_cumplimiento())
        .select_related("frente", "tiempo", "responsable", "canal")
        .prefetch_related("grupos", "impactos")
    )
    wb = Workbook()
    ws = wb.active
    ws.title = "Ruta"
    headers = [
        "ID",
        "Actividad",
        "Frente",
        "Tiempo",
        "Impactos",
        "Grupos",
        "Responsable",
        "Fecha planificada",
        "Fecha real",
        "Estado",
        "Cumplimiento",
        "Canal",
        "Vocero",
        "Evidencia",
        "Indicador",
        "No planificada",
    ]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    labels = dict(reports.C.choices)
    for a in actividades:
        ws.append(
            [
                safe_cell(v)
                for v in [
                    a.codigo,
                    a.titulo,
                    str(a.frente),
                    str(a.tiempo or ""),
                    ", ".join(i.codigo for i in a.impactos.all()),
                    ", ".join(g.name for g in a.grupos.all()),
                    a.responsable.display_name if a.responsable else "",
                    a.fecha_planificada,
                    a.fecha_real,
                    a.get_estado_display(),
                    str(labels[a.cumplimiento]),
                    str(a.canal or ""),
                    a.vocero,
                    a.evidencia,
                    a.indicador,
                    "Sí" if a.no_planificada else "",
                ]
            ]
        )
    ws.freeze_panes = "C2"
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename="ruta-{request.client.slug}.xlsx"'
    wb.save(response)
    return response

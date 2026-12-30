"""The project timeline: every activity of the route as a dot on a shared calendar.

One lane per frente; the stages of the framework (tiempos) as background bands; the
fecha de cima (go-live) and today as vertical rules. The page draws it from
``timeline(...)["data"]``; ``agenda`` is the same items as a list, for phones and screen
readers.
"""

import datetime

from django.urls import reverse

from .models import DONE, EstadoActividad

SOON_DAYS = 7


def _month_start(d):
    return d.replace(day=1)


def _next_month(d):
    return (d.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)


def _monday(d):
    return d - datetime.timedelta(days=d.weekday())


def item(actividad, *, today, user, client_slug):
    """What the timeline knows about one activity."""
    plan, real = actividad.fecha_planificada, actividad.fecha_real
    hecha = actividad.estado in DONE
    when = (real or plan) if hecha else (plan or real)
    atrasada = not hecha and plan is not None and plan < today
    if hecha and plan and real:
        delay = (real - plan).days
    elif atrasada:
        delay = (today - plan).days
    else:
        delay = 0
    if hecha:
        tono = "ok"
    elif atrasada:
        tono = "bad"
    elif plan and (plan - today).days <= SOON_DAYS:
        tono = "warn"
    elif actividad.estado == EstadoActividad.EN_CURSO:
        tono = "blue"
    else:
        tono = "gray"
    responsable = actividad.responsable
    return {
        "codigo": actividad.codigo,
        "titulo": actividad.titulo,
        "url": reverse("ruta:detalle", args=[client_slug, actividad.numero]),
        "frente": actividad.frente_id,
        "frente_label": str(actividad.frente),
        "estado": actividad.estado,
        "estado_label": actividad.get_estado_display(),
        "plan": plan,
        "real": real,
        "when": when,
        "hecha": hecha,
        "verificada": actividad.estado == EstadoActividad.VERIFICADO,
        "atrasada": atrasada,
        "no_planificada": actividad.no_planificada or plan is None,
        "delay": delay,
        "tono": tono,
        "responsable": responsable.display_name if responsable else "",
        "mia": responsable is not None and responsable == user,
    }


def _phases(items, tiempos, start, end):
    """Bands for the framework's stages: each starts at its first activity, ends where
    the next one starts; the first fills the calendar from its left edge. Stages with
    no dated activity are left out."""
    starts = []
    for tiempo in tiempos:
        dates = [i["plan"] or i["when"] for i in items if i["tiempo"] == tiempo.pk and i["when"]]
        if dates:
            starts.append((min(dates), str(tiempo)))
    starts.sort()
    if starts:
        starts[0] = (start, starts[0][1])
    return [
        {"name": name, "start": start, "end": starts[n + 1][0] if n + 1 < len(starts) else end}
        for n, (start, name) in enumerate(starts)
    ]


def timeline(actividades, *, todas, frentes, tiempos, today, fecha_cima, user, client_slug):
    """Everything the timeline page shows.

    ``actividades`` are the filtered ones (the dots); ``todas`` every activity the member
    can see, so the stage bands and the calendar don't jump when a filter is applied.
    """

    def build(acts):
        out = []
        for a in acts:
            i = item(a, today=today, user=user, client_slug=client_slug)
            i["tiempo"] = a.tiempo_id
            out.append(i)
        return out

    items, everything = build(actividades), build(todas)
    dated = [i for i in items if i["when"]]

    bounds = [today] + [d for i in everything for d in (i["plan"], i["real"]) if d]
    if fecha_cima:
        bounds.append(fecha_cima)
    start, end = _month_start(min(bounds)), _next_month(max(bounds))

    months, m = [], start
    while m < end:
        months.append({"start": m, "end": _next_month(m)})
        m = _next_month(m)

    lane_ids = {i["frente"] for i in dated}
    lanes = [
        {
            "id": f.pk,
            "name": str(f),
            "count": sum(1 for i in dated if i["frente"] == f.pk),
            "late": sum(1 for i in dated if i["frente"] == f.pk and i["atrasada"]),
        }
        for f in frentes
        if f.pk in lane_ids
    ]
    phases = _phases(everything, tiempos, start, end)

    # The list version: by stage, then by week, with "today" where it falls.
    agenda, phase, week, hoy = [], None, None, False
    for i in sorted(dated, key=lambda i: (i["when"], i["codigo"])):
        row = {"item": i}
        current = next((p["name"] for p in phases if p["start"] <= i["when"] < p["end"]), None)
        if current and current != phase:
            phase = row["phase"] = current
        if not hoy and i["when"] >= today:
            hoy = row["hoy"] = True
        monday = _monday(i["when"])
        if monday != week:
            week = row["week"] = monday
        agenda.append(row)

    iso = lambda d: d.isoformat() if d else None  # noqa: E731
    data = {
        "start": iso(start),
        "end": iso(end),
        "today": iso(today),
        "cima": iso(fecha_cima),
        "months": [{"start": iso(m["start"]), "end": iso(m["end"])} for m in months],
        "phases": [{**p, "start": iso(p["start"]), "end": iso(p["end"])} for p in phases],
        "lanes": lanes,
        "items": [
            {**i, "plan": iso(i["plan"]), "real": iso(i["real"]), "when": iso(i["when"])}
            for i in dated
        ],
    }
    return {
        "data": data,
        "agenda": agenda,
        "hoy_al_final": not hoy,
        "sin_fecha": [i for i in items if not i["when"]],
        "count": len(items),
    }

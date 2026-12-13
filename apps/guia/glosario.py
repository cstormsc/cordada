# ruff: noqa: E501 (one definition per line reads better than wrapped strings)
"""Short definitions behind the "?" next to terms across the site ({% ayuda "clave" %}),
also listed in the field guide's Glosario. One place, so the tooltips and the guide agree.

Methodology terms that already live in the system catalogs (fronts, stages) use their own
help text instead ({% ayuda_catalogo item %}); this file covers the platform's vocabulary.
"""

from django.utils.translation import gettext_lazy as _

# section -> [(key, term, definition)]
SECCIONES = [
    (
        _("Conceptos fundamentales"),
        [
            ("gestion_cambio", _("Gestión del cambio (Change Management)"), _("Enfoque estructurado para planificar, acompañar y sostener transiciones en las personas, procesos y estructuras de una organización.")),
            ("estado_actual", _("Estado actual"), _("Situación de partida de la organización antes del cambio (procesos, herramientas, roles, cultura y hábitos).")),
            ("estado_futuro", _("Estado futuro"), _("Objetivo o nueva forma de operar que se busca alcanzar una vez implementado el cambio.")),
            ("adopcion", _("Adopción"), _("Momento en que las personas incorporan de forma habitual las nuevas prácticas, herramientas o procesos en su día a día.")),
            ("resistencia", _("Resistencia al cambio"), _("Reacción natural de rechazo, duda o inercia frente a lo nuevo, muchas veces vinculada a falta de claridad, temor o pérdida de control.")),
        ],
    ),
    (
        _("Actores y roles clave"),
        [
            ("patrocinador", _("Patrocinador (Sponsor)"), _("Líder o directivo con autoridad e influencia que respalda visiblemente el cambio y ayuda a destrabar decisiones.")),
            ("partes_interesadas", _("Partes interesadas (Stakeholders)"), _("Grupos o personas impactadas por el cambio o que pueden influir en su resultado (equipos, líderes, clientes, proveedores).")),
            ("agentes_cambio", _("Agentes de cambio / Campeones"), _("Referentes dentro de los equipos que impulsan el avance, resuelven dudas cercanas y modelan la adopción.")),
        ],
    ),
    (
        _("Modelos, diagnóstico y ejecución"),
        [
            ("adkar", _("ADKAR"), _("Modelo centrado en el cambio individual a través de cinco etapas: Awareness (conciencia), Desire (deseo), Knowledge (conocimiento), Ability (habilidad) y Reinforcement (refuerzo).")),
            ("punto_barrera", _("Punto de barrera"), _("Primer eslabón de una secuencia de adopción que no está resuelto y frena el avance del resto del proceso.")),
            ("analisis_impacto", _("Análisis de impacto"), _("Evaluación de qué cambia en roles, flujos de trabajo, sistemas y hábitos para cada grupo afectado.")),
            ("triunfos_rapidos", _("Triunfos rápidos (Quick wins)"), _("Mejoras visibles y alcanzables en el corto plazo que generan confianza y credibilidad.")),
            ("sostenibilidad", _("Sostenibilidad / Refuerzo"), _("Acciones de seguimiento, incentivos y ajustes para evitar que el equipo vuelva a las prácticas anteriores.")),
        ],
    ),
    (
        _("Roles"),
        [
            ("rol_administracion", _("Administración (consultora)"), _("Configura el espacio del cliente (catálogos, indicadores) y edita todos los módulos.")),
            ("rol_equipo_cambio", _("Equipo de cambio"), _("Gestiona la matriz, la ruta y la bitácora, valida lo que se propone desde terreno y es el único que ve el detalle individual de los cuestionarios.")),
            ("rol_capitan", _("Capitán"), _("Referente de uno o más grupos impactados: propone impactos, registra tickets y ve en la Ruta las actividades de sus grupos.")),
            ("rol_guia", _("Guía"), _("Acompaña a los grupos en terreno: propone impactos, clasifica tickets y diseña cuestionarios y listas de observación.")),
            ("rol_equipo_tecnico", _("Equipo técnico"), _("TI: propone impactos y resuelve los tickets técnicos que se le derivan.")),
            ("rol_patrocinador", _("Patrocinador y PMO"), _("Sigue el avance: ve la matriz, la ruta y el dashboard (resultados agregados), y puede comentar. No edita.")),
            ("rol_lider_area", _("Líder de área"), _("Evalúa en la práctica a las personas de su equipo y sube el resumen firmado.")),
            ("grupo_impactado", _("Grupo impactado"), _("Personas a las que el cambio afecta de la misma forma, por ejemplo los cajeros de sucursal. Agrupa impactos, actividades, tickets y resultados.")),
        ],
    ),
    (
        _("Matriz de Impactos"),
        [
            ("modulo_matriz", _("Matriz de Impactos"), _("Documento central que enumera cada impacto, a quién afecta, sus riesgos, la mitigación, el plan de acción y el criterio de cierre. Es el núcleo: todo lo demás nace de ella y vuelve a ella.")),
            ("impacto", _("Impacto"), _("El efecto concreto que una iniciativa, proceso, herramienta o decisión genera en el día a día de las personas, equipos, sistemas y operaciones de una organización al pasar de un estado actual a un estado futuro.")),
            ("impacto_flujo", _("Ciclo de vida de un impacto"), _("Propuesto → evaluado → en atención → atendido → cerrado, más descartado (con motivo) y reabierto. Para salir de Propuesto se exigen los campos de evaluación.")),
            ("impacto_propuesto", _("Propuesto"), _("Registrado o sugerido desde terreno. El equipo de cambio lo valida y completa su evaluación.")),
            ("impacto_evaluado", _("Evaluado"), _("Validado y con lo necesario para gestionarlo: magnitud, responsable, fecha y criterio de cierre.")),
            ("impacto_en_atencion", _("En atención"), _("Se están ejecutando las medidas y actividades para atenderlo.")),
            ("impacto_atendido", _("Atendido"), _("Cumple su criterio de cierre; falta confirmarlo y cerrarlo.")),
            ("impacto_cerrado", _("Cerrado"), _("Atendido y confirmado. Para editarlo hay que reabrirlo.")),
            ("impacto_descartado", _("Descartado"), _("No se gestionará; el motivo queda registrado. Puede reabrirse.")),
            ("impacto_reabierto", _("Reabierto"), _("Volvió a abrirse porque el problema reapareció o no quedó resuelto. El motivo queda registrado.")),
            ("prioridad", _("Prioridad"), _("De P1 Inmediata a P4 De seguimiento. Suma la magnitud (1 a 4) y el nivel de riesgo (1 a 4): 7–8 es P1, 5–6 P2, 4 P3 y 2–3 P4. El equipo de cambio puede ajustarla con una justificación.")),
            ("riesgo", _("Riesgo"), _("Probabilidad × severidad, de 1 a 16: Bajo hasta 3, Medio hasta 6, Alto hasta 9 y Crítico desde 12.")),
            ("severidad_extrema", _("Severidad extrema"), _("El nivel más grave de la escala de severidad. Siempre genera una alerta, sea cual sea la probabilidad.")),
            ("criterio_cierre", _("Criterio de cierre"), _("Con qué evidencia y con qué meta se demostrará que el impacto quedó atendido. Se define al evaluarlo, no al final.")),
            ("p1_sin_criterio", _("P1 sin criterio de cierre"), _("Impacto de prioridad inmediata que todavía no define cómo se demostrará que quedó atendido.")),
            ("descubierto", _("Descubierto"), _("Impacto activo (evaluado, en atención o reabierto) que no tiene ninguna actividad en la Ruta.")),
            ("bloqueado", _("Bloqueado"), _("Depende de otro impacto que sigue abierto. Es solo un aviso: no impide avanzar.")),
            ("dependencia", _("Depende de"), _("Este impacto necesita que otro avance primero. Solo avisa; nunca bloquea el ciclo de vida.")),
            ("grupo_sugerido", _("Grupo sugerido"), _("Grupo que alguien de terreno propuso porque todavía no existía. El equipo de cambio lo crea o lo asigna a uno existente.")),
            ("derivacion", _("Derivación"), _("Qué necesita el impacto para atenderse: comunicación, movilización y/o formación.")),
            ("certificacion_lider", _("Certificación del líder"), _("El líder de área observa a cada persona del grupo en su trabajo y certifica a quienes cumplen todos los criterios.")),
            ("fotos_etapa", _("Fotos por etapa"), _("Copia completa de la matriz al cerrar una etapa, para comparar después cómo evolucionó. Se puede exportar a Excel.")),
        ],
    ),
    (
        _("Ruta"),
        [
            ("modulo_ruta", _("Ruta"), _("Plan de actividades de los cuatro frentes, con lo planificado y lo ejecutado en el mismo registro. El registro de comunicaciones es un tipo de actividad.")),
            ("cumplimiento", _("Cumplimiento"), _("Se calcula solo: hecha a tiempo, hecha con retraso, no realizada (pasó la fecha y no se hizo), no planificada o pendiente.")),
            ("no_realizada", _("No realizada"), _("Actividad cuya fecha planificada ya pasó y todavía no está completada.")),
            ("no_planificada", _("No planificada"), _("Actividad que surgió sobre la marcha, sin fecha planificada.")),
            ("huerfana", _("Huérfana"), _("Actividad que no está vinculada a ningún impacto de la matriz.")),
            ("vocero", _("Líder o vocero"), _("Quién da la cara en una comunicación, por ejemplo el gerente que firma el mensaje.")),
            ("informe_cumplimiento", _("Informe de cumplimiento"), _("Lo planificado frente a lo hecho, por etapa o por mes, para las sesiones de cierre y apertura de etapa y el resumen al patrocinador.")),
        ],
    ),
    (
        _("Bitácora"),
        [
            ("modulo_bitacora", _("Bitácora"), _("Registro de tickets y consultas durante la implementación: fallas técnicas, dudas de conocimiento, problemas de adopción, de proceso o de comunicación, impactos no anticipados y sugerencias de mejora. Los registran capitanes y guías; los técnicos se derivan a TI.")),
            ("ticket_flujo", _("Estados de un ticket"), _("Nuevo → en clasificación → validado → (derivado a TI) → resuelto → cerrado. Solo los técnicos van a TI.")),
            ("ticket_nuevo", _("Nuevo"), _("Registrado; espera que un guía o el equipo de cambio lo tome para clasificarlo.")),
            ("ticket_validado", _("Validado"), _("Categoría confirmada. Los técnicos se derivan a TI; el resto lo resuelve el equipo.")),
            ("ticket_derivado_ti", _("Derivado a TI"), _("En manos del equipo técnico. TI puede devolverlo, con motivo, si no es una falla.")),
            ("fallo_grave", _("Fallo grave"), _("Falla técnica que impide operar. Se deriva a TI de inmediato y se valida en paralelo.")),
            ("recurrente", _("Recurrente"), _("Ticket que repite un caso anterior. Sirve para detectar dudas que vuelven y reforzar la formación.")),
            ("a_mi_tambien", _("A mí también"), _("Quien tiene el mismo problema lo marca en el ticket existente en vez de registrar otro.")),
            ("primera_respuesta", _("Primera respuesta"), _("Cuándo alguien tomó el ticket por primera vez. Se registra solo con el primer cambio de estado.")),
            ("por_cada_100", _("Por cada 100"), _("Tickets del grupo por cada 100 personas, para comparar grupos de distinto tamaño.")),
            ("impacto_no_anticipado", _("Impacto no anticipado"), _("Un efecto del cambio que no estaba en la matriz. Desde el ticket se puede proponer como impacto.")),
            ("vista_ti", _("Vista TI en vivo"), _("Los tickets derivados a TI, primero los graves. Se actualiza sola cada 15 segundos.")),
        ],
    ),
    (
        _("Formularios"),
        [
            ("modulo_formularios", _("Formularios"), _("Verificación de competencias: cuestionarios que cada persona responde con su enlace personal y la evaluación práctica del líder de área, que certifica a quienes cumplen.")),
            ("enlace_personal", _("Enlace personal"), _("Cada persona responde con su propio enlace, sin cuenta. Se exporta para enviarlo desde el correo del cliente y vence en el plazo configurado.")),
            ("nota_minima", _("Nota mínima"), _("Puntaje sobre 100 que hay que alcanzar para aprobar.")),
            ("intentos", _("Intentos"), _("Cuántas veces puede responder cada persona. Cuenta el mejor resultado.")),
            ("opcion_multiple", _("Opción múltiple"), _("Da el puntaje completo solo si se marcan todas las correctas y ninguna incorrecta.")),
            ("confidencialidad", _("Tamaño mínimo de grupo"), _("Los grupos con menos respuestas que este mínimo no muestran resultados, y si con eso todavía se podrían deducir, también se oculta el siguiente más pequeño. Así nadie queda identificado.")),
            ("verificacion", _("Verificación de competencias"), _("Qué parte del grupo aprobó el cuestionario vinculado al impacto.")),
            ("supervisor", _("Supervisor"), _("Correo del líder directo en la carga de personas. Con él se arma el equipo que evalúa cada líder de área.")),
            ("lista_observacion", _("Lista de observación"), _("Criterios que el líder evalúa como cumple o no cumple al observar a cada persona en su trabajo.")),
            ("cert_pendiente", _("Pendiente"), _("El líder todavía no evalúa a esta persona.")),
            ("cert_aplicado", _("Aplicado, por firmar"), _("Ya evaluada; falta subir el resumen firmado.")),
            ("cert_certificado", _("Certificado"), _("Cumple todos los criterios y el resumen firmado está subido.")),
            ("cert_en_refuerzo", _("En refuerzo"), _("No cumple algún criterio. Se avisa a los guías de su grupo para reforzar.")),
            ("resumen_firmado", _("Resumen firmado"), _("PDF con las evaluaciones, firmado por el líder. Al subirlo, cada persona queda certificada o en refuerzo.")),
        ],
    ),
    (
        _("Dashboard"),
        [
            ("modulo_dashboard", _("Dashboard"), _("Indicadores por frente y alertas, alimentados en vivo por la Matriz, la Ruta, la Bitácora y los Formularios.")),
            ("avance_general", _("Avance general del proyecto"), _("Promedio de los cuatro frentes; cada frente es el promedio de sus indicadores en % que tienen datos. Provisional hasta que la metodología defina ponderaciones.")),
            ("indice_preparacion", _("Índice de preparación"), _("De 0 a 100 por grupo: promedio de sus impactos atendidos, la verificación y la certificación. Provisional.")),
            ("semaforo", _("Semáforo"), _("En meta, Atención o Bajo meta según los umbrales de cada indicador, siempre con ícono y texto. Los umbrales los define Administración en la configuración de indicadores.")),
            ("provisional", _("Provisional"), _("Cálculo de trabajo hasta que la metodología lo defina en detalle.")),
        ],
    ),
]  # fmt: skip

TERMINOS = {key: (term, text) for _s, items in SECCIONES for key, term, text in items}

# Where a definition comes from, shown under it in the guide: key -> [url]
FUENTES = {
    "gestion_cambio": [
        "https://lectera.com/info/es/articles/gestion-del-cambio",
        "https://hr.ucdavis.edu/departments/learning-development/org-development/change-mgmt/glossary",
        "https://www.projectmanagertemplate.com/post/change-management-glossary-essential-terms",
    ],
    "estado_actual": [
        "https://hr.ucdavis.edu/departments/learning-development/org-development/change-mgmt/glossary"
    ],
    "estado_futuro": ["https://www.youtube.com/watch?v=qJCTE7L-Xv0&t=50"],
    "adopcion": [
        "https://hr.ucdavis.edu/departments/learning-development/org-development/change-mgmt/glossary"
    ],
    "resistencia": [
        "https://www.youtube.com/watch?v=raWtWF78v8w&t=242",
        "https://www.projectmanagertemplate.com/post/change-management-glossary-essential-terms",
    ],
    "partes_interesadas": [
        "https://www.simplifychange.co.uk/our-blog/glossary-of-change-management-terminology",
        "https://www.youtube.com/watch?v=raWtWF78v8w&t=242",
    ],
    "sostenibilidad": [
        "https://lemonlearning.com/es/blog/glosario-gestion-del-cambio",
        "https://hr.ucdavis.edu/departments/learning-development/org-development/change-mgmt/glossary",
        "https://www.iberdrola.com/talento/que-es-gestion-del-cambio",
        "https://www.youtube.com/watch?v=raWtWF78v8w&t=242",
    ],
}


def anchor(key):
    return f"glosario-{key}"

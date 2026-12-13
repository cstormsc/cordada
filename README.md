# Cordada

Plataforma de gestión del cambio. Requisitos: `docs/Cordada-Parte-B-Requisitos-Plataforma.md`.

## Desarrollo local

Requiere Docker. El primer `make` crea `.env` a partir de `.env.example`.

```sh
make up                              # app en http://localhost:8000, Mailpit en http://localhost:8025
make platform-admin email=tu@correo   # administrador de plataforma (pide contraseña)
make test                            # pytest dentro del contenedor
make lint                            # ruff
make makemigrations / make migrate
make backup                          # respaldo inmediato a ./backups
make demo email=tu@correo            # (re)crea el cliente de demostración en /c/demo/
make down
```

## Demo

`make demo email=<cuenta existente>` borra y vuelve a crear «Banco Altiplano (demo)» en `/c/demo/`:
un banco ficticio que reemplaza su sistema central, con datos en todos los módulos. Las fechas
son relativas al día en que se ejecuta, así que conviene recrearla justo antes de presentar. La
cuenta indicada entra como Administración; el resto de las personas no tiene contraseña
(`apps/plataforma/demo.py`).

## Compartir el entorno local (túnel)

Para que alguien fuera de tu red use la app mientras tu computador está encendido:

```sh
brew install cloudflared                               # una vez
cloudflared tunnel --url http://localhost:8000         # muestra una dirección https://….trycloudflare.com
```

`.env` debe aceptar esa dirección (ver `.env.example`: `DJANGO_ALLOWED_HOSTS`,
`DJANGO_CSRF_TRUSTED_ORIGINS`, `DJANGO_BEHIND_HTTPS_PROXY`). La dirección cambia cada vez y el
acceso termina al cerrar `cloudflared` (Ctrl+C).

Antes de abrir el túnel, en `.env`:

- `DJANGO_DEBUG=false`: con `true`, cualquier error muestra código y configuración a quien visite.
- `DJANGO_SECRET_KEY` con un valor propio (`openssl rand -hex 32`; `make` lo genera al crear
  `.env`). La clave de ejemplo es pública y firma los enlaces personales de cuestionarios y
  cursos; la app no arranca con ella si `DJANGO_DEBUG=false` o `DJANGO_BEHIND_HTTPS_PROXY=true`.
  Cambiarla cierra todas las sesiones e invalida los enlaces personales ya exportados.

Con `DJANGO_BEHIND_HTTPS_PROXY=true` el límite de intentos de ingreso cuenta por visitante (la
dirección que informa el túnel) y no por el túnel completo. Reinicia con `make up` tras cambiar
`.env`.

## Respaldos

Con `make up` corre también el servicio `backup`: al arrancar y luego cada
`BACKUP_INTERVAL_HOURS` (24) guarda en `./backups` la base de datos
(`cordada-<fecha>.dump`) y los archivos subidos (`cordada-<fecha>-media.tar.gz`), y borra
los de más de `BACKUP_KEEP_DAYS` (14) días. Solo respalda mientras Docker está corriendo. Si un
respaldo falla (por ejemplo, la base aún no arranca tras reactivar el computador), lo registra como
`backup FAILED` y reintenta a los 10 minutos; nunca deja un archivo vacío.

Restaurar (con la app detenida: `docker compose stop web`):

```sh
docker compose exec -T db sh -c 'pg_restore -U $POSTGRES_USER -d $POSTGRES_DB --clean --if-exists' < backups/cordada-<fecha>.dump
docker compose run --rm -v ./backups:/b web tar -xzf /b/cordada-<fecha>-media.tar.gz -C /app/media
```

Dependencias con `uv`: editar `pyproject.toml`, luego `make lock && make build`.

## Clientes y accesos

- **Administrador de plataforma** (`/plataforma/`): crea y configura clientes, activa
  módulos e invita personas con un rol. No ve los datos de los clientes; para trabajar
  dentro de uno, se invita a sí mismo con un rol.
- Las invitaciones llegan por correo (en local, a Mailpit) y vencen en 7 días.
- Cada miembro tiene nombre y apellido (los escribe al aceptar) y, por cliente, cargo y
  departamento de los catálogos del cliente: quien invita los sugiere, la persona los confirma
  o corrige al aceptar, y Configuración → Personas los edita después.
- Cada cliente vive en `/c/<identificador>/`. Quien no es miembro recibe 404.
- Roles y permisos por módulo: `apps/core/permissions.py` (Parte B §2).
- Modelos de un cliente: heredar de `apps.core.tenancy.TenantScopedModel`. Si declaran
  `class Meta`, debe heredar de `TenantScopedModel.Meta`.
- `/admin/` (admin de Django) queda solo para superusuarios técnicos
  (`make manage cmd=createsuperuser`).

## Catálogos y cálculos

- **Del sistema** (`/plataforma/catalogos/`): tiempos, tipos de impacto, origen, categorías de
  ticket, tipo de cambio en el conocimiento, evidencia de cierre y las escalas. Se cargan con la
  migración `catalogs/0002`. El `código` es estable (el código fuente puede depender de él);
  nombre, ayuda y orden se editan. En un modelo: `SystemCatalogField(SystemCatalog.TIPO_IMPACTO)`.
- **Del cliente** (`/c/<cliente>/configuracion/`, rol Administración): grupos impactados,
  unidades (área, oficina, sucursal, departamento), cargos y categorías de responsable.
- **Riesgo y prioridad** (§3.4): `apps/scoring/rules.py`, probado contra las tablas completas.
- Los estados de cada flujo (impacto, actividad, ticket…) se definen en código en su módulo.

## Matriz de Impactos

- `/c/<cliente>/matriz/` abre el tablero (kanban); la lista está en `/c/<cliente>/matriz/lista/`. Quien edita la matriz (Administración, Equipo de cambio) ve todo y
  usa el formulario completo; quien propone (Capitán, Guía, Equipo técnico) usa un formulario
  corto, con "grupo sugerido" si el grupo no existe, y ve debajo la lista de sus propuestas con
  su estado (no abre los impactos).
- Patrocinador y PMO: ve la matriz y comenta; no edita, no cambia estados ni adjunta.
- Ciclo de vida y campos obligatorios para evaluar: `apps/matriz/workflow.py`
  (`REQUIRED_FOR_EVALUATION`, pendiente de la lista final §13.1). Cada cambio de estado queda
  en `Transicion`.
- Riesgo y prioridad se recalculan al guardar; el ajuste manual exige justificación.
- Adjuntos: solo se descargan por la vista con permisos (no hay `/media/` público).
- Fotos por etapa: copia completa de la matriz en JSON, exportable a Excel.

## Ruta

- `/c/<cliente>/ruta/`: actividades de los cuatro frentes con lo planificado y lo ejecutado en el
  mismo registro. Se vinculan a impactos y grupos; sin impacto, la actividad es **huérfana**; un
  impacto activo sin actividades es **descubierto** (filtro en la matriz).
- Cumplimiento calculado (`apps/ruta/models.py: cumplimiento`): a tiempo, con retraso,
  no realizada (vencida), no planificada, pendiente.
- Capitanes ven solo las actividades de sus grupos: se asignan en Configuración → Personas.
- Informe de cumplimiento por etapa o por mes, en pantalla y en PDF (WeasyPrint).
- Adjuntos compartidos: `apps/core/attachments.py`.

## Tablero y dependencias

- `/c/<cliente>/matriz/` (vista por defecto): kanban por estado. Arrastrar cambia el estado con las mismas
  reglas del ciclo de vida (`static/js/tablero.js` + `matriz:mover`).
- Dependencias "Depende de" (`apps/matriz/dependencias.py`): solo avisan, nunca bloquean el
  ciclo de vida. Un impacto está **bloqueado** si depende de uno abierto (Propuesto, Evaluado,
  En atención, Reabierto). Solo el rol Equipo de cambio crea o quita dependencias; no se
  permiten ciclos.

## Bitácora

- `/c/<cliente>/bitacora/`: tickets con flujo nuevo → en clasificación → validado → derivado a
  TI → resuelto → cerrado (`apps/bitacora/workflow.py`; cada paso indica el permiso que exige).
- Fallo grave técnico: se deriva a TI desde Nuevo y se valida en paralelo. Solo los técnicos van
  a TI; TI puede devolverlos con motivo.
- Primera respuesta y resolución se registran solas con los cambios de estado.
- Vista TI en vivo (`/bitacora/ti/`, refresco cada 15 s), métricas (por tipo, por grupo cada 100
  personas, tiempos, recurrencia) y exportación a Excel.
- Un ticket de impacto no anticipado propone un impacto en la matriz. Si existe un origen con
  código `bitacora` en el catálogo de origen, se asigna automáticamente.

## Formularios (verificación de competencias)

- Personas (`/formularios/personas/`): carga CSV o Excel con vista previa; el correo es la única
  columna obligatoria; una columna (normalmente departamento) se asigna al grupo impactado.
- Cuestionarios: siempre 100 puntos. Reparto igual automático (2 decimales) hasta que se editan a
  mano; "Repartir en partes iguales" vuelve al reparto automático. Publicar exige que sumen 100 y
  fija preguntas y puntos. Nota mínima por defecto 80; opción múltiple: todo o nada.
- Enlaces personales firmados (`/f/<token>/`), exportables a Excel/CSV para enviar desde el
  correo del cliente. Intentos y vencimiento por cuestionario.
- Resultados: agregados con tamaño mínimo de grupo (por cliente, por defecto 5); el detalle
  individual solo lo ve el Equipo de cambio. La página del impacto muestra la verificación de su
  grupo.
- Evaluación práctica del líder (`/formularios/listas/`, `/formularios/evaluar/`): lista de
  observación por impacto (cumple / no cumple; certifica quien cumple todos). El equipo del líder
  sale del campo supervisor (= correo del líder) y, si el impacto tiene cuestionario, solo quienes
  lo aprobaron. PDF prellenado para firmar; al subirlo firmado, cada persona queda certificada o
  en refuerzo y se avisa por correo a los guías de su grupo.

## Dashboard

- `/c/<cliente>/dashboard/`: indicadores por frente (Impactos, Comunicación, Movilización,
  Formación, Transversales) y nivel, con semáforo (ícono + texto, nunca solo color), alertas
  (P1 sin criterio, severidad extrema, grupos bajo el umbral de preparación) y filtros por tiempo
  y grupo. Registro de indicadores: `apps/dashboard/indicators.py` (fórmula, fuente, frecuencia).
- Umbrales, responsable y frecuencia por cliente: Configuración → Indicadores del dashboard.
- Datos externos (usuarios activos, adopción 30/60/90, comprensión, formación, diagnóstico):
  carga manual por Administración y Equipo de cambio.
- El índice de preparación es provisional (promedio de impactos atendidos, verificación y
  certificación por grupo) hasta que la metodología lo defina.

## Asistente de la guía (prototipo)

`/c/<cliente>/asistente/` (botón «Pregúntale a la guía» en la Guía de campo): responde preguntas
con la metodología, el glosario y los documentos del cliente de la guía, citando la fuente de cada
dato. Lo puede usar cualquier rol que vea la guía.

- **Sin costo por pregunta:** usa un modelo que corre en un computador propio con
  [Ollama](https://ollama.com). Nada se entrena: en cada pregunta se buscan los fragmentos con más
  palabras en común (`apps/asistente/fuentes.py`) y solo esos van al modelo
  (`apps/asistente/modelo_local.py`).
- **Documentos que lee:** PDF con texto, Word, PowerPoint, Excel, CSV y texto. No lee imágenes,
  PDF escaneados ni enlaces; la página del asistente los lista.
- **Registro:** cada pregunta, respuesta, fuentes y «¿te sirvió?» quedan en `Consulta`.
  Administración ve el historial en `/c/<cliente>/asistente/historial/`.
- **Límite:** `ASISTENTE_LIMITE_DIARIO` preguntas por persona al día (30).

Activarlo, en el computador que corre el modelo (64 GB de RAM alcanzan de sobra):

```sh
ollama pull qwen3:30b-a3b-instruct-2507-q4_K_M   # ~18 GB, una vez; sin razonamiento visible
ollama serve                     # si la app de Ollama no está abierta
```

En `.env`: `ASISTENTE_OLLAMA_URL=http://host.docker.internal:11434` (Ollama en el mismo
computador que Docker) o la dirección del computador con Ollama en la red local (ahí, iniciar
Ollama con `OLLAMA_HOST=0.0.0.0`). Cambiar de modelo: `ASISTENTE_MODELO`. Reiniciar con `make up`.

Las respuestas son cortas (unas tres frases) y solo se muestra la respuesta final: si el
modelo escribe su razonamiento, se descarta. Con Qwen3 se le pide además no razonar, que es lo
que más tiempo toma. Si aun así razona (la respuesta tarda mucho o aparece «usó todo el espacio
razonando» en el historial), usar un modelo sin razonamiento.

Sin GPU cada respuesta tarda de unos segundos a un par de minutos y las preguntas se atienden de
a una. Sirve para probar con pocas personas a la vez, no para 50 en simultáneo.

### Probar el asistente con el modelo real

```bash
docker compose exec web python manage.py probar_asistente
```

Hace al modelo las preguntas de `apps/asistente/casos.py` (unas 36; en CPU puede tardar
media hora o más) y escribe `informe_asistente.md` con cada respuesta, sus problemas
(idioma, largo, citas, datos que faltan, razonamiento) y los tiempos. Con `--limite 5`
prueba solo las primeras cinco; con `--modelo otro:modelo` compara otro modelo instalado.
No guarda consultas ni cuenta para el límite diario.

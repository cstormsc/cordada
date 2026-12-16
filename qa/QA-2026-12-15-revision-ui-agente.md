# Revisión de UI/UX: Cordada (cambios recientes)

**Fecha:** 15/12/2026 · **Alcance:** `96611fe^..main` (menú lateral, sistema de diseño, tableros con arrastrar y soltar, detalle con panel lateral, tonos de columnas y chips, ajustes de accesibilidad y móvil, Guía de campo con tarjetas plegables, buscador y banner del asistente, página del asistente).
**Método:** revisé el código (`static/css/app.css`, `static/js/tablero.js`, `static/js/guia.js`, `static/js/asistente.js` y las plantillas de Matriz, Ruta, Bitácora, Guía y Asistente). Recorrí la app en vivo con el cliente demo Banco Altiplano, como Administración, en escritorio (1366 × 850) y en celular (375 × 812). Pantallas vistas: Inicio, Matriz (tablero y detalle IMP-001), Ruta (lista), Bitácora (lista y tablero), Dashboard, Formularios, Aprendizaje, Guía de campo y Asistente. Solo miré: no envié formularios, no moví tarjetas ni hice preguntas al asistente. Los contrastes están calculados a partir de los valores hex del CSS.
**No incluye:** lo que ya cubrió la revisión del 14/12 (`qa/QA-2026-12-14-revision-ui.md`), salvo cuando sigue abierto o un cambio posterior lo reabrió.

---

## 1. Resumen

**Qué mejoró**
- **Navegación.** El menú lateral, con secciones (Módulos / Referencia / Proyecto) y el orden del trabajo, funciona mucho mejor que la barra anterior. El estado activo se ve claro y en celular el menú se cierra con Escape.
- **Sistema de diseño.** Hay tokens de color, radios y sombras, y un solo estilo para botones, paneles, filtros y tablas. Las pantallas se ven como un mismo producto.
- **Detalle de objetos.** La columna principal más el panel lateral funciona bien: la historia a la izquierda, el estado y las propiedades a la derecha. En celular, «Estado» sube antes de la descripción, lo que está bien pensado.
- **«Para ti» en Inicio.** Es la mejor pieza nueva: cada pendiente tiene número, una línea de color según la gravedad y un enlace filtrado.
- **Guía de campo.** Pasó de unos 15 000 px a 3 460 px gracias a las tarjetas plegables. El buscador ignora tildes, abre lo que coincide y lo resalta.

**Qué no mejoró, o empeoró**
- **Los tableros no caben.** La Matriz tiene 7 columnas: en 1366 px solo se ven 4, y nada avisa que hay más. Además, cada movimiento recarga el tablero y lo devuelve al inicio del desplazamiento.
- **Los tonos de estado perdieron significado fuera del tablero.** Con la alternancia gris/azul/tostado, «Cerrado» (ticket) y «Completado» (actividad) quedan tostados, al lado del ámbar de «Hecha con retraso».
- **Foco y bordes de campos con poco contraste.** El anillo de foco (`--accent-light`) es casi invisible sobre blanco. Afecta a todo quien usa teclado.
- **Celular.** Lo primero que se ve no es lo importante: los filtros tapan el tablero y el banner de la Guía tapa el buscador.
- **El asistente.** Recibe al usuario con una página vacía y técnica: muestra el nombre del modelo y no propone preguntas de ejemplo.

---

## 2. Hallazgos priorizados

### Alta

**A1. El foco del teclado casi no se ve (todas las pantallas)**
- **Qué pasa:** `:focus-visible { outline: 2px solid var(--accent-light) }` (app.css:112) usa `#88bdf2`, con contraste de ≈2,0:1 sobre blanco y ≈1,8:1 sobre `--bg`. No llega al 3:1 que pide WCAG 1.4.11 / 2.4.11. Afecta a tarjetas, menú lateral, enlaces de tabla y botones secundarios.
- **Por qué importa:** el equipo de cambio y la PMO trabajan mucho con teclado (filtros, tablas, formularios largos). Sin un foco visible se pierden, y la app falla un criterio AA básico.
- **Sugerencia:** usar `outline: 2px solid var(--accent); outline-offset: 2px;` en superficies claras y dejar `--accent-light` solo dentro de `.topbar`, por ejemplo con `.topbar :focus-visible { outline-color: var(--accent-soft) }`. También sirve un anillo doble: `box-shadow: 0 0 0 2px #fff, 0 0 0 4px var(--accent)`.

**A2. Tableros: columnas fuera de la vista y el desplazamiento vuelve al inicio después de cada movimiento**
- **Qué pasa:** en la Matriz, a 1366 px, `#board` mide 1725 px de ancho y se ven 1039: «Cerrado», «Reabierto» y «Descartado» quedan fuera, sin sombra ni indicador. Además, `refresh()` en `tablero.js` reemplaza `#board` con `outerHTML` después de cada movimiento. Eso devuelve `scrollLeft` a 0 y vuelve a colapsar «Descartado» (el `x-data` se reinicia).
- **Por qué importa:** quien cierra impactos o tickets trabaja justo en las columnas de la derecha. Cada movimiento lo devuelve a «Propuesto» y tiene que volver a desplazarse. Y quien entra por primera vez no sabe que existen esas columnas.
- **Sugerencia:**
  1. Guardar `board.scrollLeft` antes de `htmx.ajax` y restaurarlo en `htmx:afterSwap`. Lo mismo para el estado abierto o cerrado de «Descartado» (por ejemplo, en `sessionStorage`).
  2. Agregar un degradado en el borde derecho de `.kboard` cuando hay desbordamiento, con `mask-image` o una sombra que dependa del scroll.
  3. En ≥ 1280 px, bajar `.kcol` a `flex: 1 0 13rem` y colapsar por defecto también los estados terminales («Cerrado»), como ya se hace con «Descartado».

**A3. Los colores de estado no significan nada fuera del tablero y chocan con los colores de alerta**
- **Qué pasa:** la regla de que gris, azul y tostado se alternen (app.css:749-789) evita que dos columnas vecinas compartan tono, pero en listas y detalles el color queda sin significado:
  - En la Bitácora, «Validado» (`--col-3`) y «Cerrado» (`--col-6`) son tostados, y «Derivado a TI» es gris.
  - En la lista de la Ruta, «Completado» (tostado) aparece junto a «Hecha con retraso» (`.cump.con_retraso`, ámbar). A simple vista se confunden.
  - En Formularios, un cuestionario «Cerrado» también es tostado.
- **Por qué importa:** en una lista, la persona busca qué necesita su atención. El tostado se lee como «advertencia», justo en los estados terminados. Capitanes y patrocinador no conocen el ciclo de vida de memoria, así que el color debería ayudarles y no confundirlos.
- **Sugerencia:**
  - Dejar el tostado y el ámbar solo para lo que pide atención (Reabierto, En atención si se quiere).
  - Usar una rampa gris → azul para el avance normal y un tratamiento único de «terminado» para Cerrado, Verificado y Certificado (por ejemplo, un chip con borde y ✓).
  - Si se quiere conservar la posición en el ciclo, agregar al chip un indicador pequeño de paso («3/6» o puntos) en lugar de cambiar de tono.

**A4. Panel «Estado» del detalle: el campo «Motivo» no dice a qué botón pertenece**
- **Qué pasa:** en `matriz/detalle.html`, en el bucle de `side-actions`, cada transición es un `<form>`. Cuando la transición pide motivo, aparece un `<input placeholder="Motivo">` sin etiqueta visible antes de su botón. En pantalla queda: [Marcar atendido] / campo «Motivo» / [Descartar]. Parece un campo general o parte de «Marcar atendido». El patrón es el mismo en Ruta y Bitácora (`_estado.html`).
- **Por qué importa:** es la acción principal del detalle. Alguien puede escribir el motivo pensando que es para «Marcar atendido», o pulsar «Descartar» y recibir el globo de «campo obligatorio» del navegador sin entender por qué.
- **Sugerencia:** mostrar solo los botones. Las transiciones que piden motivo deben abrir el mismo `<dialog id="reason-dialog">` que ya usa el tablero: es más coherente y reutiliza código. Si se prefiere sin diálogo, usar un `<details>` con «Descartar…» que despliegue la etiqueta visible «Motivo del descarte» y el botón de confirmar.

**A5. En celular, lo primero que se ve no es lo importante (Matriz y Guía)**
- **Qué pasa:**
  - **Tablero de la Matriz (375 px):** título, acciones, 5 filtros, el texto de ayuda y la leyenda ocupan unos 700 de 812 px. La primera tarjeta aparece debajo del pliegue. El arreglo del 14/12 (filtros en dos columnas) ayudó, pero no basta.
  - **Guía:** `.guia-pregunta-arte` tiene `order: -1`, así que la ilustración sale primero, luego el texto y después el índice. El buscador aparece recién hacia los 900 px.
- **Por qué importa:** guías y capitanes usan la app en terreno, desde el teléfono. Entran a buscar un término o a ver qué tienen asignado, no a ver una ilustración ni un formulario de filtros.
- **Sugerencia:**
  - Bajo 40rem, envolver `.filters` en un `<details>` «Filtros (n activos)» cerrado por defecto y ocultar el `.board-hint` (en celular no se arrastra con comodidad).
  - En la Guía en celular, ocultar `.guia-pregunta-arte` o llevarla al final, y subir `.guia-tools` (buscador) por encima del banner. También se puede compactar el banner a una sola fila con el botón.

### Media

**M1. Tableros: no hay alternativa al arrastre en la tarjeta, y cada tarjeta suma dos paradas de tabulación**
- **Qué pasa:** la única forma de mover un objeto sin arrastrar es entrar al detalle (WCAG 2.5.7, movimientos de arrastre). Además, cada `.kcard` tiene dos enlaces al mismo destino (el código y el título): 14 tarjetas dan 28 paradas de tabulación.
- **Sugerencia:** convertir el código en `<span>` (la tarjeta entera ya abre el objeto gracias a `.kcard-title::after`). Agregar a cada tarjeta un botón pequeño «Mover a…», visible con foco o al pasar el mouse y siempre visible en pantallas táctiles, que abra un menú con los estados de `data-allowed` y llame a la misma función `move()`.

**M2. Los errores al mover una tarjeta desaparecen a los 9 segundos**
- **Qué pasa:** `showMessage()` (`tablero.js`) borra los avisos de error con `setTimeout(9000)`. Al pasar a «Evaluado», el error enumera los campos que faltan, y no alcanza a leerse ni a usarse.
- **Sugerencia:** que los errores queden hasta que se cierren (botón ×) y que incluyan un enlace «Abrir IMP-009 para completar». El cierre automático puede quedar solo para los avisos de éxito.

**M3. La vista por defecto y las URL no son iguales en los tres módulos**
- **Qué pasa:** en `apps/core/navigation.py:35-37`, la Matriz abre en tablero (`/matriz/`), la Ruta en tablero (`/ruta/tablero/`) y la Bitácora en lista (`/bitacora/`). La lista de la Matriz vive en `/matriz/lista/`, mientras que la de los otros dos vive en `/`. Además, el «←» del detalle de impacto siempre vuelve al tablero, aunque la persona haya llegado desde la lista.
- **Sugerencia:**
  - Elegir una regla única: tablero por defecto en los tres, o recordar la última vista de cada persona y módulo.
  - Unificar las URL (`/x/` = vista por defecto, `/x/lista/` y `/x/tablero/`).
  - En el «←», usar el `Referer` o un parámetro `?desde=lista`.

**M4. Asistente: la página vacía y técnica desaprovecha el banner**
- **Qué pasa:**
  - Se muestra «modelo local qwen3:30b-a3b-instruct-2507-q4_K_M» a cualquier usuario (`asistente/index.html`).
  - El estado vacío es un párrafo, sin preguntas de ejemplo.
  - «Sí / No» de `_valoracion.html` usan `.btn`, botones oscuros primarios que compiten con «Enviar» en cada respuesta.
  - Enter envía, y en el teclado del teléfono no hay Shift+Enter, así que no se puede escribir un salto de línea.
  - En `/asistente/` no queda marcado ningún ítem del menú lateral.
- **Sugerencia:**
  - Mostrar el modelo solo en el «Historial» a Administración.
  - Agregar 3 o 4 botones de preguntas de ejemplo según el rol (p. ej. «¿Qué es un impacto descubierto?», «¿Cuándo un P1 necesita criterio de cierre?»).
  - Valoración con `.btn secondary small` o íconos 👍/👎 con `aria-label`.
  - Con `matchMedia('(pointer: coarse)')`, que Enter haga salto de línea.
  - Marcar «Guía de campo» como activa en el menú mientras se usa el asistente.

**M5. Las ayudas «?» son demasiado pequeñas para tocarlas, y la leyenda del tablero está incompleta**
- **Qué pasa:** `.ayuda-btn` mide 1,05rem (≈17 px), bajo el mínimo de 24 px de WCAG 2.5.8. En celular, la línea «Bloqueado ? · Extrema ? · P1 sin criterio ? · Descubierto ?» junta cuatro objetivos minúsculos. Además, las tarjetas muestran «Sin criterio» y «N act.», que no están en la leyenda.
- **Sugerencia:** ampliar el área táctil con un pseudo-elemento (`.ayuda-btn { position: relative } .ayuda-btn::after { content: ""; position: absolute; inset: -4px; }`). Dibujar la leyenda con los mismos chips (`.flag.warn`, `.flag.alert`), para que se vea el color que hay que reconocer, e incluir «Sin criterio».

**M6. Bordes de campos y textos pequeños con poco contraste**
- **Qué pasa:**
  - Los campos usan `--line-strong #cfd7df`, con contraste de ≈1,45:1 sobre blanco. El `textarea` del chat (`.chat-form textarea`) y `.transition input` usan `--line #e1e6eb`, con ≈1,25:1. WCAG 1.4.11 pide 3:1 para el contorno de un control.
  - La línea superior «Asistente de la guía» (`.guia-pregunta-eyebrow`, `#6a89a7`, 0,75rem) tiene ≈3,6:1, menos sobre el degradado, cuando debería tener 4,5:1.
- **Sugerencia:** crear un token `--field-border` cercano a `#8a96a3` (≈3:1) y usarlo en todos los `input`, `select` y `textarea`, sin excepciones locales. Para esa línea superior, usar `var(--muted)` o `var(--accent)`.

**M7. El panel lateral del detalle tiene su propio desplazamiento**
- **Qué pasa:** `.object-side` tiene `max-height: calc(100vh - …)` y `overflow-y: auto` con `overscroll-behavior: contain`. A 850 px de alto aparece una segunda barra de desplazamiento: «Evaluación» y «Derivación» quedan escondidas en una zona que casi nadie desplaza, y la rueda del mouse queda atrapada dentro del panel.
- **Sugerencia:** dejar fijo (sticky) solo `.side-actions` (el estado y el próximo paso) y que el resto del panel se desplace con la página. Si se prefiere mantenerlo todo fijo, quitar `overscroll-behavior: contain`.

**M8. Inicio: las tarjetas de módulos repiten el menú lateral**
- **Qué pasa:** debajo de «Para ti» hay 7 tarjetas idénticas a los ítems del menú lateral. «Configuración» aparece dos veces (en el encabezado y en el menú).
- **Por qué importa:** la parte de la pantalla que sigue a «Para ti» no aporta nada nuevo, y el patrocinador o la PMO, que entran a «ver cómo va», no encuentran ahí el avance ni los hitos.
- **Sugerencia:** en escritorio (≥ 56rem, donde el menú está visible), reemplazar la grilla por «Próximos hitos de la Ruta» o «Actividad reciente». Dejar las tarjetas solo en celular, donde el menú está oculto, y quitar el enlace duplicado a «Configuración».

**M9. Paleta paralela en el Dashboard y varios ámbares distintos**
- **Qué pasa:**
  - `.hero-value`, `.tile-value` y `.status` usan `#0b0b0b`.
  - `.tile-label` y `.tile-detail` usan `#52514e` (un gris cálido ajeno a la paleta).
  - `.status-good`, `.status-warning` y `.status-critical` usan `#0ca30c`, `#fab219` y `#d03b3b`.
  - Para «advertencia» conviven `#f79009` (`.attention`, `.stats li.warn`), `#f0a23a` (prioridad P2), `#fab219` y `--warn-line #f3c27a`.
- **Sugerencia:** agregar `--warn-strong` y `--bad-strong` para trazos e íconos, y reemplazar los valores fijos por `--fg`, `--muted`, `--ok`, `--warn` y `--bad`. Así el Dashboard se ve como el resto y el modo oscuro, si llega, sale casi gratis.

**M10. Los nombres no coinciden entre el menú y la página**
- **Qué pasa:** el menú dice «Formularios», pero el `h1` dice «Verificación de competencias». Además, el botón de los filtros dice «Filtrar» en Matriz, Ruta y Bitácora, y «Ver» en el Dashboard.
- **Por qué importa:** quien busca «Formularios» cree que entró a otra página.
- **Sugerencia:** usar el mismo nombre en el menú y en el `h1` (p. ej. «Formularios» con el subtítulo «Verificación de competencias»), y un solo verbo para filtrar.

### Baja

**B1. La columna «Descartado» colapsada parte su encabezado:** con 10rem de ancho, el «?» baja a una segunda línea. Usar `.kcol.collapsible.collapsed { flex-basis: 11.5rem }` u ocultar el `.ayuda` mientras está colapsada.

**B2. CSS duplicado que se contradice:**
- `.btn.small` está definido dos veces (app.css:111 y 328). La segunda definición lo deja en 0,9rem, casi igual que `.btn`.
- `.para-ti-items` y `.para-ti-avance` están dos veces (432-436 y 678-684).
- `.opciones` está dos veces (307, lista de opciones en Formularios, y 557, grilla de juegos). La segunda borra el sangrado de las opciones del cuestionario.
- `.ok { color: var(--accent) }` choca con `.flag.ok`, que es verde.

Conviene consolidarlo antes de que el archivo (848 líneas) siga creciendo.

**B3. Guía: el índice no queda fijo, y hay encabezados dentro de `summary`:**
- Solo el buscador es sticky. Con 36 tarjetas, ayudaría un `<select>` o una fila de enlaces del índice dentro de `.guia-tools`.
- Los `<h3>` dentro de `<summary>` pierden su papel de encabezado en algunos lectores de pantalla. Se puede probar a verificarlo con VoiceOver o NVDA.

**B4. El bloque «Alertas» del Dashboard es denso:** la etiqueta de estado («Sin alertas» / «Alerta») va antes del título, el título se parte en dos líneas y el número queda solo a la derecha, sin etiqueta. Conviene poner el título primero, el estado como chip y el número con su sustantivo («2 impactos»).

**B5. Barra superior en celular:** «Salir» queda a un toque del avatar y de «Plataforma», así que es fácil tocarlo por error. Conviene moverlo dentro de un menú del avatar (con «Mi perfil»).

---

## 3. Estado de los puntos de la revisión del 14/12

| Punto del 14/12 | Estado | Evidencia |
|---|---|---|
| Cambio 1: chips de estado que alternan gris/azul/tostado | **Implementado** | app.css:749-789. Efecto secundario en listas: ver **A3**. |
| Cambio 2: menú en el orden del trabajo, Guía bajo «Referencia» | **Resuelto** | Verificado en vivo. |
| B1: error 500 en el editor de lecciones | Resuelto (según el informe; no lo volví a probar) | |
| B2: total «0.00 / 100» en un cuestionario publicado | Resuelto (según el informe) | |
| B3: el Patrocinador veía «Nuevo impacto» | Resuelto (según el informe; no probé con ese rol) | |
| B4: Escape no cerraba el menú en celular | **Resuelto** | `base.html`, `@keydown.escape.window`. |
| UI y accesibilidad: filtros en celular | **Mejoró, sigue corto** | Dos columnas, pero el tablero aún empieza debajo del pliegue: ver **A5**. |
| Resto de los arreglos de UI y accesibilidad (19) | Sin regresiones visibles en lo que recorrí | |
| Pendiente: la Guía es muy larga y no tiene buscador | **Resuelto** | 59e0e14 y 450daec: de unos 15 000 a 3 460 px, con búsqueda. |
| Pendiente: índice fijo en la Guía | **Abierto** | `.toc` es `position: static`: ver **B3**. |
| Pendiente: el tablero responde 400 cuando se rechaza un movimiento | **Abierto** | `matriz/views.py:511`, `ruta/views.py:120`, `bitacora/views.py:146` siguen con `status=400`. |
| Pendiente: fechas con el selector nativo del navegador | **Abierto** (decisión de producto) | `DateInput(type=date)` en los formularios de Bitácora, Ruta, Formularios y Dashboard. |
| Pendiente: «Observaciones» editable en personas certificadas | **Resuelto** | `formularios/evaluar.html:24` ahora tiene `disabled` si `not ev.editable`. |

---

## 4. Arreglos rápidos y rediseños mayores

**Arreglos rápidos (una hora o menos cada uno)**
1. Foco visible con `--accent` en superficies claras (A1): 2 líneas de CSS.
2. Guardar y restaurar `scrollLeft` del tablero al recargarlo, y recordar el estado de «Descartado» (A2, parte 1).
3. Errores del tablero que no se cierren solos, con botón × (M2).
4. Ocultar el nombre del modelo y bajar «Sí/No» a botones secundarios pequeños (M4, parcial).
5. Token `--field-border` aplicado a todos los campos, más el color de la línea superior del banner (M6).
6. Área táctil de 24 px para «?» y leyenda completa con chips reales (M5).
7. En celular, el buscador de la Guía antes del banner y la ilustración oculta (A5, parte Guía).
8. El código de la tarjeta como `<span>`, para tener una parada de tabulación por tarjeta (M1, parte 1).
9. Que el `h1` diga lo mismo que el menú, y un solo verbo para filtrar (M10).
10. Limpiar los duplicados `.btn.small`, `.para-ti-*` y `.opciones` (B2), y el ancho de «Descartado» colapsado (B1).
11. Responder 200 con `ok: false` en los tres `mover` (pendiente del 14/12).

**Rediseños mayores (a planificar)**
1. **Semántica de color de estados (A3).** Rampa neutra para avanzar, un solo tratamiento de «terminado», tostado y ámbar solo para pedir atención. Requiere validarlo con 2 o 3 usuarios (capitán, PMO) con listas reales.
2. **Transiciones con diálogo único (A4 + M1).** Un mismo componente «Cambiar estado» en el tablero (menú «Mover a…»), el detalle y el celular, que pida motivo o fecha en un `<dialog>` común.
3. **Tablero en celular.** En lugar de 7 columnas con desplazamiento horizontal, pestañas por estado (o un selector) con una sola columna visible. Junto con los filtros plegables, hace usable el tablero en terreno.
4. **Inicio por rol (M8).** Reemplazar la grilla de módulos por contenido según el rol: hitos y avance para el patrocinador y la PMO, tickets a cargo para los guías, actividades de la semana para los capitanes.
5. **Asistente con un punto de partida (M4).** Preguntas de ejemplo por rol, acceso desde el «?» de cada término («Preguntar sobre esto») y respuestas con la cita destacada.
6. **Consolidar `app.css` en capas** (tokens / base / componentes / módulos) con tokens de estado (`--warn-strong`, etc.), y llevar el Dashboard a esos tokens (M9).

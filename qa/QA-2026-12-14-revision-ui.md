# QA y revisión de UI: Cordada

**Fecha:** 14/12/2026 · **Alcance:** rama `claude/dazzling-fermi-yjyxa0` (rediseño de UI: menú lateral, tableros con arrastrar y soltar, páginas de detalle con panel lateral) con el cliente demo «Banco Altiplano».
**Método:**
- Recorrido automático de todas las páginas alcanzables desde la navegación, con 7 roles, en escritorio (1366 px) y celular (390 px). Registra errores HTTP, errores de JavaScript y de consola, desbordes horizontales, campos sin etiqueta, botones sin nombre, imágenes sin `alt` y páginas sin un solo `h1`.
- Revisión visual página por página.
- Flujos de punta a punta con Playwright.
- Suite de pruebas y lint.

## Resumen

| | |
|---|---|
| Páginas recorridas | 287 (Administración), 288 (Equipo de cambio), 214 (Guía), 48 (Patrocinador), 32 (Capitán), 26 (Equipo técnico), 9 (Líder de área) |
| Errores 500 encontrados | 1 (editor de lecciones): **resuelto** |
| Bugs funcionales | 4: **resueltos** |
| Problemas de UI y accesibilidad | 19: **resueltos** |
| Pruebas | 703 pasan (+4 nuevas); `ruff check` y `ruff format` limpios |

## Cambios pedidos

1. **Chips de estado más distintos.** Los estados alternan gris, azul y tostado, y después repiten los tres un tono más oscuro. Así, dos estados vecinos nunca comparten tono. Se aplica a columnas de tablero, a chips en listas y a detalles de Matriz, Ruta y Bitácora. Ahora también se aplica a cuestionarios, cursos y listas (borrador → publicado → cerrado) y a la certificación del líder (pendiente → aplicado → en refuerzo → certificado). «Descartado» queda casi blanco, con borde punteado.
2. **Menú lateral en el orden del trabajo:** Matriz → Ruta → Ascenso y Aprendizaje → Formularios → Bitácora → Dashboard. La Guía de campo queda aparte, bajo «Referencia», y Configuración bajo «Proyecto». Las tarjetas de la página de inicio siguen el mismo orden. Prueba: `apps/core/tests/test_navigation.py`.

## Bugs encontrados y resueltos

| # | Severidad | Dónde | Qué pasaba | Arreglo |
|---|---|---|---|---|
| B1 | **Alta** | Aprendizaje → editor de lección | Error 500 al abrir cualquier lección con bloques que tienen ítems (pasos, acordeón, quiz). La vista pasaba tuplas donde se esperaba `ItemData`. | Usa `cursos._items()`. Prueba de regresión en `test_cursos.py`. |
| B2 | Media | Formularios → cuestionario publicado o cerrado | «Total: 0.00 / 100» en rojo, aunque las preguntas suman 100. La suma en vivo corría sin campos editables. | La suma en vivo solo corre en borrador; si no, muestra el total del servidor. |
| B3 | Media | Matriz → lista y tablero | El Patrocinador veía «Nuevo impacto» y recibía un 403 al hacer clic. | El botón aparece solo con permiso. Los roles que solo proponen ven «Proponer un impacto». Prueba en `test_tablero.py`. |
| B4 | Baja | Menú lateral en celular | La tecla Escape no cerraba el menú. | Escape lo cierra y devuelve el foco al botón del menú. |

## UI y accesibilidad resueltos

- **Formulario público** (`/f/…`): el título de cada pregunta quedaba montado sobre el borde de la tarjeta. Además, el aviso de confidencialidad salía dos veces, una por el texto de los datos demo.
- **Celular:**
  - Los filtros ocupaban toda la primera pantalla; ahora van en dos columnas.
  - El menú cerrado proyectaba una sombra en el borde izquierdo.
  - El campo «Caso del cliente» se salía de la pantalla.
  - El módulo de tickets del Dashboard quedaba angosto.
  - Las tablas «Ver tabla» del Dashboard ahora se desplazan dentro de su tarjeta.
  - Los fieldsets del editor de bloques eran más anchos que la pantalla.
  - Los nombres de archivo largos no se cortaban.
- **Etiquetas accesibles:** selector de rol en Plataforma, grupo sugerido en Matriz, opciones y «quitar» en el editor de preguntas.
- **Páginas 403 y 404:** explican qué hacer y tienen «Volver al inicio».
- **Detalle de ticket:** solo el paso principal es botón oscuro; los demás son secundarios.
- **Formulario de actividad:** los impactos pasan de un selector múltiple (que obligaba a usar Ctrl+clic) a una lista de casillas con desplazamiento. Los grupos de casillas tienen borde propio.
- **Detalle de impacto:** el estado de las actividades se muestra con chips de color.
- **Configuración:** el título «Catálogos del cliente» tenía poco espacio.
- **Plataforma:** la tabla de clientes ahora va en tarjeta, como el resto.
- **Mi perfil:** la página se abría saltando al campo de contraseña (autofocus).
- **Menú lateral:** un poco más ancho, para que «Ascenso y Aprendizaje» no se corte en dos líneas. La línea del borde llega hasta abajo en páginas largas.
- **Inicio:** las tarjetas de módulos tienen la misma altura.
- **Alertas del Dashboard:** «Sin alertas» ya no se parte en dos líneas.

## Flujos probados de punta a punta

| Flujo | Resultado |
|---|---|
| Capitán propone un impacto; aparece en «Propuesto» para el Equipo de cambio | OK |
| Arrastrar un impacto incompleto a «Evaluado» | OK: se rechaza con la lista de campos que faltan |
| Ticket: Capitán registra → Guía toma, valida y deriva a TI → Técnico resuelve → cierre o reapertura | OK |
| Cuestionario público: envío vacío, envío con respuestas, puntaje, segundo intento | OK (puntaje 60/100 verificado a mano) |
| Curso público: avance de lecciones por pantallas, quiz y llegada al campo | OK (3/4 → 4/4) |
| Líder de área: evaluación práctica de su equipo | OK |
| Invitación desde Plataforma → crear cuenta → entra con el rol correcto | OK |
| Dashboard: personalizar el orden, recargar y restablecer | OK: persiste y restablece |
| Exportaciones: Excel y CSV de Matriz, Ruta, Bitácora, enlaces y personas; PDF del informe de la Ruta y del acta | OK: 200, tipo correcto, el PDF se ve bien |
| Teclado: el enlace «Ir al contenido» es el primer foco; foco visible | OK |

## Regresión final

Repetí el recorrido con Administración (400 páginas) y Patrocinador (48) después de todos los arreglos. No hubo errores 500, errores de JavaScript, campos sin etiqueta ni desbordes de página. Solo quedaron avisos esperados: las descargas de archivos, el 403 de `/plataforma/` para el Patrocinador y una tabla que se desplaza dentro de su tarjeta.

## Pendiente (no bloquea)

- **Guía de campo:** es una página muy larga (unos 15 000 px), sin buscador. Convendría agregar un índice fijo o búsqueda.
- **Tableros:** cuando un movimiento se rechaza, la respuesta 400 queda en la consola del navegador. Es inofensivo, pero podría responder 200 con `ok: false`.
- **Formularios de alta:** las fechas usan el selector nativo del navegador (formato según el idioma del equipo).
- **Evaluación práctica:** en personas ya certificadas, las casillas quedan bloqueadas pero «Observaciones» sigue editable. Hay que confirmar si es intencional.

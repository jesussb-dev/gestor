# OpenCode, Fase 3: lista de sesiones y uso. Plan

> **Para agentes:** sub-skill obligatoria: superpowers:subagent-driven-development o
> superpowers:executing-plans, tarea a tarea. Los pasos usan casillas (`- [ ]`).

**Objetivo:** la lista «Sesiones» de cada proyecto trae también las de OpenCode, con título, contexto
y coste, y cualquiera de ellas se reanuda desde el panel.

**Arquitectura:** un módulo nuevo lee la base SQLite de OpenCode en solo lectura y devuelve
`sesiones.Sesion` con `herramienta="opencode"`. El `Panel` mezcla esas sesiones con las de Claude Code
en `_sesiones` y, al reanudar, la herramienta sale de la propia sesión. El plugin de «En vivo» apunta
el identificador de la sesión nueva, y así funciona «Volver».

**Técnica:** Python 3 (biblioteca estándar: `sqlite3`, `json`), JavaScript del navegador sin
dependencias y el plugin de OpenCode en Node.

**Diseño:** `docs/herramientas/opencode.md` · «Fase 3: lista de sesiones y uso (diseño, 2026-12-19)».

## Restricciones generales

- Solo la biblioteca estándar de Python; nada nuevo que instalar.
- La base se abre así: `sqlite3.connect(f"file:{ruta}?mode=ro", uri=True, timeout=1)`. Solo se
  consultan las tablas `session` y `message`, nunca `account` ni `credential`.
- Se listan las sesiones con `parent_id IS NULL`, con `time_archived IS NULL` y cuyo `directory` sea la
  carpeta del proyecto, tal cual o resuelta con `os.path.realpath`.
- Contexto: `tokens.total` del último mensaje con `role = assistant` y `time.completed`. Coste:
  `session.cost`. Fecha: `time_updated` (ms) en el formato de Claude Code, `%Y-%m-%dT%H:%M:%S.mmmZ` en UTC.
- Identificador de OpenCode: `^ses_[0-9A-Za-z]{10,64}$`.
- Sin base, `[]` sin aviso. Si la base existe y falla, `FalloDeHerramienta` con el motivo. El panel nunca cae.
- Textos de la interfaz en español y con el tono de los que ya hay.
- Pruebas: `python3 -m unittest discover -s tests -t .` y, para una sola,
  `python3 -m unittest tests.test_opencode.<Clase>.<prueba>`. Cada prueba nueva hay que verla fallar
  (estropeando el código un momento si ya pasa).

## Puntos a vigilar en la revisión

1. Un `message.data` que no es JSON válido no tumba la consulta de las demás sesiones (filtrar con `json_valid(data)`).
2. Si el proyecto está en una ruta con enlace simbólico, sus sesiones salen igual (OpenCode guarda el `cwd` resuelto).
3. Una sesión recién abierta, sin respuesta acabada, sale con contexto `None` («—»), no con 0.
4. Si la base tiene otro esquema (falta `cost`), la lista sigue con las de Claude Code y avisa.
5. Un `reanudar` con el identificador de una sesión de otra carpeta da 404 y no lanza nada.

---

### Tarea 1: leer las sesiones de OpenCode de la base

**Ficheros:**
- Crear: `gestor/herramientas/opencode_base.py`
- Modificar: `gestor/sesiones.py` (campo `herramienta` y `es_id_de_opencode`), `gestor/config.py` (ruta `opencode`)
- Pruebas: `tests/test_opencode.py` (clase nueva `LaBase`, ayudante `crear_base`)

**Interfaces:**
- Produce:
  - `sesiones.Sesion` gana un último campo, `herramienta: str = "claude-code"`.
  - `sesiones.es_id_de_opencode(texto) -> bool`.
  - `config.Configuracion.opencode: Path = Path.home() / ".local" / "share" / "opencode"`, añadida a `_RUTAS`.
  - `opencode_base.BASE = "opencode.db"`.
  - `opencode_base.sesiones_de(datos: Path, carpeta: Path) -> list[Sesion]`, de la más reciente a la
    más antigua. Lanza `FalloDeHerramienta("No se pudieron leer las sesiones de OpenCode: <error>")`.

- [ ] **Paso 1: escribir las pruebas que fallan.** `crear_base(datos, sesiones, mensajes)` crea
  `datos/opencode.db` con los `CREATE TABLE` reales de `session` y `message` de la 1.19.6, copiados en
  la constante `ESQUEMA_1_19_6`. Las pruebas de `LaBase`:
  - `test_da_las_de_la_carpeta_con_titulo_fecha_contexto_y_coste`: dos sesiones en la carpeta y una en
    otra. Salen dos, la más reciente primero. `titulo`, `coste` y `herramienta == "opencode"`;
    `fecha == "2027-01-15T08:00:00.000Z"` para `time_updated = 1800000000000`; `rama == ""`.
  - `test_el_contexto_es_el_del_ultimo_mensaje_acabado`: mensajes del asistente con `total` 100
    (acabado), 300 (acabado) y 900 (sin `completed`). Sale 300. Una sesión sin mensajes da `None`.
  - `test_sin_subagentes_ni_archivadas`: una con `parent_id` y otra con `time_archived` no salen.
  - `test_un_mensaje_roto_no_estropea_la_lista`: un `message.data = "no es json"` y la sesión sale igual.
  - `test_la_carpeta_por_enlace_simbolico`: se consulta por un enlace a la carpeta guardada y sale.
  - `test_sin_base_es_lista_vacia` y `test_otro_esquema_avisa`: una tabla `session` sin `cost` lanza
    `FalloDeHerramienta` con «No se pudieron leer las sesiones de OpenCode» en el mensaje.
  - `test_los_identificadores_de_opencode`: `es_id_de_opencode("ses_d73bbef65ffeq3bCG7sgHzEyMd")` es
    verdadero; `"-s"`, `"ses_"`, `"ses_a b"` y un UUID son falsos.
- [ ] **Paso 2:** `python3 -m unittest tests.test_opencode.LaBase`: falla (no existe el módulo).
- [ ] **Paso 3:** escribir `sesiones_de` y lo demás. Hay dos consultas: las sesiones y, para el
  contexto, un `SELECT session_id, json_extract(data, '$.tokens.total') … WHERE json_valid(data) AND
  role assistant AND completed IS NOT NULL ORDER BY time_created`, del que se queda el último por sesión.
  Cerrar la conexión con `contextlib.closing`.
- [ ] **Paso 4:** la clase pasa, y la suite entera también (el campo nuevo tiene valor por defecto).
- [ ] **Paso 5: commit.**

### Tarea 2: el gasto de 5 horas sale de la base

**Ficheros:** modificar `gestor/herramientas/opencode.py`; pruebas en `tests/test_opencode.py`
(rehacer `ElGastoDeCincoHoras` y quitar `Salidas`).

**Interfaces:**
- Consume: `opencode_base.BASE` y `crear_base` de la tarea 1.
- Produce:
  - `opencode_base.gasto_desde(datos: Path, desde: float) -> float | None`: la suma del `cost` de los
    mensajes del asistente con `time.created >= desde*1000`, de todas las carpetas. Sin base o con la
    base ilegible, `None`.
  - `OpenCode(modelo, ejecutable="opencode", datos=None)`: `datos` es la carpeta de la base, por
    defecto `config.Configuracion.opencode`. `gasto_5h(ahora)` pasa a ser
    `gasto_desde(self.datos, ahora - 5 * 3600)`; se quitan `ejecutar` y `_pedir`.

- [ ] **Paso 1: pruebas.**
  - `test_suma_las_ultimas_5_horas_de_todas_las_carpetas`: mensajes de 0,5 y 0,25 dentro de la ventana
    en dos carpetas, y uno de 9,0 de hace 6 h. Total 0,75.
  - `test_no_cuenta_lo_que_no_es_del_asistente_ni_costes_raros`: un usuario con `cost`, un `cost` true
    y un `cost` texto suman 0.
  - `test_sin_base_es_none`.
  - `test_base_ilegible_es_none`.
- [ ] **Paso 2:** verlas fallar.
- [ ] **Paso 3:** escribirlo. En `Panel.__init__`, `OpenCode(..., datos=configuracion.opencode)`.
- [ ] **Paso 4:** pasan `tests.test_opencode` y `tests.test_cuota_panel`.
- [ ] **Paso 5: commit.**

### Tarea 3: el panel mezcla las listas y reanuda con la herramienta de la sesión

**Ficheros:** modificar `gestor/herramientas/opencode.py`, `gestor/servidor.py` y `gestor/herramientas/base.py`
(docstring: `listar_sesiones` devuelve `Sesion` con su `herramienta`); pruebas en
`tests/test_opencode.py` · `ConOpenCode` (su `setUp` monta `OpenCode(MODELO, datos=…)` con
`crear_base` en una carpeta del temporal).

**Interfaces:**
- Consume: `sesiones_de`, `es_id_de_opencode`, `OpenCode(datos=…)`.
- Produce:
  - `OpenCode.capacidades`: `reanudar=True, listar_sesiones=True, uso=True` (lo demás, igual).
  - `OpenCode.listar_sesiones(proyecto, configuracion) -> list[Sesion]`, que es `sesiones_de(self.datos, proyecto.ruta)`.
  - `OpenCode.orden_de_sesion(…, continuar=False, avisos=None, reanudar=None)`: con `reanudar`, termina
    en `["-s", reanudar]`. Lanza `ValueError` si no es `es_id_de_opencode`.
  - `Panel._todas_las_sesiones(proyecto) -> tuple[list[Sesion], list[str]]`: Claude Code más cada otra
    herramienta con `capacidades.listar_sesiones`, por `fecha` descendente, y los mensajes de
    `FalloDeHerramienta`. `_sesiones(proyecto)` devuelve solo la lista y sigue volcando al libro.
  - `Panel.volcar` anota con `sesion.herramienta`.
  - `GET /api/proyecto` gana `"aviso_sesiones": [str]`; cada sesión lleva `"herramienta"`.
  - `Panel.abrir_sesion` con `reanudar` busca la sesión en la lista mezclada (404 si no está) y usa su
    herramienta. Si el cuerpo trae otra `herramienta`, da 409 «Esa sesión es de <nombre>». Para OpenCode,
    `_abrir_con_otra(proyecto, otra, continuar, fuera, reanudar=None, titulo=None)` abre con
    `sesion=reanudar` en la terminal y en `vigia.seguir`, y «Volver» sale de `abiertas.de_sesion`
    bajo `self._apertura`, como con Claude Code.

- [ ] **Paso 1: pruebas** (en `ConOpenCode`, con una sesión de OpenCode en `self.repo`):
  - `test_el_detalle_mezcla_las_dos_herramientas_por_fecha`: en `/api/proyecto`, la de OpenCode (más
    reciente) va primero con `herramienta == "opencode"` y la de Claude Code (`ID`) después; `aviso_sesiones == []`.
  - `test_la_lista_de_proyectos_cuenta_las_dos`: `/api/proyectos` → `sesiones == 2` y
    `ultima_actividad` es la fecha de la de OpenCode.
  - `test_el_coste_de_opencode_va_al_libro`: tras pedir el detalle, `self.panel.libro.totales()` incluye
    el coste de la sesión de OpenCode.
  - `test_reanudar_una_de_opencode_dentro_y_fuera`: dentro, la orden acaba en `["-s", <id>]`, con
    `pedida["sesion"] == <id>` y el plugin cargado. Una segunda petición devuelve la misma terminal y no
    abre otra. Fuera, `lanzamientos` acaba en `["-s", <id>]`.
  - `test_reanudar_una_de_claude_en_un_proyecto_de_opencode`: con `herramienta: opencode` en la ficha,
    `{"reanudar": ID}` abre `claude` (antes daba 409).
  - `test_una_base_ilegible_avisa_y_deja_las_de_claude`: se rompe el esquema; sale la de Claude Code y
    `aviso_sesiones` trae «No se pudieron leer las sesiones de OpenCode».
  - En `test_lo_que_opencode_no_hace_se_rechaza_con_su_motivo`, el caso
    `{"herramienta": "opencode", "reanudar": ID}` pasa a 409 con «Esa sesión es de claude-code», y uno
    nuevo, `{"reanudar": "ses_deotracarpeta0000"}`, da 404 «no es de este proyecto».
  - En `Adaptador`, `test_declara_lo_poco_que_ofrece` se pone al día con las capacidades nuevas, y
    `test_reanudar_pide_esa_sesion_y_rechaza_lo_que_no_es_un_id` comprueba `-s` y el `ValueError` con `"--help"`.
- [ ] **Paso 2:** verlas fallar.
- [ ] **Paso 3:** escribirlo.
- [ ] **Paso 4:** pasan `tests.test_opencode`, `tests.test_servidor` y `tests.test_herramientas`.
- [ ] **Paso 5: commit.**

### Tarea 4: el plugin apunta el identificador de la sesión nueva

**Ficheros:** modificar `gestor/herramientas/opencode_vivo.js` y `gestor/vivo.py` (`Seguimiento.apuntar`);
pruebas en `tests/test_opencode.py` · `ElPluginDeEnVivo`.

**Interfaces:**
- Produce: con `session.created`, la línea `{"s": "inicio", "origen": "startup", "sesion": info.id}`
  solo si `info.parentID` está vacío. Una sesión hija (subagente) no apunta nada. `Seguimiento`
  acepta `sesion` si es `es_id` o `es_id_de_opencode`.

- [ ] **Paso 1: pruebas.** En `PRUEBA_DEL_PLUGIN`, `session.created` trae `properties: { info: { id:
  'ses_d73bbef65ffeq3bCG7sgHzEyMd' } }`, y le sigue otro con `parentID` que no debe apuntarse. En
  `test_apunta_lo_que_vivo_py_entiende_y_nada_mas`, la primera línea trae esa `sesion`, sigue habiendo
  un solo `inicio` y `seguimiento.sesion` es ese identificador.
- [ ] **Paso 2:** verlas fallar.
- [ ] **Paso 3:** escribirlo.
- [ ] **Paso 4:** pasan `tests.test_opencode` y `tests.test_vivo`.
- [ ] **Paso 5: commit.**

### Tarea 5: la interfaz enseña la etiqueta y el aviso

**Ficheros:** modificar `gestor/web/app.js` (`pintarSesiones` y `sesionesEncontradas`).

- [ ] **Paso 1:** en la fila, si `sesion.herramienta !== 'claude-code'`, una pastilla «OpenCode» junto
  a la fecha. Los nombres salen de `NOMBRE_DE_HERRAMIENTA = { opencode: 'OpenCode' }`, y si falta, el
  nombre crudo. El texto vacío pasa a «Aún no hay sesiones en esta carpeta. La primera la abre el botón
  «Nueva sesión».». Si hay `aviso_sesiones`, cada uno va en una línea discreta bajo la cabecera de la lista.
- [ ] **Paso 2: comprobar en el navegador.** Gestor de verdad, con bóveda desechable y la configuración
  apuntando al OpenCode desechable (`opencode` = su carpeta de datos, `herramientas.opencode.ejecutable`
  = su binario), y Chrome sin ventana (`herramientas/navegador/LEEME.md`). Se ven la etiqueta, el
  contexto, el orden mezclado y el aviso con una base rota. Con la skill `grabar-prueba`, vídeo de
  «Reanudar» de una sesión de OpenCode, de su interfaz recordando la conversación y de «Volver», en
  `~/Videos/pruebas/Gestor/opencode-fase3/2026-12-19-opencode-fase3.webm`. Mirarlo antes de afirmar nada.
- [ ] **Paso 3: commit.**

### Tarea 6: comprobación real y documentación

- [ ] **Paso 1:** con el OpenCode desechable y la interfaz real, abrir una sesión nueva desde el panel
  y comprobar en el fichero de avisos que la línea `inicio` trae `sesion`. Comprobar también que la
  forma de `session.created` es `properties.info`.
- [ ] **Paso 2:** poner al día `docs/herramientas/opencode.md`:
  - En «Fase 2», «Reanudar una concreta… espera a la Fase 3» pasa a hecho.
  - «Gasto de las últimas 5 horas» se rehace: sale de la base y se arregla el fallo de alcance.
  - En «Fase 3», qué se comprobó y con qué orden.
  - El docstring de `opencode.py`.
- [ ] **Paso 3:** la suite entera, con la salida leída y los casos contados.
- [ ] **Paso 4:** commit. Después, en la bóveda: la línea de OpenCode en `Mapa.md` y la tarea en
  `Tareas.md`. Desinstalar el OpenCode desechable (borrar `…/scratchpad/oc`).

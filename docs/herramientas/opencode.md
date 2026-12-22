# OpenCode: qué ofrece de lo que usa el Gestor

Fase 0 del plan de varias herramientas, con la plantilla de `claude-code.md`. Investigado el
2026-12-18: primero con su documentación oficial (`https://opencode.ai/docs/…`) y después **instalado
(`npm`, `opencode-ai` 1.19.6) en una carpeta desechable con `HOME` y `XDG_*` aislados, ya borrada**.

Cómo leer las marcas:
- **comprobado** = ejecutado de verdad con esa versión.
- **documentado** = lo dice la documentación y no se ejecutó.
- **sin comprobar** = ni una cosa ni la otra.

**Aviso:** la documentación que se leyó estaba incompleta o era de otra generación. Decía que no había
`--model`, reanudar, `session list`, `export` ni `run` con opciones, y todo eso existe. Antes de
apoyarse en la documentación, ejecutar `opencode --help`.

Detalles de la instalación: npm 12 no ejecuta el `postinstall` del paquete, y sin él `opencode` se
niega a arrancar; hubo que ejecutar `node postinstall.mjs` a mano. Una instalación del Gestor tendría que
tenerlo en cuenta. `opencode debug paths` lista un directorio `tmp` en `/tmp/opencode`, fuera de
`XDG_*`: lo crea al ejecutar.

## Las seis capacidades del panel

1. **Sesión nueva en la terminal del panel.** `opencode [proyecto]` abre la interfaz en esa carpeta
   (comprobado: **arranca en una pseudoterminal de 40×120** con pantalla alternativa, acepta texto,
   responde, y sale con dos Ctrl+C con código 0; la respuesta consta en la sesión guardada). Opciones comprobadas en
   la ayuda: `-m, --model proveedor/modelo`, `--agent`, `--prompt`, `--auto` («aprobar los permisos no
   denegados explícitamente, peligroso»), `--pure` (sin plugins externos), `--port`, `--hostname`,
   `--mini`.
   - **Carpeta extra:** no hay `--add-dir`. Sin comprobar `references` de la configuración.
   - **Instrucciones extra, por sesión y sin escribir en el repositorio: comprobado.** No hay opción
     de la CLI, pero sirven dos variables de entorno: `OPENCODE_CONFIG_CONTENT='{"instructions":["/ruta/
     resumen.md"]}'` (JSON en la propia variable) y `OPENCODE_CONFIG=/ruta/conf.json`. En las dos, el modelo
     siguió la regla del fichero, y el control sin variable no. Es el equivalente de
     `--append-system-prompt-file` de Claude Code. También valen un `opencode.json` con `instructions`
     en la carpeta y `AGENTS.md` (ver abajo).
2. **Reanudar.** Comprobado: `opencode run -s <id> "…"` retomó la sesión (el modelo recordó lo anterior).
   Existen `-c, --continue` (la última), `-s, --session <id>` y `--fork`, tanto en la interfaz como en
   `run`. Comprobado con varias sesiones: `-c` retoma la **última sesión de esa carpeta**, no la última
   de todas (dos sesiones en una carpeta y una en otra: cada `-c` recordó la suya). Para el panel,
   reanudar por `-s <id>` es lo seguro.
3. **Nombrar.** Comprobado: `opencode run --title "x" "…"` pone el título; sin él es
   `New session - <fecha ISO>`. Para la interfaz no hay opción `--title` en su ayuda.
4. **Listar sesiones y medir uso.** Todo comprobado:
   - `opencode session list --format json [-n N]` da `id` (`ses_…`), `title`, `created` y `updated`
     (milisegundos), `projectId` y `directory`. `session delete <id>`.
   - `opencode export <id>` da JSON `{info, messages}`; cada mensaje del asistente lleva
     `tokens {total, input, output, reasoning, cache {read, write}}`, `cost`, `modelID`, `providerID`,
     `path.cwd`. Es el equivalente a leer los `.jsonl` de Claude Code, pero por una orden.
   - `opencode stats` (`--days`, `--models`, `--project`) resume uso y coste.
   - Base de datos en `$XDG_DATA_HOME/opencode/opencode.db` (`opencode db path`); `opencode db "<SQL>"`
     ejecuta una consulta (es SQLite; la orden usa su `sqlite3`). El esquema, en «Fase 3».
5. **«En vivo» (ganchos): comprobado, funciona.** Con un plugin de prueba que registraba lo que recibía:
   - **Formato que exige 1.19.6 (el «V1»):** un fichero `.js` con `export default { id, async server(input) {
     return { …ganchos… } } }`. El formato `Plugin.define({ id, setup(ctx) })` de la documentación actual
     **no sirve para esto**: `setup` se ejecuta, pero con un contexto distinto (`agent`, `catalog`, `command`,
     `skill`…, sin ganchos de herramienta ni de sesión) y el cargador acaba diciendo «must default export an
     object with server()». `server(input)` recibe `client`, `project`, `worktree`, `directory`,
     `serverUrl` y `$`.
   - **Ganchos que funcionaron:** `event` (todos los sucesos), `chat.message`, `tool.execute.before`
     (`tool`, `sessionID`, `callID`, y `args` en el segundo argumento) y `tool.execute.after` (`title`,
     `metadata`, `output`). `permission.ask` no llegó a dispararse con `--auto`.
   - **Sucesos vistos:** `session.created`, `session.updated`, `session.status` (`busy` e `idle`),
     `session.idle`, `session.diff`, `message.updated` (el del asistente trae `tokens {total, input,
     output, reasoning, cache}` y `modelID`), `message.part.updated`, `message.part.delta`.
   - **Equivalencias con los ganchos de Claude Code:** `SessionStart` ≈ `session.created`;
     `UserPromptSubmit` ≈ `chat.message`; `PreToolUse`/`PostToolUse` ≈ `tool.execute.before`/`after`;
     `Stop` ≈ `session.idle`. **No hay `PostToolUseFailure`**: un fallo llega como `tool.execute.after` con
     `metadata.exit` distinto de 0 (`ls /noexiste` dio `exit: 2`).
   - **Por sesión y sin tocar el proyecto: sí.** `OPENCODE_CONFIG_CONTENT='{"plugin":["file:///ruta/
     index.js"]}'` cargó el plugin desde una carpeta sin `.opencode`, y esa carpeta siguió vacía. Ojo: la
     clave es **`plugin` en singular**; `plugins` (la de la documentación) se descarta con el aviso
     «Omitted native setting that cannot be represented in V1». Debe ser un fichero `file://`.
   - **Diferencia de fondo con Claude Code:** el plugin es código dentro del proceso de OpenCode (puede
     escribir ficheros con `node:fs`, probado), no una orden con JSON por la entrada estándar. El
     equivalente de `gancho.py` sería un plugin que anota los sucesos en un fichero o una URL del Gestor.
   - `--pure` los desactiva (comprobado: con `--pure` el plugin no se cargó).
   - **Aviso:** `run` sin `--auto` **se queda colgado** si el modelo usa `bash`: pide un permiso que nadie
     puede conceder. Y `timeout` con SIGTERM no lo mata: usar `timeout -s KILL`. Un agente autónomo debe
     usar `--auto` o permisos explícitos y un tope duro.
6. **Agente autónomo.** Comprobado: `opencode run "<texto>"` sin interfaz, con `--format json` (sucesos
   crudos), `--dir`, `--title`, `-f` (adjuntos), `-m`, `--agent`, `--auto`, `--attach <url>` y
   `--port`. **Servidor comprobado:** `opencode serve --port N` con `OPENCODE_SERVER_PASSWORD` (usuario
   `opencode`; sin clave da 401) y `opencode run --attach <url> -p <clave> --dir <carpeta>`.
   - **Ver lo que está trabajando:** `GET /session/status` devuelve `{"<id>": {"type": "busy"}}`
     mientras corre y `{}` al acabar (comprobado). **`GET /api/session/active`, que citaba la
     documentación, devolvió siempre vacío, incluso con una sesión trabajando**: no sirve.
   - **Parar:** `POST /session/{id}/abort` dio 200, la sesión dejó de estar ocupada y el
     `run --attach` terminó (comprobado). `POST /api/session/{id}/interrupt` está en el esquema
     (`GET /doc`) pero no se probó.
   - `GET /api/session` lista las sesiones (`data` y `cursor`), con modelo, tokens, coste, título y
     `location.directory`.
   - Es un servidor local que habría que gestionar (puerto y clave).
   - Worktrees: solo la clave `worktree.directory` (documentado); no hay `--worktree` en la ayuda.

## Lo extra de la plantilla

- **Modelos sin credenciales:** comprobado: `opencode run` funcionó sin ninguna clave con el modelo
  gratuito `big-pickle` (proveedor `opencode`). **Esa prueba envió a un servicio externo los textos
  «hola», «¿qué te dije antes? …» y «adiós»**; nada más. Una sesión del panel enviaría el código del
  proyecto a quien sirva ese modelo, así que conviene fijar `-m` y no depender del gratuito.
- **Instrucciones del proyecto, comprobado:** `AGENTS.md` en la carpeta se aplica; con solo un
  `CLAUDE.md` también (respaldo); y `instructions` de `opencode.json` también. En las tres el modelo
  cerró su respuesta con la palabra pedida en el fichero. Los proyectos del usuario ya tienen reglas
  pensadas para Claude Code, y OpenCode las leería. Cuál manda si hay `AGENTS.md` y `CLAUDE.md` a la
  vez, no se probó.
- **Confianza de carpetas:** ni `run` ni la interfaz, sobre carpetas nuevas y sin git, **preguntaron
  nada** (comprobado). No hay un equivalente a la confianza de `--add-dir` de Claude Code.
- **DeepSeek:** `opencode models` sin cuenta lista `opencode/deepseek-v4.1-flash-free` y
  `run -m opencode/deepseek-v4.1-flash-free` respondió (comprobado): es un modelo DeepSeek servido por
  OpenCode, gratis y sin clave, con el mismo aviso de privacidad. `opencode models deepseek` da «Provider
  not found: deepseek» sin cuenta: el proveedor DeepSeek directo con clave propia, o por el proveedor
  genérico documentado, **no se probó**.
- **Skills:** no se han leído ni probado.

## Qué queda sin comprobar

Los plugins con la interfaz (solo se probaron con `run`), `POST /api/session/{id}/interrupt`, el
proveedor DeepSeek con clave propia, qué manda si hay `AGENTS.md` y `CLAUDE.md` a la vez, `--auto` en
la interfaz y qué sucesos emite `run --format json`.

## Fase 2: cómo la usa el Gestor (hecha 2026-12-18)

Abrir una sesión nueva y continuar la última, en la terminal del panel o en Konsole, con «En vivo»
(ver abajo). La lista de sesiones, el uso de cada una y reanudar una concreta llegaron con la Fase 3 (abajo); sin
agente (Fase 4). Código: `gestor/herramientas/opencode.py`.

- **Configuración** (`~/.config/gestor/config.json`): desde el 2026-12-20 OpenCode **se detecta solo**
  (ver «Detección», abajo); `"herramientas": {"opencode": {"modelo": "proveedor/modelo", "ejecutable":
  "opencode"}}` solo hace falta para fijar otro modelo u otro ejecutable. Opcional, `"herramienta": "opencode"`
  como la de siempre. Un proyecto puede elegir la suya con `herramienta: opencode` en la cabecera de su
  `Ficha.md`; si no se puede usar, se abre con Claude Code.
- **Orden:** `env OPENCODE_CONFIG_CONTENT={"instructions":["<resumen>"]} opencode -m <modelo> [--continue]`.
  Con `env` por delante, la misma orden sirve en el panel y en Konsole. El resumen va por `instructions`
  y no se escribe nada en el proyecto.
- **Continuar** es `--continue`: la última sesión **de esa carpeta** (comprobado en Fase 0). Reanudar una
  concreta por identificador (`-s <id>`) llegó con la Fase 3, que es la que las lista.
- **Panel:** si hay más de una herramienta, la cabina enseña «Abrir con» (por proyecto, en memoria de la
  página) y, con OpenCode, «Continuar la última de esta carpeta». «Crear ficha» y los agentes siguen
  siendo de Claude Code.
- **Límites que se ven:** no hay `--add-dir`, así que la bóveda solo llega por el resumen (leer otros
  ficheros de ella puede pedir un permiso); el título de la sesión no se puede fijar; el resumen de arranque son unas 76 palabras de la bóveda desechable, no
  se ha medido con una real.
- **Comprobado (2026-12-18):** con un `opencode` de mentira (no está instalado): la orden llega intacta,
  con su JSON, por la pseudoterminal real y en la carpeta del proyecto; la interfaz, con Chrome sin
  ventana (`OPENCODE=<ruta> python3 herramientas/navegador/lanzar.py falso …`). **Sin comprobar con el
  `opencode` real en la interfaz** (`--continue` junto a `-m` y a `OPENCODE_CONFIG_CONTENT`).

## «En vivo» con OpenCode (2026-12-19)

Dentro del panel, la sesión carga un plugin del Gestor (`gestor/herramientas/opencode_vivo.js`, formato
`server()`) con `OPENCODE_CONFIG_CONTENT` → `plugin`, y le dice dónde apuntar con `GESTOR_AVISOS`. Escribe
en el mismo formato de líneas que `gancho.py`, así que `vivo.py` lo lee igual. En Konsole no hay plugin.

- **Comprobado con 1.19.6, también en su interfaz (TUI):** las herramientas son `read`, `edit` y `write`, con
  la ruta en `args.filePath`; `tool.execute.before`/`after` dan lo leído y editado (la lectura de un fichero que
  no existe llega con `before` y **sin `after`**: no cuenta, como un permiso denegado); `session.idle` es el fin
  de turno; el contexto sale de `tokens.total` del último mensaje del asistente ya completado (lo mismo
  que enseña OpenCode en su barra lateral) y el modelo, de `modelID`.
- **Se ve:** contexto y aro de aviso, modelo, archivos leídos, editados y creados (en vivo), «trabajando». Una
  lectura seguida de una edición del mismo fichero cuenta como editado, como con Claude Code.
- **No se ve:** skills (`skills: null`; la columna dice «Esta herramienta no avisa de sus skills»), otras
  herramientas que tocan ficheros (`apply_patch`, `bash`: no se miran) y la rama sale de git.
- **Prueba:** `tests/test_opencode.py` · `ElPluginDeEnVivo` ejecuta el plugin con `node` de verdad.

### El freno del modelo (2026-12-22)

Si un mensaje va a ir a un modelo que no es el que pidió el panel (`GESTOR_MODELO`), el plugin corta el
primer envío y dice a cuál iba; al enviarlo otra vez, pasa. Avisa una vez por modelo distinto y sesión
abierta. Así, un modelo que OpenCode rechaza y cambia por uno gratuito no recibe el código sin que se sepa.

- **Dónde:** `chat.message` decide y `chat.params` corta, también la petición del título, que lleva lo escrito
  y sale antes que la respuesta. Un error lanzado en `chat.message` también impide el envío, pero la interfaz
  borra el mensaje y no enseña el motivo.
- **Comprobado en la interfaz del 1.19.6** (pseudoterminal, carpeta aislada): pidiendo
  `opencode/glm-5.3-flash-free`, el primer mensaje se cortó con el aviso a la vista y el segundo respondió con
  Big Pickle; pidiendo `opencode/big-pickle`, no interviene.
- **Subagentes:** pasan sin aviso, porque pueden tener modelo propio. Comprobado con uno real (`task`, con
  `opencode/deepseek-v4.1-flash-free` y la principal en Big Pickle): su `session.created`, con `parentID`, llega
  antes que su mensaje. Tampoco apuntan en «En vivo» su contexto, su modelo ni su fin de turno; sí los
  ficheros que tocan. Uno retomado (`task_id`) tras cerrar y abrir OpenCode no repite ese suceso, y el freno lo
  cortaba (visto con el real); por eso el plugin pregunta por cada sesión que no conoce
  (`client.session.get`, 3–5 ms).
- **No cubre** Konsole (sin plugin). El agente autónomo no lo
  necesita: `opencode run` con ese mismo modelo rechazado termina con error, sin usar otro.

### La barra lateral

El panel no la toca (decidido el 2026-12-22): se oculta a mano con Ctrl+X y B. OpenCode la guarda como
preferencia global (`sidebar`, por defecto `auto`, en `kv.json` de su carpeta de estado) y no se encontró un
ajuste por sesión. Sin comprobar: que ocultarla una vez valga para las siguientes sesiones.

### Uso de las últimas 5 horas

`OpenCode.uso_5h` (`gestor/herramientas/opencode.py`) lee de su base (`opencode_base.uso_desde`) los mensajes
del asistente creados en las últimas 5 h, de todas las carpetas: reparte su `tokens.total` en diez tramos
de media hora y suma los tokens y el `cost`. OpenCode no tiene ventana de cuota propia, así que no hay
límite que llenar: en la franja de arriba sale una píldora «5 h» con el dorado de la ventana de 5 h de
Claude Code, una columna por tramo (altura con la raíz de sus tokens frente a la mayor; la cifra, en su
título), la suma de tokens y los dólares, o «sin uso». El panel lo recuerda 10 s: la página lo pide al
acabar cada turno. La franja solo sale en el modo sesión, con la herramienta de la sesión que se ve; en la
cabina no sale. Comprobado en
Chrome sin ventana con el `opencode` real y el `claude` de mentira, pasando de una pestaña a otra (vídeo
`~/Videos/pruebas/Gestor/medidores-opencode/2026-12-20-franja-sigue-a-la-herramienta.webm`).

Historia: la primera versión (2026-12-19) usaba `session list` + `export`; la Fase 3 comprobó que
`session list` solo da las del proyecto de la carpeta desde la que se lanza, así que solo veía las de la
carpeta del Gestor, y pasó a sumar el `cost` en la base («gasto 5 h ≈ X $», un texto sin barra). Con
modelos gratuitos siempre daba 0,00 $; desde el 2026-12-20 se dibujan los tokens (rama
`medidores-opencode`). Con un modelo de pago, sin comprobar: todo lo probado costaba 0.

## Fase 3: lista de sesiones y uso (diseño, 2026-12-19)

Para qué: ver en la lista del proyecto todas sus sesiones, de Claude Code y de OpenCode, con título,
contexto y coste, y reanudar una sesión de OpenCode concreta (hasta ahora, solo «la última de esta carpeta»).

**Comprobado antes de escribir esto** (1.19.6 en carpeta desechable, cuatro sesiones con `big-pickle`):
- `session list` solo da las sesiones **del proyecto de la carpeta desde la que se lanza**. Para OpenCode
  un proyecto es el primer commit de git (dos carpetas con el mismo primer commit son el mismo proyecto,
  y la lista trae las de las dos); fuera de git es `global`. Desde una carpeta sin sesiones no imprime
  nada. Cada llamada tarda ~1,1 s (arranca Node). Por eso `gasto_5h`, lanzado desde la carpeta del
  Gestor, solo veía las sesiones de esa carpeta.
- La base `~/.local/share/opencode/opencode.db` (SQLite en modo WAL) se abre en solo lectura sin estorbar
  (si faltan, la lectura deja creados `opencode.db-wal` y `opencode.db-shm`, que son de SQLite y no estorban).
  La tabla `session` tiene por sesión `id`, `parent_id`, `directory` (la carpeta exacta), `title`,
  `cost`, `tokens_*`, `time_created`/`time_updated` (ms) y `time_archived`. Los mensajes están en
  `message.data`, con el mismo JSON que `export` (`role`, `cost`, `tokens.total`, `time.created` y
  `time.completed`). La base guarda también cuentas y credenciales (`account`, `credential`): el Gestor
  no las lee.
- `export` da `{info, messages: [{info, parts}]}`, con `cost` y `time.created` en el `info` de cada
  mensaje: la forma que suponía `gasto_5h`.
- La interfaz reanuda con `-s <id>`.

**Caminos:**
- **A, elegido:** leer la base en solo lectura con el `sqlite3` de la biblioteca estándar. Una consulta de
  milisegundos para todas las carpetas. En contra: el esquema no es una interfaz pública; si cambia, la
  consulta falla y las sesiones de OpenCode no salen (con un aviso), sin tumbar el panel.
- B: `session list` y `export`, con caché. Es la interfaz pública, pero son un proceso de Node por
  proyecto (~1 s) y otro por sesión cambiada: con diez proyectos, diez segundos cada vez que la base cambia.
- C: `opencode db "<SQL>"`: depende del mismo esquema que A y además arranca Node.

**Lo que se ve** (aprobado: una sola lista mezclada):
- La lista «Sesiones» trae las dos herramientas por fecha; las de OpenCode llevan la etiqueta «OpenCode».
  Orden, buscador, órbita, contador y última actividad del proyecto y libro de coste cuentan las dos.
- De cada sesión de OpenCode: título; fecha = `time_updated`; contexto = `tokens.total` del último mensaje
  del asistente acabado (lo mismo que «En vivo» y la barra lateral de OpenCode); coste = `session.cost`
  más el de sus subagentes (ver abajo); sin rama.
- Solo las de primer nivel (sin `parent_id`, no las de subagentes), sin archivar y de la carpeta exacta
  del proyecto.
- «Reanudar» abre `opencode -m <modelo> -s <id>` en el panel con «En vivo», o en Konsole sin él. La
  herramienta sale de la propia sesión, no de «Abrir con» (hoy, en un proyecto con `herramienta: opencode`,
  las sesiones de Claude Code no se pueden reanudar: pedían `reanudar` a OpenCode).
- «Volver» sirve también para una sesión nueva: el plugin apunta el identificador de `session.created`
  (solo si no tiene `parentID`), como el gancho de Claude Code.
- Sin base, nada. Si no se puede leer, la lista dice «No se pudieron leer las sesiones de OpenCode: …» y
  sigue con las de Claude Code.
- `gasto_5h` pasa a la base: suma el `cost` de los mensajes del asistente creados en las últimas 5 h, de
  todas las carpetas.

**Decisiones mías:** el camino A; la etiqueta solo en las filas de OpenCode; la carpeta de datos va en la
configuración como `opencode` (por defecto `~/.local/share/opencode`), igual que `codex`.

**El coste de los subagentes (medido el 2026-12-22):** `session.cost` **no** los incluye. Con un proveedor
local de mentira (tokens y precios fijos) en el 1.19.6, con `run` y en la interfaz, la conversación daba
0,00328 $ y su subagente 0,164 $, cada uno en su fila. `sesiones_de` suma los de toda la familia, así que la
lista y el libro los cuentan; `uso_desde` ya los contaba, porque suma mensajes. El `cost` cuadra al céntimo
con tokens × precio (entrada sin caché, salida, lectura de caché). Sin comprobar: una factura de verdad. De
paso: sin cuenta, poner precio a un modelo gratuito de `opencode/` hace que OpenCode lo retire y use otro.

**Fuera:** Codex.

### Fase 3 hecha (2026-12-19)

Código: `gestor/herramientas/opencode_base.py` (la base), `OpenCode.listar_sesiones` y `-s` en
`orden_de_sesion` (`opencode.py`), `Panel._todas_las_sesiones` y `abrir_sesion` (`servidor.py`), la
línea `inicio` con `sesion` del plugin (`opencode_vivo.js`) y la etiqueta y el aviso en `gestor/web/app.js`
(`etiquetaDeHerramienta`, `pintarSesiones`). Pruebas: `tests/test_opencode.py` · `LaBase`,
`ElGastoDeCincoHoras` y `ConOpenCode`. Plan: `docs/plan-opencode-fase-3.md`.

**Comprobado con el `opencode` 1.19.6 de verdad** (carpeta desechable, `HOME` y `XDG_*` aislados, modelo
`big-pickle`), con Chrome sin ventana y `herramientas/navegador/opencode-fase3.mjs`:
- La lista mezcla las cuatro sesiones de OpenCode de la carpeta, con su etiqueta, y la de Claude Code;
  buscar «opencode» deja 4 de 5.
- «Reanudar» abre la interfaz de OpenCode con `-s <id>` y la conversación anterior; preguntada por su
  respuesta de antes, la repitió. En la cabina, su fila pasa a «Volver», que lleva a la misma terminal.
- Una sesión nueva desde «Nueva sesión» con OpenCode: tras su primer mensaje, la terminal pasa a ser la de
  esa sesión (el plugin apunta el identificador), y en la lista sale con el título que le puso OpenCode y «Volver».
- Con una base de otro esquema, la lista dice «No se pudieron leer las sesiones de OpenCode: no such column:
  title» y sigue con la de Claude Code; el gasto de 5 h de OpenCode deja de salir.
- `session.created` trae `properties: {sessionID, info}`; la de primer nivel no lleva `parentID`.
- Vídeo: `~/Videos/pruebas/Gestor/opencode-fase3/2026-12-19-opencode-fase3.webm` (grabado antes de quitar un «false» que
  salía bajo la cabecera de la lista; arreglado y visto en captura).

**Repetido el 2026-12-20 tras la revisión final** (mismo montaje, una sola sesión previa «prueba uno»):
pasan la lista mezclada con su etiqueta, el buscador, «Reanudar» con la conversación cargada (respondió
«VALE»), «Volver» y la sesión nueva que pasa a ser la suya; ya no sale el «false» bajo la cabecera. Con una
base de otro esquema, el aviso en rojo bajo «Sesiones» y sin gasto de 5 h de OpenCode en la franja. Vídeo
`~/Videos/pruebas/Gestor/opencode-fase3/2026-12-20-opencode-fase3.webm` y captura `2026-12-20-opencode-aviso-base-rota.png`.
Sin repetir: los archivos de «En vivo» (vídeo del 2026-12-19).

**Primer arranque lento con el plugin de «En vivo»:** la primera vez que OpenCode carga un plugin en una
carpeta de configuración nueva instala `@opencode-ai/plugin` en `~/.config/opencode/node_modules`, y tarda
unos 3 minutos con la terminal del panel en blanco (medido con `opencode debug config`: 164 s en frío con el
plugin, 1 s después, 2 s en frío sin plugin). No es del Gestor, pero quien abra OpenCode por primera vez
desde el panel lo verá colgado.
- **Resuelto el 2026-12-20:** el gestor lo precalienta al arrancar, en segundo plano, con
  `opencode debug config` y el mismo plugin (`OpenCode.orden_de_precalentar`, `gestor/precalentar.py`,
  `Panel.precalentar`; tope de 10 min). Mientras sigue, abrir una sesión de OpenCode dentro del panel no la
  abre: responde `{"cargando": {"herramienta", "segundos"}}` y la página enseña una barra de carga
  (`app.js` · `abrirDentro`, `pintarCarga`) que vuelve a pedirla cada 1,5 s y la abre al acabar; «Cancelar»
  deja de esperar. En Konsole no se espera (allí no hay plugin). Comprobado con el `opencode` real en un
  `HOME` nuevo: el precalentado tardó entre 80 y 144 s y, después, la interfaz con el plugin arrancó en
  0,2 s; en el navegador, `herramientas/navegador/opencode-precalentar.mjs` (vídeo
  `~/Videos/pruebas/Gestor/opencode-precalentar/2026-12-20-opencode-precalentar.webm`). Si el gestor arranca ya caliente,
  tarda 1 s y no se ve barra.

**Después de la revisión final:** una base con valores de otro tipo (un `time_updated` de texto) o una
carpeta de datos relativa ya no tumban el panel: avisan como otro esquema. Y «Continuar la última de esta
carpeta» dentro del panel abre la primera de la lista por su identificador (`-s`), así que su fila pasa a
«Volver» y no se abre dos veces; sin lista que leer, sigue con `--continue` (en Konsole, siempre).

**Límites que quedan:** las sesiones creadas con `opencode run` sin `--title` se llaman
`New session - <fecha ISO>`; el título de la interfaz lo genera OpenCode tras el primer mensaje.

## Detección (2026-12-20)

El gestor busca OpenCode al arrancar y lo ofrece en «Abrir con» sin tocar `config.json`
(`gestor/herramientas/detectar.py` · `detectar`; el panel, en `Panel.__init__`, `_herramientas_de_sesion`
y `abrir_sesion`; pruebas `tests/test_detectar.py` y `tests/test_opencode.py` · `ElPanelLasMontaDeLoDetectado`).

- **Ejecutable:** el `ejecutable` de `herramientas.opencode` si está; si no, `opencode` en el `PATH`. Si el
  configurado no aparece, no se busca en el `PATH`: no se ofrece y se avisa por stderr al arrancar.
- **Modelo:** el `modelo` de `herramientas.opencode` si está; si no, el `model` que resuelve OpenCode con
  `opencode debug config --pure`, ejecutado en `/`. Si no hay ninguno, sale en «Abrir con» sin poder
  elegirse y con el motivo (`detectar.SIN_MODELO`); si no se puede leer, el motivo lleva el detalle.
- **Se mira una sola vez**, al arrancar: si se instala o se configura después, hay que reiniciar el gestor.
- Si se detecta con modelo, el gestor **precalienta** su plugin al arrancar (ver arriba), así que la primera
  vez instala `@opencode-ai/plugin` en `~/.config/opencode/node_modules`. Sin modelo no se precalienta.

**Comprobado con el 1.19.6 de verdad** (instalado con `npm` en una carpeta desechable, `HOME` y `XDG_*`
aislados):
- Sin `-m` y sin configuración, `opencode run` usó `opencode/big-pickle`, uno gratuito, sin avisar (en sus
  registros, `providerID=opencode modelID=big-pickle`). Por eso nunca se abre sin un modelo elegido.
- `opencode debug config` sin configuración no trae `model`; con `model` en `opencode.json`,
  `opencode.jsonc` (con comentarios y coma final) o `config.json` de `~/.config/opencode`, lo trae.
- Con un plugin en la configuración y `--pure`, tardó 1,3 s y no instaló nada; `--version` tarda 0,8 s.
- `opencode models` sin cuenta lista solo los gratuitos de `opencode/` (12), en 2,6 s. No se usa.
- **En el navegador** (`herramientas/navegador/detectar.mjs`, Chrome sin ventana, `lanzar.py falso` con el
  `bin` desechable en el `PATH` y `HOME` y `XDG_*` a su carpeta): sin OpenCode en el `PATH`, «Abrir con»
  no sale; sin `model`, OpenCode sale tachado, Claude Code sigue elegido y al pulsarlo se lee el motivo;
  con `model: opencode/deepseek-v4.1-flash-free` en su `opencode.json`, se elige y «Nueva sesión» abre en el
  panel `opencode -m opencode/deepseek-v4.1-flash-free` (visto en `ps`), con «DeepSeek V4.1 Flash 1214
  Free» en su pie. Vídeos `~/Videos/pruebas/Gestor/detectar-herramientas/2026-12-20-detectar-{sin-opencode,sin-modelo,con-modelo}.webm`.
- **Un modelo que `opencode models` lista y la interfaz rechaza:** con `opencode/glm-5.3-flash-free` el
  gestor lo pasó con `-m`, pero OpenCode avisó «Model opencode/glm-5.3-flash-free is not valid» y usó Big
  Pickle (vídeo `2026-12-20-detectar-modelo-que-opencode-rechaza.webm`). Comprobar el modelo con
  `opencode models` no bastaría: se frena al enviar (ver «El freno del modelo»).

## Fase 4: el agente autónomo (2026-12-21)

**Comprobado con el 1.19.6 de verdad** (el último en npm ese día), instalado con `npm` en una carpeta
desechable con `HOME` y `XDG_*` aislados, sobre un repo de juguete con un worktree por prueba y el modelo
gratuito `opencode/big-pickle`. Solo se le enviaron los encargos de prueba («crea hola.txt», «ejecuta
`ls /noexiste`»…) y lo que había en ese repo de juguete.

- **Sin `--bg`, una unidad de systemd.** `systemd-run --user --unit=… -- opencode run --auto --format json
  --title … --dir <worktree> -m <modelo> "<encargo>"` trabaja sin nadie delante y termina sola al acabar su
  turno, con código 0. La unidad tiene que llevar `HOME`, `XDG_*`, `PATH` y `OPENCODE_CONFIG_CONTENT` con
  `--setenv`: el gestor de systemd de usuario no hereda el entorno de quien lo llama.
- **El tope en la propia unidad:** con `RuntimeMaxSec`, al vencer systemd manda SIGTERM, OpenCode no se
  para, y a los `TimeoutStopSec` (5 s) llega SIGKILL a todo su grupo: también el `sleep 300` que estaba
  ejecutando. La unidad queda `failed` con `Result=timeout`.
- **Cómo acabó, por `ExecStopPost`:** una orden que escribe `$SERVICE_RESULT $EXIT_CODE $EXIT_STATUS` en un
  fichero se ejecuta en todos los casos: al acabar bien escribió `success exited 0`; cortada por el tope,
  `timeout killed KILL`; con `systemctl --user kill -s KILL`, `signal killed KILL` (al momento). Con
  `systemctl stop` tarda los 5 s y da `timeout`, igual que el tope: por eso «Parar» usa `kill -s KILL`. Una
  unidad que acaba bien desaparece; con `--collect` también la que falla, y lo que queda es ese fichero.
- **Lo que hizo, en la tabla `part`** de su base (`message_id`, `session_id`, `time_created`, `data` en
  JSON). Cada herramienta es una parte `{"type": "tool", "tool": …, "state": {"status", "input", …}}`:
  - `bash`: `input.command`; acabada, `status: completed` con `metadata.output` y `metadata.exit` (`ls
    /noexiste` dio 2); negada por una regla, `status: error` con el texto de la regla en `state.error`; la
    que cortó el tope se queda en `status: running`.
  - `write` y `edit`: `input.filePath` (ruta absoluta). `skill`: `input.name`.
  - `step-finish` con `reason: "stop"` es el final del turno (`tool-calls` entre pasos), con `tokens` y
    `cost`. En la sesión cortada por el tope, el último mensaje del asistente no tiene `time.completed`.
  - `session.time_updated` no es lo último que hizo: hubo partes 5 s después. El final sale de las partes.
  - Los sucesos de `--format json` son las mismas partes con su `sessionID`.
- **Permisos, en `OPENCODE_CONFIG_CONTENT`** con la forma de 1.19.6 (`permission`, un objeto; la
  documentación de ahora describe otra, `permissions`, una lista, que esta versión no usa):
  - `"bash": {"*": "allow", "git push*": "deny", "git * push*": "deny", "git merge*": "deny", "git * merge*":
    "deny", "gh pr *": "deny"}` negó `git push origin HEAD`, `cd . && git push origin HEAD` (mira cada
    orden de una línea compuesta), `git -C . push origin HEAD`, `git -C . merge main` y `gh pr create --fill`,
    y dejó `git log --oneline --merges`. Con solo `git push*`, `git -C . push` **se coló**.
  - `"external_directory": {"*": "deny", "<carpeta>/*": "allow"}` dejó escribir y editar en `<carpeta>` y negó
    escribir en otra y `cat <otra>/b.txt`; pero **`echo c > <otra>/c.txt` se coló**: no mira las
    redirecciones (desde el 2026-12-22 lo para la unidad; ver «Solo escribe en lo suyo», abajo). Las reglas
    son una primera barrera; el informe sigue buscando las órdenes prohibidas por su texto
    (`informe.prohibidas`).
- **Skills:** con `"skills": ["<carpeta>"]` en la configuración, el modelo cargó la de esa carpeta con su
  herramienta `skill` (`input.name`). La regla 4 («carga la skill … con la herramienta Skill») vale tal cual.
- **Borrar:** `opencode session delete <id>` la quitó de la base, con sus partes, desde cualquier carpeta
  (código 0); una que no existe da código 1 y «Session not found».

**Cómo lo usa el gestor** (`gestor/herramientas/opencode_agentes.py`):
- Cada agente es la unidad `gestor-opencode-<id>`, con un id de 8 cifras hexadecimales que pone el gestor
  (como los de Claude Code, para que sus apuntes e informes sirvan igual), y una carpeta en los datos del
  gestor (`opencode-agentes/<id>/`) con lo que se sabe de él, el fichero de cómo acabó, sus sucesos y sus
  errores.
- El worktree y la rama los crea el gestor (`git worktree add`), en el mismo sitio y con el mismo nombre que
  los de Claude Code (`.claude/worktrees/auto-…`, `worktree-auto-…`): el informe, el aviso de worktree
  repetido y el borrado sirven igual.
- Estado: unidad activa → trabajando; `success` → terminado; lo demás (tope, parada, fallo) → parado. No
  hay «esperando»: con `--auto` nadie pregunta.
- **Solo escribe en lo suyo (2026-12-22):** la unidad lleva `ProtectSystem=strict`, `ProtectHome=read-only` y
  `ReadWritePaths=` (`rutas_escribibles`): su worktree, el `.git` del repo (sin él no hay commits), la bóveda, la
  carpeta de sus afirmaciones, la suya, `/tmp`, los datos y el estado de OpenCode, y las cachés (`~/.cache`,
  `~/.npm` y Maven). Lo demás falla con «Sistema de ficheros de sólo lectura», sea una redirección, `python3` o
  un guion; también el resto del repo y la configuración de OpenCode.
  - **Comprobado con systemd 262:** `ProtectSystem=strict` sin `ProtectHome` deja `/home` escribible. Como systemd
    puede saltarse el aislamiento sin avisar, `ExecStartPre` mira que la carpeta personal no se pueda escribir; si
    se puede, la unidad no arranca y el panel lo dice.
  - **Comprobado con el 1.19.6 real** (`opencode/big-pickle`): el agente al que se le pidió `echo x > <fuera>`
    recibió ese error y no se creó nada; él y otro hicieron su commit, su bitácora, su tarea y sus afirmaciones.
  - **Lo que no para:** es una barrera contra descuidos. Una orden que pida el trabajo a otro proceso (`docker`,
    `systemd-run --user`) sale de ella, y el `.git` del repo entero se puede escribir.
